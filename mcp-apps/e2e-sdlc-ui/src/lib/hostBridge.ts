import type { App, McpUiHostCapabilities, McpUiHostContext } from "@modelcontextprotocol/ext-apps";
import { z } from "zod";
import type {
  ArtifactRef,
  ClearTelemetryResult,
  CockpitSnapshot,
  CommandBuildResult,
  DeletePresetResult,
  HostCapabilitiesSnapshot,
  LauncherConfig,
  LaunchTarget,
  RecordLaunchResult,
  SavePresetResult,
  SelectRepoResult,
} from "../types";

export const TOGGLE_AUX_PANE_RESULT_SCHEMA = z
  .object({
    isError: z.boolean().optional(),
  })
  .passthrough();

export interface ToolCallResponse {
  isError?: boolean;
  structuredContent?: unknown;
  content?: Array<{ type: string; text?: string }>;
}

export interface HostMessageParams {
  role: "user";
  content: Array<{ type: "text"; text: string }>;
  _meta?: Record<string, unknown>;
}

export interface McpHostClient {
  getHostCapabilities(): McpUiHostCapabilities | undefined;
  getHostContext(): McpUiHostContext | undefined;
  callServerTool(params: {
    name: string;
    arguments?: Record<string, unknown>;
  }): Promise<ToolCallResponse>;
  sendMessage(
    params: HostMessageParams,
  ): Promise<{ isError?: boolean; [key: string]: unknown }>;
  openLink(params: {
    url: string;
  }): Promise<{ isError?: boolean; [key: string]: unknown }>;
  request<T>(
    req: { method: string; params?: Record<string, unknown> },
    schema: z.ZodType<T>,
  ): Promise<T>;
}

export function adaptMcpApp(app: App): McpHostClient {
  return {
    getHostCapabilities: () => app.getHostCapabilities(),
    getHostContext: () => app.getHostContext(),
    callServerTool: (params) => app.callServerTool(params),
    sendMessage: (params) =>
      app.sendMessage(params as unknown as Parameters<App["sendMessage"]>[0]),
    openLink: (params) => app.openLink(params),
    request: <T>(
      req: { method: string; params?: Record<string, unknown> },
      schema: z.ZodType<T>,
    ): Promise<T> =>
      app.request(
        req as Parameters<App["request"]>[0],
        schema as Parameters<App["request"]>[1],
      ) as unknown as Promise<T>,
  };
}

export function readHostCapabilities(
  client: McpHostClient | null,
  backgroundMessageSupported: boolean,
): HostCapabilitiesSnapshot {
  const caps = client?.getHostCapabilities?.();
  const hasMessage = Boolean(caps?.message);
  return {
    message: hasMessage,
    openLinks: Boolean(caps?.openLinks),
    serverTools: Boolean(caps?.serverTools),
    backgroundMessageSupported: hasMessage && backgroundMessageSupported,
  };
}

function extractStructuredPayload<T>(res: ToolCallResponse): T {
  if (res.structuredContent !== undefined && res.structuredContent !== null) {
    return res.structuredContent as T;
  }
  const textBlock = res.content?.find(
    (block) => block.type === "text" && typeof block.text === "string",
  );
  if (textBlock?.text) {
    try {
      return JSON.parse(textBlock.text) as T;
    } catch {
      throw new Error(textBlock.text);
    }
  }
  throw new Error("Tool response did not include structuredContent.");
}

export async function callAppTool<T>(
  client: McpHostClient,
  name: string,
  args: Record<string, unknown> = {},
): Promise<T> {
  const response = await client.callServerTool({ name, arguments: args });
  if (response.isError && response.structuredContent === undefined) {
    const errText =
      response.content?.map((c) => c.text ?? "").join(" ").trim() ||
      `Tool '${name}' failed.`;
    throw new Error(errText);
  }
  return extractStructuredPayload<T>(response);
}

export async function fetchSnapshot(
  client: McpHostClient,
  params: {
    repo_path?: string | null;
    feature_dir?: string | null;
    view_hint?: string;
    refresh_pr?: boolean;
  } = {},
): Promise<CockpitSnapshot> {
  return callAppTool<CockpitSnapshot>(client, "app_get_snapshot", params);
}

export async function selectRepo(
  client: McpHostClient,
  repoPath: string,
  featureDir?: string | null,
): Promise<SelectRepoResult> {
  return callAppTool<SelectRepoResult>(client, "app_select_repo", {
    repo_path: repoPath,
    feature_dir: featureDir ?? null,
  });
}

export async function savePreset(
  client: McpHostClient,
  name: string,
  config: LauncherConfig,
  presetId?: string | null,
): Promise<SavePresetResult> {
  return callAppTool<SavePresetResult>(client, "app_save_preset", {
    name,
    config,
    preset_id: presetId ?? null,
  });
}

export async function deletePreset(
  client: McpHostClient,
  presetId: string,
): Promise<DeletePresetResult> {
  return callAppTool<DeletePresetResult>(client, "app_delete_preset", {
    preset_id: presetId,
  });
}

export async function buildCommandOnServer(
  client: McpHostClient,
  config: LauncherConfig,
  repoPath?: string | null,
): Promise<CommandBuildResult> {
  return callAppTool<CommandBuildResult>(client, "app_build_command", {
    config,
    repo_path: repoPath ?? null,
  });
}

export async function recordLaunch(
  client: McpHostClient,
  repoPath: string | null,
  command: string,
  target: LaunchTarget,
): Promise<RecordLaunchResult> {
  return callAppTool<RecordLaunchResult>(client, "app_record_launch", {
    repo_path: repoPath,
    command,
    target,
  });
}

export async function clearStaleTelemetry(
  client: McpHostClient,
  repoPath?: string | null,
  runId?: string | null,
): Promise<ClearTelemetryResult> {
  return callAppTool<ClearTelemetryResult>(
    client,
    "app_clear_stale_telemetry",
    {
      repo_path: repoPath ?? null,
      run_id: runId ?? null,
    },
  );
}

export async function copyTextToClipboard(text: string): Promise<boolean> {
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fall through to execCommand fallback inside sandboxed iframes.
    }
  }

  if (typeof document !== "undefined") {
    try {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      textarea.setAttribute("readonly", "true");
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      textarea.style.pointerEvents = "none";
      document.body.appendChild(textarea);
      textarea.select();
      const ok =
        typeof document.execCommand === "function"
          ? document.execCommand("copy")
          : false;
      document.body.removeChild(textarea);
      return ok;
    } catch {
      return false;
    }
  }

  return false;
}

export interface DispatchResult {
  ok: boolean;
  backgroundUnsupported?: boolean;
  errorMessage?: string;
  launchResult?: RecordLaunchResult;
}

export async function dispatchToCurrentChat(
  client: McpHostClient,
  repoPath: string | null,
  command: string,
): Promise<DispatchResult> {
  try {
    const res = await client.sendMessage({
      role: "user",
      content: [{ type: "text", text: command }],
    });
    if (res?.isError) {
      return {
        ok: false,
        errorMessage: "Host rejected dispatching the message to this chat.",
      };
    }
  } catch (err) {
    return {
      ok: false,
      errorMessage:
        err instanceof Error ? err.message : "Failed to dispatch to this chat.",
    };
  }

  let launchResult: RecordLaunchResult | undefined;
  try {
    launchResult = await recordLaunch(client, repoPath, command, "current");
  } catch {
    // Recording launch metadata is best-effort after message dispatch succeeds.
  }

  return { ok: true, launchResult };
}

export async function dispatchToBackgroundChat(
  client: McpHostClient,
  repoPath: string | null,
  command: string,
): Promise<DispatchResult> {
  try {
    const res = await client.sendMessage({
      role: "user",
      content: [{ type: "text", text: command }],
      _meta: {
        "com.google.antigravity/message": { target: "new" },
      },
    });
    if (res?.isError) {
      return {
        ok: false,
        backgroundUnsupported: true,
        errorMessage:
          "Host rejected background conversation dispatch; disabled for this session.",
      };
    }
  } catch (err) {
    const detail = err instanceof Error ? err.message : "Unsupported target";
    return {
      ok: false,
      backgroundUnsupported: true,
      errorMessage: `Background dispatch unavailable (${detail}). Run in This Chat and Copy Command remain available.`,
    };
  }

  let launchResult: RecordLaunchResult | undefined;
  try {
    launchResult = await recordLaunch(
      client,
      repoPath,
      command,
      "new_background",
    );
  } catch {
    // Best-effort recording after successful dispatch.
  }

  return { ok: true, launchResult };
}

export interface ArtifactOpenResult {
  opened: boolean;
  fallbackCopyPath?: string;
  errorMessage?: string;
}

export async function openArtifactInAuxPane(
  client: McpHostClient | null,
  artifact: ArtifactRef,
): Promise<ArtifactOpenResult> {
  if (!client || !artifact.file_uri) {
    return {
      opened: false,
      fallbackCopyPath: artifact.relative_path,
      errorMessage: "File preview URI unavailable; copy path instead.",
    };
  }

  try {
    const result = await client.request(
      {
        method: "com.google.antigravity/toggle-aux-pane",
        params: {
          tabType: "fileView",
          uri: artifact.file_uri,
        },
      },
      TOGGLE_AUX_PANE_RESULT_SCHEMA,
    );
    if (result?.isError) {
      return {
        opened: false,
        fallbackCopyPath: artifact.relative_path,
        errorMessage:
          "Side-pane file tabs are unavailable on this surface. Copy path below to open manually.",
      };
    }
    return { opened: true };
  } catch {
    return {
      opened: false,
      fallbackCopyPath: artifact.relative_path,
      errorMessage:
        "Host does not support opening side-pane file tabs (-32601). Copy path below.",
    };
  }
}

export async function openPrExternalLink(
  client: McpHostClient | null,
  url: string,
): Promise<{ opened: boolean }> {
  if (!client || !url) {
    return { opened: false };
  }
  const caps = client.getHostCapabilities();
  if (!caps?.openLinks) {
    return { opened: false };
  }
  try {
    const res = await client.openLink({ url });
    return { opened: !res?.isError };
  } catch {
    return { opened: false };
  }
}
