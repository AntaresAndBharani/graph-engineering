import { useApp, useHostStyles } from "@modelcontextprotocol/ext-apps/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CockpitView } from "./components/CockpitView";
import { InlineLauncherCard, InlineStatusCard } from "./components/InlineCards";
import { LauncherView } from "./components/LauncherView";
import { useAdaptivePolling } from "./hooks/useAdaptivePolling";
import {
  adaptMcpApp,
  buildCommandOnServer,
  clearStaleTelemetry,
  copyTextToClipboard,
  deletePreset,
  dispatchToBackgroundChat,
  dispatchToCurrentChat,
  fetchSnapshot,
  openArtifactInAuxPane,
  openPrExternalLink,
  readHostCapabilities,
  recordLaunch,
  savePreset,
  selectRepo,
  type McpHostClient,
} from "./lib/hostBridge";
import {
  DEFAULT_LAUNCHER_CONFIG,
  type ArtifactRef,
  type CockpitSnapshot,
  type LauncherConfig,
  type ToastNotice,
  type ViewHint,
} from "./types";

export interface AppProps {
  /** Optional preloaded snapshot for tests/previews without MCP postMessage handshake. */
  initialSnapshot?: CockpitSnapshot | null;
  /** Optional mock or injected MCP host client for Vitest integration tests. */
  hostClient?: McpHostClient | null;
}

const APP_INFO = { name: "e2e-sdlc", version: "1.0.0" };
const APP_CAPABILITIES = {};

export function App({ initialSnapshot = null, hostClient = null }: AppProps) {
  const isStandaloneInjected = hostClient !== null || initialSnapshot !== null;
  if (isStandaloneInjected) {
    return (
      <AppShell
        client={hostClient}
        initialSnapshot={initialSnapshot}
        isConnected={Boolean(hostClient || initialSnapshot)}
        connectionError={null}
      />
    );
  }
  return <ConnectedAppWrapper />;
}

function ConnectedAppWrapper() {
  const [liveSnapshot, setLiveSnapshot] = useState<CockpitSnapshot | null>(null);
  const [hostContextTick, setHostContextTick] = useState(0);

  const { app, isConnected, error } = useApp({
    appInfo: APP_INFO,
    capabilities: APP_CAPABILITIES,
    onAppCreated: (createdApp) => {
      createdApp.ontoolinput = () => {
        // Handler registered prior to connect() per MCP Apps lifecycle contract.
      };
      createdApp.ontoolresult = (result) => {
        if (
          result.structuredContent &&
          typeof result.structuredContent === "object"
        ) {
          setLiveSnapshot(result.structuredContent as unknown as CockpitSnapshot);
        }
      };
      createdApp.ontoolcancelled = () => {
        // Keep current snapshot on cancellation without throwing.
      };
      createdApp.onhostcontextchanged = () => {
        setHostContextTick((prev) => prev + 1);
      };
    },
  });

  useHostStyles(app, app?.getHostContext());

  const adaptedClient = useMemo(
    () => (app ? adaptMcpApp(app) : null),
    [app, hostContextTick],
  );

  return (
    <AppShell
      client={adaptedClient}
      initialSnapshot={liveSnapshot}
      isConnected={isConnected}
      connectionError={error}
    />
  );
}

interface AppShellProps {
  client: McpHostClient | null;
  initialSnapshot: CockpitSnapshot | null;
  isConnected: boolean;
  connectionError: Error | null;
}

function AppShell({
  client,
  initialSnapshot,
  isConnected,
  connectionError,
}: AppShellProps) {
  const [snapshot, setSnapshot] = useState<CockpitSnapshot | null>(
    initialSnapshot,
  );
  const [surfaceOverride, setSurfaceOverride] = useState<ViewHint | null>(null);
  const [activeTab, setActiveTab] = useState<"cockpit" | "launcher">(() =>
    initialSnapshot?.view_hint === "launcher" ? "launcher" : "cockpit",
  );
  const [viewportWidth, setViewportWidth] = useState<number>(() =>
    typeof window !== "undefined" ? window.innerWidth : 1024,
  );

  const [launcherConfig, setLauncherConfig] = useState<LauncherConfig>(
    DEFAULT_LAUNCHER_CONFIG,
  );
  const [selectedPresetId, setSelectedPresetId] = useState<string>("");
  const [presetNameDraft, setPresetNameDraft] = useState<string>("");
  const [promptFileExists, setPromptFileExists] = useState<boolean | null>(null);
  const [serverWarnings, setServerWarnings] = useState<string[]>([]);

  const [backgroundMessageSupported, setBackgroundMessageSupported] =
    useState(true);
  const [busy, setBusy] = useState(false);
  const [presetError, setPresetError] = useState<{
    error_code: string | null;
    error_message: string;
  } | null>(null);
  const [repoError, setRepoError] = useState<{
    error_code: string | null;
    error_message: string;
  } | null>(null);
  const [lastOpenedArtifactPath, setLastOpenedArtifactPath] = useState<
    string | null
  >(null);
  const [toast, setToast] = useState<ToastNotice | null>(null);

  const appliedInitialPresetRef = useRef<string | null>(null);
  const initialFetchAttemptedRef = useRef(false);
  const toastCounterRef = useRef(0);

  const pushToast = useCallback(
    (
      kind: ToastNotice["kind"],
      title: string,
      detail: string,
      copyValue?: string,
    ) => {
      toastCounterRef.current += 1;
      setToast({
        id: toastCounterRef.current,
        kind,
        title,
        detail,
        copyValue,
      });
    },
    [],
  );

  useEffect(() => {
    if (!initialSnapshot) {
      return;
    }
    setSnapshot(initialSnapshot);
    if (
      initialSnapshot.view_hint === "cockpit" ||
      initialSnapshot.view_hint === "launcher"
    ) {
      setActiveTab(initialSnapshot.view_hint);
    }
    if (
      initialSnapshot.initial_preset_id &&
      appliedInitialPresetRef.current !== initialSnapshot.initial_preset_id
    ) {
      const preset = initialSnapshot.presets.find(
        (p) => p.id === initialSnapshot.initial_preset_id,
      );
      if (preset) {
        appliedInitialPresetRef.current = preset.id;
        setSelectedPresetId(preset.id);
        setPresetNameDraft(preset.name);
        setLauncherConfig({ ...preset.config });
      }
    }
  }, [initialSnapshot]);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    const handleResize = () => {
      setViewportWidth(window.innerWidth);
    };
    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, []);

  const capabilities = useMemo(
    () => readHostCapabilities(client, backgroundMessageSupported),
    [client, backgroundMessageSupported],
  );

  const effectiveViewHint: ViewHint =
    surfaceOverride ?? snapshot?.view_hint ?? "cockpit";

  const handlePollingRefresh = useCallback(
    async ({ refreshPr }: { refreshPr: boolean }) => {
      if (!client || !isConnected) {
        return;
      }
      try {
        const next = await fetchSnapshot(client, {
          repo_path: snapshot?.active_repo ?? null,
          feature_dir: snapshot?.spec_kit.active_feature_dir ?? null,
          view_hint: effectiveViewHint,
          refresh_pr: refreshPr,
        });
        setSnapshot(next);
      } catch {
        // Polling failures degrade silently without tearing down current state.
      }
    },
    [
      client,
      isConnected,
      snapshot?.active_repo,
      snapshot?.spec_kit.active_feature_dir,
      effectiveViewHint,
    ],
  );

  const { isRefreshing, refreshNow } = useAdaptivePolling({
    enabled: Boolean(client && isConnected && snapshot !== null),
    snapshot,
    onRefresh: handlePollingRefresh,
  });

  useEffect(() => {
    if (
      !client ||
      !isConnected ||
      snapshot !== null ||
      initialFetchAttemptedRef.current
    ) {
      return;
    }
    initialFetchAttemptedRef.current = true;
    void fetchSnapshot(client, { view_hint: "cockpit", refresh_pr: false })
      .then((next) => setSnapshot(next))
      .catch(() => {
        // Host may still deliver ontoolresult shortly after handshake.
      });
  }, [client, isConnected, snapshot]);

  // Debounced server-side prompt file validation when connected.
  useEffect(() => {
    if (!client || !isConnected || launcherConfig.prompt_mode !== "file") {
      setPromptFileExists(null);
      setServerWarnings([]);
      return;
    }
    const trimmed = launcherConfig.prompt_file.trim();
    if (!trimmed) {
      setPromptFileExists(null);
      return;
    }
    const timer = setTimeout(() => {
      void buildCommandOnServer(
        client,
        launcherConfig,
        snapshot?.active_repo ?? null,
      )
        .then((res) => {
          setPromptFileExists(res.prompt_file_exists);
          setServerWarnings(res.warnings);
        })
        .catch(() => {
          // Ignore transient validation poll errors.
        });
    }, 180);
    return () => clearTimeout(timer);
  }, [client, isConnected, launcherConfig, snapshot?.active_repo]);

  const handleSelectRepo = useCallback(
    async (repoPath: string, featureDir?: string | null) => {
      if (!client) {
        return;
      }
      setBusy(true);
      setRepoError(null);
      try {
        const res = await selectRepo(client, repoPath, featureDir);
        if (!res.ok) {
          setRepoError({
            error_code: res.error_code,
            error_message:
              res.error_message ?? "Failed to switch repository.",
          });
          return;
        }
        setSnapshot(res.snapshot);
      } catch (err) {
        setRepoError({
          error_code: "invalid_repo_path",
          error_message:
            err instanceof Error
              ? err.message
              : "Failed to switch repository.",
        });
      } finally {
        setBusy(false);
      }
    },
    [client],
  );

  const handleSelectPreset = useCallback(
    (presetId: string) => {
      setSelectedPresetId(presetId);
      setPresetError(null);
      if (!presetId || !snapshot) {
        if (!presetId) {
          setPresetNameDraft("");
        }
        return;
      }
      const found = snapshot.presets.find((p) => p.id === presetId);
      if (found) {
        setPresetNameDraft(found.name);
        setLauncherConfig({ ...found.config });
      }
    },
    [snapshot],
  );

  const handleSavePreset = useCallback(
    async (name: string, presetId: string | null) => {
      if (!client) {
        return;
      }
      setBusy(true);
      setPresetError(null);
      try {
        const res = await savePreset(client, name, launcherConfig, presetId);
        if (!res.ok) {
          setPresetError({
            error_code: res.error_code,
            error_message: res.error_message ?? "Could not save preset.",
          });
          return;
        }
        setSnapshot((prev) =>
          prev ? { ...prev, presets: res.presets } : prev,
        );
        if (res.preset) {
          setSelectedPresetId(res.preset.id);
          setPresetNameDraft(res.preset.name);
          pushToast(
            "success",
            "Preset Saved",
            `Saved preset '${res.preset.name}'.`,
          );
        }
      } catch (err) {
        setPresetError({
          error_code: "invalid_config",
          error_message:
            err instanceof Error ? err.message : "Could not save preset.",
        });
      } finally {
        setBusy(false);
      }
    },
    [client, launcherConfig, pushToast],
  );

  const handleDeletePreset = useCallback(
    async (presetId: string) => {
      if (!client) {
        return;
      }
      setBusy(true);
      setPresetError(null);
      try {
        const res = await deletePreset(client, presetId);
        if (!res.ok) {
          setPresetError({
            error_code: res.error_code,
            error_message: res.error_message ?? "Could not delete preset.",
          });
          return;
        }
        setSnapshot((prev) =>
          prev ? { ...prev, presets: res.presets } : prev,
        );
        if (selectedPresetId === presetId) {
          const next = res.presets[0];
          setSelectedPresetId(next ? next.id : "");
          setPresetNameDraft(next ? next.name : "");
        }
        pushToast("info", "Preset Deleted", "Removed saved preset.");
      } catch (err) {
        setPresetError({
          error_code: "preset_not_found",
          error_message:
            err instanceof Error ? err.message : "Could not delete preset.",
        });
      } finally {
        setBusy(false);
      }
    },
    [client, selectedPresetId, pushToast],
  );

  const handleCopyCommand = useCallback(
    async (command: string) => {
      const copied = await copyTextToClipboard(command);
      if (client) {
        try {
          const rec = await recordLaunch(
            client,
            snapshot?.active_repo ?? null,
            command,
            "copied",
          );
          if (rec.ok) {
            setSnapshot((prev) =>
              prev ? { ...prev, recent_launches: rec.recent_launches } : prev,
            );
          }
        } catch {
          // Best-effort launch history recording.
        }
      }
      pushToast(
        copied ? "success" : "info",
        copied ? "Copied Command" : "Command Ready",
        command,
      );
    },
    [client, snapshot?.active_repo, pushToast],
  );

  const handleCopyInitCommand = useCallback(
    async (initCmd: string) => {
      await copyTextToClipboard(initCmd);
      pushToast("success", "Copied Spec-Kit Init Command", initCmd);
    },
    [pushToast],
  );

  const handleRunCurrentChat = useCallback(
    async (command: string) => {
      if (!client) {
        return;
      }
      setBusy(true);
      try {
        const res = await dispatchToCurrentChat(
          client,
          snapshot?.active_repo ?? null,
          command,
        );
        if (!res.ok) {
          pushToast(
            "error",
            "Dispatch Failed",
            res.errorMessage ?? "Failed to send command.",
          );
          return;
        }
        if (res.launchResult?.ok) {
          setSnapshot((prev) =>
            prev
              ? { ...prev, recent_launches: res.launchResult!.recent_launches }
              : prev,
          );
        }
        pushToast("success", "Dispatched to This Chat", command);
      } finally {
        setBusy(false);
      }
    },
    [client, snapshot?.active_repo, pushToast],
  );

  const handleRunBackground = useCallback(
    async (command: string) => {
      if (!client) {
        return;
      }
      setBusy(true);
      try {
        const res = await dispatchToBackgroundChat(
          client,
          snapshot?.active_repo ?? null,
          command,
        );
        if (!res.ok) {
          if (res.backgroundUnsupported) {
            setBackgroundMessageSupported(false);
          }
          pushToast(
            "warning",
            "Background Dispatch Unavailable",
            res.errorMessage ??
              "Host rejected background target. Run in This Chat and Copy Command remain available.",
          );
          return;
        }
        if (res.launchResult?.ok) {
          setSnapshot((prev) =>
            prev
              ? { ...prev, recent_launches: res.launchResult!.recent_launches }
              : prev,
          );
        }
        pushToast("success", "Dispatched to Background Chat", command);
      } finally {
        setBusy(false);
      }
    },
    [client, snapshot?.active_repo, pushToast],
  );

  const handleDismissTelemetry = useCallback(
    async (runId?: string | null) => {
      if (!client) {
        return;
      }
      setBusy(true);
      try {
        const res = await clearStaleTelemetry(
          client,
          snapshot?.active_repo ?? null,
          runId ?? null,
        );
        if (res.ok) {
          setSnapshot(res.snapshot);
          pushToast(
            "success",
            "Telemetry Dismissed",
            "Showing deterministic filesystem pipeline state.",
          );
        }
      } finally {
        setBusy(false);
      }
    },
    [client, snapshot?.active_repo, pushToast],
  );

  const handleOpenArtifact = useCallback(
    async (artifact: ArtifactRef) => {
      const res = await openArtifactInAuxPane(client, artifact);
      if (res.opened) {
        setLastOpenedArtifactPath(artifact.relative_path);
        pushToast(
          "success",
          `Opened ${artifact.label}`,
          artifact.relative_path,
        );
      } else {
        pushToast(
          "warning",
          `Copy Artifact Path (${artifact.label})`,
          res.errorMessage ?? artifact.relative_path,
          res.fallbackCopyPath ?? artifact.relative_path,
        );
      }
    },
    [client, pushToast],
  );

  const handleOpenPrLink = useCallback(
    async (url: string) => {
      const res = await openPrExternalLink(client, url);
      if (!res.opened) {
        await copyTextToClipboard(url);
        pushToast("info", "Copied PR Link", url, url);
      }
    },
    [client, pushToast],
  );

  const handleOpenFullCockpit = useCallback(() => {
    setSurfaceOverride("cockpit");
    setActiveTab("cockpit");
    if (client && isConnected) {
      void fetchSnapshot(client, {
        repo_path: snapshot?.active_repo ?? null,
        feature_dir: snapshot?.spec_kit.active_feature_dir ?? null,
        view_hint: "cockpit",
        refresh_pr: false,
      })
        .then((next) => setSnapshot(next))
        .catch(() => {});
    }
  }, [client, isConnected, snapshot?.active_repo, snapshot?.spec_kit.active_feature_dir]);

  if (connectionError && !snapshot) {
    return (
      <main className="app-shell">
        <div className="banner banner-danger" role="alert">
          <strong>Failed to connect to e2e-sdlc MCP host</strong>
          <span>{connectionError.message}</span>
        </div>
      </main>
    );
  }

  if (!snapshot) {
    return (
      <main className="app-shell">
        <div className="card" role="status">
          <strong>Connecting to e2e-sdlc Process Manager...</strong>
          <span className="muted">
            Waiting for initial repository snapshot from host.
          </span>
        </div>
      </main>
    );
  }

  const toastBanner = toast ? (
    <div
      className={`toast ${toast.kind === "error" ? "danger" : toast.kind}`}
      role="status"
    >
      <div className="stack" style={{ gap: 2, minWidth: 0, flex: "1 1 180px" }}>
        <strong style={{ fontSize: 12 }}>{toast.title}</strong>
        <span className="muted mono truncate">{toast.detail}</span>
      </div>
      <div className="row" style={{ gap: 6 }}>
        {toast.copyValue ? (
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={() => void copyTextToClipboard(toast.copyValue!)}
          >
            Copy Path
          </button>
        ) : null}
        <button
          type="button"
          className="btn btn-sm"
          onClick={() => setToast(null)}
        >
          Dismiss
        </button>
      </div>
    </div>
  ) : null;

  if (effectiveViewHint === "inline-launcher") {
    return (
      <main className="app-shell-inline stack">
        {toastBanner}
        <InlineLauncherCard
          snapshot={snapshot}
          config={launcherConfig}
          capabilities={capabilities}
          presets={snapshot.presets}
          selectedPresetId={selectedPresetId}
          busy={busy}
          onConfigChange={setLauncherConfig}
          onSelectPreset={handleSelectPreset}
          onRunCurrentChat={handleRunCurrentChat}
          onCopyCommand={handleCopyCommand}
          onCopyInitCommand={handleCopyInitCommand}
          onOpenFullCockpit={handleOpenFullCockpit}
        />
      </main>
    );
  }

  if (effectiveViewHint === "inline-status") {
    return (
      <main className="app-shell-inline stack">
        {toastBanner}
        <InlineStatusCard
          snapshot={snapshot}
          onCopyFeaturePath={async (path) => {
            await copyTextToClipboard(path);
            pushToast("success", "Copied Path", path);
          }}
          onOpenFullCockpit={handleOpenFullCockpit}
        />
      </main>
    );
  }

  const showSplitLayout = !capabilities.message || viewportWidth >= 840;

  const launcherNode = (
    <LauncherView
      snapshot={snapshot}
      config={launcherConfig}
      capabilities={capabilities}
      presets={snapshot.presets}
      selectedPresetId={selectedPresetId}
      presetNameDraft={presetNameDraft}
      presetError={presetError}
      repoError={repoError}
      promptFileExists={promptFileExists}
      serverWarnings={serverWarnings}
      busy={busy}
      onConfigChange={setLauncherConfig}
      onSelectRepo={(repoPath) => handleSelectRepo(repoPath)}
      onSelectPreset={handleSelectPreset}
      onPresetNameDraftChange={setPresetNameDraft}
      onSavePreset={handleSavePreset}
      onDeletePreset={handleDeletePreset}
      onClearPresetError={() => setPresetError(null)}
      onClearRepoError={() => setRepoError(null)}
      onRunCurrentChat={handleRunCurrentChat}
      onRunBackground={handleRunBackground}
      onCopyCommand={handleCopyCommand}
      onCopyInitCommand={handleCopyInitCommand}
    />
  );

  const cockpitNode = (
    <CockpitView
      snapshot={snapshot}
      capabilities={capabilities}
      isRefreshing={isRefreshing}
      lastOpenedArtifactPath={lastOpenedArtifactPath}
      repoError={repoError}
      onSelectRepo={handleSelectRepo}
      onRefresh={() => refreshNow({ refreshPr: true })}
      onDismissTelemetry={handleDismissTelemetry}
      onOpenArtifact={handleOpenArtifact}
      onOpenPrLink={handleOpenPrLink}
      onOpenLauncher={() => setActiveTab("launcher")}
      onClearRepoError={() => setRepoError(null)}
    />
  );

  return (
    <main className="app-shell">
      <header className="surface-header">
        <div className="surface-title-group">
          <h1 className="surface-title">e2e-sdlc Process Manager</h1>
          <span className="pill mono">
            {capabilities.message ? "Side Pane" : "Global Sidebar"}
          </span>
        </div>

        {!showSplitLayout ? (
          <div className="tab-group" role="tablist" aria-label="Surface view">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "cockpit"}
              className={`tab-btn${activeTab === "cockpit" ? " active" : ""}`}
              onClick={() => setActiveTab("cockpit")}
            >
              Cockpit
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "launcher"}
              className={`tab-btn${activeTab === "launcher" ? " active" : ""}`}
              onClick={() => setActiveTab("launcher")}
            >
              Launcher
            </button>
          </div>
        ) : (
          <span className="muted mono">
            Launcher &amp; Presets + Live 13-Milestone Cockpit
          </span>
        )}
      </header>

      {toastBanner}

      {showSplitLayout ? (
        <div className="split-grid" data-testid="global-split-layout">
          <div className="stack">
            <span className="section-label">Launcher &amp; Presets</span>
            {launcherNode}
          </div>
          <div className="stack">
            <span className="section-label">Live Pipeline Cockpit</span>
            {cockpitNode}
          </div>
        </div>
      ) : activeTab === "launcher" ? (
        launcherNode
      ) : (
        cockpitNode
      )}
    </main>
  );
}
