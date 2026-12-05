import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { McpHostClient } from "../lib/hostBridge";
import {
  CANONICAL_MILESTONES,
  DEFAULT_LAUNCHER_CONFIG,
  DEFAULT_SPEC_INIT_COMMAND,
  type CockpitSnapshot,
  type HostCapabilitiesSnapshot,
} from "../types";
import { LauncherView } from "./LauncherView";

afterEach(() => {
  cleanup();
});

function makeSnapshot(overrides: Partial<CockpitSnapshot> = {}): CockpitSnapshot {
  return {
    generated_at: "2026-12-05T10:00:00Z",
    view_hint: "launcher",
    initial_preset_id: null,
    active_repo: "/repos/demo",
    repo_valid: true,
    repo_error: null,
    spec_kit: {
      initialized: true,
      init_command: DEFAULT_SPEC_INIT_COMMAND,
      active_feature_dir: "specs/001-demo",
      feature_source: "feature_json",
      available_features: ["specs/001-demo"],
    },
    phases: CANONICAL_MILESTONES.map((m) => ({
      id: m.id,
      label: m.label,
      optional_gate: m.optional,
      status: "idle",
      source: "idle",
      detail: "Idle",
      updated_at: null,
    })),
    tasks_progress: { total: 0, completed: 0, percent: 0 },
    artifacts: [],
    git: {
      is_git_repo: true,
      branch: "feat/001-demo",
      dirty: false,
      changed_files: 0,
      ahead: 0,
      behind: 0,
      error: null,
    },
    pr: {
      state: "none",
      number: null,
      title: null,
      url: null,
      ci_rollup: "none",
      checks_total: 0,
      checks_passed: 0,
      checks_failed: 0,
      checks_pending: 0,
      cached_at: null,
      status_reason: null,
    },
    telemetry: null,
    recent_repos: [
      {
        path: "/repos/demo",
        name: "demo",
        last_opened_at: "2026-12-05T10:00:00Z",
      },
    ],
    presets: [
      {
        id: "full-quality",
        name: "Full Quality",
        config: {
          ...DEFAULT_LAUNCHER_CONFIG,
          swarm: true,
          council: true,
          boost: true,
          prompt_text: "Build App",
        },
        created_at: "2026-12-05T09:00:00Z",
        updated_at: "2026-12-05T09:00:00Z",
      },
      {
        id: "fast-core",
        name: "Fast Core",
        config: {
          ...DEFAULT_LAUNCHER_CONFIG,
          mode: "no_optionals",
          auto_approve: true,
        },
        created_at: "2026-12-05T09:05:00Z",
        updated_at: "2026-12-05T09:05:00Z",
      },
    ],
    recent_launches: [],
    ...overrides,
  };
}

function makeMockClient(
  caps: { message?: {}; openLinks?: {}; serverTools?: {} } = {
    message: { text: {} },
    openLinks: {},
    serverTools: {},
  },
): McpHostClient {
  return {
    getHostCapabilities: () => caps,
    getHostContext: () => ({ theme: "dark" }),
    callServerTool: vi.fn(async ({ name }) => ({
      structuredContent:
        name === "app_record_launch"
          ? { ok: true, error_code: null, error_message: null, launch: null, recent_launches: [] }
          : { ok: true, error_code: null, error_message: null },
    })),
    sendMessage: vi.fn(async () => ({ isError: false })),
    openLink: vi.fn(async () => ({ isError: false })),
    request: vi.fn(async () => ({ isError: false }) as never),
  };
}

describe("LauncherView & capability gating", () => {
  it("disables chat dispatch when .specify/ is missing while keeping Copy Command enabled", async () => {
    const user = userEvent.setup();
    const copyCmd = vi.fn();
    const copyInit = vi.fn();
    const snapshot = makeSnapshot({
      spec_kit: {
        initialized: false,
        init_command: DEFAULT_SPEC_INIT_COMMAND,
        active_feature_dir: null,
        feature_source: "none",
        available_features: [],
      },
    });
    const caps: HostCapabilitiesSnapshot = {
      message: true,
      openLinks: true,
      serverTools: true,
      backgroundMessageSupported: true,
    };

    render(
      <LauncherView
        snapshot={snapshot}
        config={DEFAULT_LAUNCHER_CONFIG}
        capabilities={caps}
        presets={snapshot.presets}
        selectedPresetId=""
        presetNameDraft=""
        onConfigChange={vi.fn()}
        onSelectRepo={vi.fn()}
        onSelectPreset={vi.fn()}
        onPresetNameDraftChange={vi.fn()}
        onSavePreset={vi.fn()}
        onDeletePreset={vi.fn()}
        onRunCurrentChat={vi.fn()}
        onRunBackground={vi.fn()}
        onCopyCommand={copyCmd}
        onCopyInitCommand={copyInit}
      />,
    );

    expect(
      screen.getByText(/Spec-Kit Not Initialized/i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Run in This Chat" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Run in Background" }),
    ).toBeDisabled();

    const copyBtn = screen.getByRole("button", { name: "Copy Command" });
    expect(copyBtn).toBeEnabled();
    await user.click(copyBtn);
    expect(copyCmd).toHaveBeenCalledWith("/e2e-sdlc --full");

    await user.click(screen.getByRole("button", { name: "Copy Init" }));
    expect(copyInit).toHaveBeenCalledWith(DEFAULT_SPEC_INIT_COMMAND);
  });

  it("hides chat dispatch buttons on Global surface when caps.message is absent", () => {
    const snapshot = makeSnapshot({ view_hint: "cockpit" });
    const client = makeMockClient({ serverTools: {} });

    render(<App initialSnapshot={snapshot} hostClient={client} />);

    expect(
      screen.queryByRole("button", { name: "Run in This Chat" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Run in Background" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Copy Command" }),
    ).toBeEnabled();
    expect(
      screen.getByText(/Conversation messaging is unavailable here/i),
    ).toBeInTheDocument();
  });

  it("clears and disables --boost and --council when switching to --no-optionals while keeping --swarm enabled", async () => {
    const user = userEvent.setup();
    const client = makeMockClient();
    const snapshot = makeSnapshot({
      view_hint: "launcher",
      initial_preset_id: "full-quality",
    });

    // Render App at narrow aux_pane width so Launcher tab is directly active
    Object.defineProperty(window, "innerWidth", {
      writable: true,
      configurable: true,
      value: 480,
    });

    render(<App initialSnapshot={snapshot} hostClient={client} />);

    const boostBtn = screen.getByRole("button", { name: /--boost/i });
    const councilBtn = screen.getByRole("button", { name: /--council/i });
    expect(boostBtn).toHaveAttribute("aria-pressed", "true");
    expect(councilBtn).toHaveAttribute("aria-pressed", "true");

    await user.click(screen.getByRole("button", { name: "--no-optionals" }));

    expect(boostBtn).toBeDisabled();
    expect(boostBtn).toHaveAttribute("aria-pressed", "false");
    expect(councilBtn).toBeDisabled();
    expect(councilBtn).toHaveAttribute("aria-pressed", "false");
    expect(
      screen.getByRole("button", { name: /--swarm/i }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("command-preview").textContent).toBe(
      '/e2e-sdlc --no-optionals --swarm --prompt "Build App"',
    );
  });

  it("preserves unsaved launcher inputs across snapshot/theme updates and renders inline-launcher card", async () => {
    const user = userEvent.setup();
    const client = makeMockClient();
    const snapshot = makeSnapshot({ view_hint: "inline-launcher" });

    const { rerender } = render(
      <App initialSnapshot={snapshot} hostClient={client} />,
    );

    expect(screen.getByTestId("inline-launcher-card")).toBeInTheDocument();
    const promptInput = screen.getByLabelText("Inline prompt input");
    await user.type(promptInput, "Unsaved feature prompt");

    // Re-render with updated host snapshot (e.g. theme/poll update without changing preset)
    rerender(
      <App
        initialSnapshot={{ ...snapshot, generated_at: "2026-12-05T10:01:00Z" }}
        hostClient={client}
      />,
    );

    expect(screen.getByLabelText("Inline prompt input")).toHaveValue(
      "Unsaved feature prompt",
    );
  });

  it("gates Run in Background separately and keeps Run in This Chat active on host rejection", async () => {
    const user = userEvent.setup();
    const client = makeMockClient();
    (client.sendMessage as ReturnType<typeof vi.fn>).mockImplementation(
      async (params: { _meta?: Record<string, unknown> }) => {
        if (params._meta) {
          throw new Error("Unsupported target: new");
        }
        return { isError: false };
      },
    );

    const snapshot = makeSnapshot({ view_hint: "launcher" });
    render(<App initialSnapshot={snapshot} hostClient={client} />);

    await user.click(screen.getByRole("button", { name: "Run in Background" }));

    await waitFor(() => {
      expect(
        screen.getAllByText(/Background Dispatch Unavailable/i).length,
      ).toBeGreaterThanOrEqual(2);
    });
    expect(
      screen.queryByRole("button", { name: "Run in Background" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Run in This Chat" }),
    ).toBeEnabled();
    expect(
      screen.getByRole("button", { name: "Copy Command" }),
    ).toBeEnabled();
  });

  it("surfaces preset_name_conflict returned by app_save_preset", async () => {
    const user = userEvent.setup();
    const client = makeMockClient();
    (client.callServerTool as ReturnType<typeof vi.fn>).mockImplementation(
      async ({ name }) => {
        if (name === "app_save_preset") {
          return {
            structuredContent: {
              ok: false,
              error_code: "preset_name_conflict",
              error_message:
                "Preset 'Fast Core' conflicts case-insensitively with another preset.",
              preset: null,
              presets: [],
            },
          };
        }
        return { structuredContent: makeSnapshot() };
      },
    );

    const snapshot = makeSnapshot({
      view_hint: "launcher",
      initial_preset_id: "full-quality",
    });

    render(<App initialSnapshot={snapshot} hostClient={client} />);

    const nameInput = screen.getByLabelText("Preset name");
    await user.clear(nameInput);
    await user.type(nameInput, "Fast Core");
    await user.click(screen.getByRole("button", { name: "Save Preset" }));

    await waitFor(() => {
      expect(screen.getByText("preset_name_conflict")).toBeInTheDocument();
    });
    expect(
      screen.getByText(/conflicts case-insensitively/i),
    ).toBeInTheDocument();
  });

  it("shows redundancy warning for --auto-approve + --no-visuals", async () => {
    const user = userEvent.setup();
    const snapshot = makeSnapshot({ view_hint: "launcher" });
    const client = makeMockClient();

    render(<App initialSnapshot={snapshot} hostClient={client} />);

    await user.click(screen.getByRole("button", { name: /--auto-approve/i }));
    await user.click(screen.getByRole("button", { name: /--no-visuals/i }));

    expect(screen.getByText(/Redundant flags:/i)).toBeInTheDocument();
  });

  it("enforces mutually exclusive inline vs file prompt modes and applies/deletes presets", async () => {
    const user = userEvent.setup();
    const client = makeMockClient();
    (client.callServerTool as ReturnType<typeof vi.fn>).mockImplementation(
      async ({ name, arguments: args }) => {
        if (name === "app_delete_preset") {
          return {
            structuredContent: {
              ok: true,
              error_code: null,
              error_message: null,
              deleted: true,
              deleted_id: (args as { preset_id: string }).preset_id,
              presets: makeSnapshot().presets.filter(
                (p) => p.id !== (args as { preset_id: string }).preset_id,
              ),
            },
          };
        }
        if (name === "app_build_command") {
          return {
            structuredContent: {
              ok: true,
              error_code: null,
              error_message: null,
              command: '/e2e-sdlc --full --prompt "docs/my spec.md"',
              normalized_config: DEFAULT_LAUNCHER_CONFIG,
              warnings: [],
              prompt_file_exists: true,
              spec_kit_initialized: true,
            },
          };
        }
        return { structuredContent: makeSnapshot() };
      },
    );

    const snapshot = makeSnapshot({ view_hint: "launcher" });
    render(<App initialSnapshot={snapshot} hostClient={client} />);

    // Select preset applies its flags & inline prompt
    await user.selectOptions(
      screen.getByLabelText("Preset selector"),
      "full-quality",
    );
    expect(screen.getByTestId("command-preview").textContent).toBe(
      '/e2e-sdlc --full --swarm --council --boost --prompt "Build App"',
    );

    // Switch to File Path mode -> only file prompt populates --prompt
    await user.click(screen.getByRole("button", { name: "File Path" }));
    await user.type(
      screen.getByLabelText("Prompt file path"),
      "docs/my spec.md",
    );
    expect(screen.getByTestId("command-preview").textContent).toBe(
      '/e2e-sdlc --full --swarm --council --boost --prompt "docs/my spec.md"',
    );

    // Delete selected preset updates count from 2/25 to 1/25
    await user.click(screen.getByRole("button", { name: "Delete preset" }));
    await waitFor(() => {
      expect(screen.getByText("Saved Presets (1/25)")).toBeInTheDocument();
    });
  });
});
