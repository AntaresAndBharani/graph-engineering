import { useState } from "react";
import {
  buildE2eSdlcCommand,
  getLauncherWarnings,
  hasControlChars,
  isExternalOrTraversalPath,
  MAX_PROMPT_FILE_LENGTH,
  MAX_PROMPT_TEXT_LENGTH,
  normalizeLauncherConfig,
} from "../lib/command";
import {
  DEFAULT_SPEC_INIT_COMMAND,
  getRepoChoices,
  type CockpitSnapshot,
  type HostCapabilitiesSnapshot,
  type LauncherConfig,
  type LauncherPreset,
} from "../types";
import { PresetManager } from "./PresetManager";

export interface LauncherViewProps {
  snapshot: CockpitSnapshot;
  config: LauncherConfig;
  capabilities: HostCapabilitiesSnapshot;
  presets: LauncherPreset[];
  selectedPresetId: string;
  presetNameDraft: string;
  presetError?: { error_code: string | null; error_message: string } | null;
  repoError?: { error_code: string | null; error_message: string } | null;
  promptFileExists?: boolean | null;
  serverWarnings?: string[];
  busy?: boolean;
  onConfigChange: (next: LauncherConfig) => void;
  onSelectRepo: (repoPath: string) => Promise<void> | void;
  onSelectPreset: (presetId: string) => void;
  onPresetNameDraftChange: (name: string) => void;
  onSavePreset: (name: string, presetId: string | null) => Promise<void> | void;
  onDeletePreset: (presetId: string) => Promise<void> | void;
  onClearPresetError?: () => void;
  onClearRepoError?: () => void;
  onRunCurrentChat: (command: string) => Promise<void> | void;
  onRunBackground: (command: string) => Promise<void> | void;
  onCopyCommand: (command: string) => Promise<void> | void;
  onCopyInitCommand: (initCmd: string) => Promise<void> | void;
}

interface FlagDescriptor {
  key: "swarm" | "council" | "boost" | "auto_approve" | "no_visuals" | "watch_ci";
  label: string;
  description: string;
  lockedUnderNoOptionals: boolean;
}

const FLAG_DESCRIPTORS: FlagDescriptor[] = [
  {
    key: "swarm",
    label: "--swarm",
    description: "Native multi-agent swarm (Phase 5.5 + 9)",
    lockedUnderNoOptionals: false,
  },
  {
    key: "council",
    label: "--council",
    description: "Tri-role Architect Council gate",
    lockedUnderNoOptionals: true,
  },
  {
    key: "boost",
    label: "--boost",
    description: "4-lens adversarial audit + state sim",
    lockedUnderNoOptionals: true,
  },
  {
    key: "auto_approve",
    label: "--auto-approve",
    description: "Skip Phase 5.5 human pause",
    lockedUnderNoOptionals: false,
  },
  {
    key: "no_visuals",
    label: "--no-visuals",
    description: "Skip Phase 5.5 HTML generation",
    lockedUnderNoOptionals: false,
  },
  {
    key: "watch_ci",
    label: "--watch-ci",
    description: "Wait for green gh pr checks",
    lockedUnderNoOptionals: false,
  },
];

export function LauncherView({
  snapshot,
  config,
  capabilities,
  presets,
  selectedPresetId,
  presetNameDraft,
  presetError = null,
  repoError = null,
  promptFileExists = null,
  serverWarnings = [],
  busy = false,
  onConfigChange,
  onSelectRepo,
  onSelectPreset,
  onPresetNameDraftChange,
  onSavePreset,
  onDeletePreset,
  onClearPresetError,
  onClearRepoError,
  onRunCurrentChat,
  onRunBackground,
  onCopyCommand,
  onCopyInitCommand,
}: LauncherViewProps) {
  const [customRepoPath, setCustomRepoPath] = useState("");

  const normConfig = normalizeLauncherConfig(config);
  const command = buildE2eSdlcCommand(normConfig);
  const isNoOptionals = normConfig.mode === "no_optionals";
  const isSpecInitialized = snapshot.spec_kit.initialized;
  const initCommand = snapshot.spec_kit.init_command || DEFAULT_SPEC_INIT_COMMAND;
  const dispatchEnabled =
    capabilities.message && isSpecInitialized && snapshot.repo_valid && !busy;

  const localWarnings = getLauncherWarnings(normConfig);
  const redundantWarning = normConfig.auto_approve && normConfig.no_visuals;
  const mergedWarnings = Array.from(
    new Set([...localWarnings, ...serverWarnings]),
  ).filter((w) => !w.startsWith("--prompt is empty"));

  const repoChoices = getRepoChoices(snapshot);

  const handleModeChange = (mode: "full" | "no_optionals") => {
    onConfigChange(normalizeLauncherConfig({ ...config, mode }));
  };

  const handleToggleFlag = (key: FlagDescriptor["key"]) => {
    if (isNoOptionals && (key === "council" || key === "boost")) {
      return;
    }
    onConfigChange(
      normalizeLauncherConfig({
        ...config,
        [key]: !config[key],
      }),
    );
  };

  const renderPromptFileStatus = () => {
    const pf = normConfig.prompt_file.trim();
    if (!pf) {
      return <span className="muted">Enter a workspace-relative or absolute path.</span>;
    }
    if (hasControlChars(normConfig.prompt_file)) {
      return (
        <span className="pill pill-danger">
          Invalid control characters in path
        </span>
      );
    }
    if (isExternalOrTraversalPath(pf) && promptFileExists === null) {
      return (
        <span className="pill pill-warning">
          Outside active repository — existence unverified
        </span>
      );
    }
    if (promptFileExists === true) {
      return <span className="pill pill-success">Prompt file found in workspace</span>;
    }
    if (promptFileExists === false) {
      return (
        <span className="pill pill-danger">Prompt file not found in workspace</span>
      );
    }
    return <span className="muted">Workspace path ready</span>;
  };

  return (
    <div className="stack" data-testid="launcher-view">
      {repoError || (!snapshot.repo_valid && snapshot.repo_error) ? (
        <div className="banner banner-danger" role="alert">
          <div className="row-between">
            <span className="mono" style={{ fontWeight: 600 }}>
              {repoError?.error_code ?? "invalid_repo_path"}
            </span>
            {onClearRepoError ? (
              <button type="button" className="btn btn-sm" onClick={onClearRepoError}>
                Dismiss
              </button>
            ) : null}
          </div>
          <span>{repoError?.error_message ?? snapshot.repo_error}</span>
        </div>
      ) : null}

      <section className="card" aria-label="Target repository">
        <div className="row-between">
          <h3 className="card-title">Target Repository</h3>
          {isSpecInitialized ? (
            <span className="pill pill-success mono">.specify/ initialized</span>
          ) : (
            <span className="pill pill-warning mono">.specify/ missing</span>
          )}
        </div>

        <div className="row">
          <select
            aria-label="Target repository"
            className="select select-inline mono"
            value={snapshot.active_repo ?? ""}
            disabled={busy}
            onChange={(ev) => {
              if (ev.target.value) {
                void onSelectRepo(ev.target.value);
              }
            }}
          >
            {repoChoices.length === 0 ? (
              <option value="">-- Select or enter a repository path --</option>
            ) : null}
            {repoChoices.map((repo) => (
              <option key={repo.path} value={repo.path}>
                {repo.name} ({repo.path})
              </option>
            ))}
          </select>
        </div>

        <form
          className="row"
          onSubmit={(ev) => {
            ev.preventDefault();
            if (customRepoPath.trim()) {
              void onSelectRepo(customRepoPath.trim());
            }
          }}
        >
          <input
            type="text"
            aria-label="Repository path"
            className="input mono"
            style={{ flex: "1 1 180px", width: "auto" }}
            placeholder="Switch to repository path..."
            value={customRepoPath}
            disabled={busy}
            onChange={(ev) => setCustomRepoPath(ev.target.value)}
          />
          <button
            type="submit"
            className="btn btn-sm"
            disabled={!customRepoPath.trim() || busy}
          >
            Switch Repo
          </button>
        </form>

        {!isSpecInitialized ? (
          <div className="banner banner-warning" role="status">
            <strong>Spec-Kit Not Initialized (.specify/ missing)</strong>
            <span className="muted">
              Chat dispatch is disabled until Spec-Kit is initialized. Run this
              command in your repository or copy it below:
            </span>
            <div className="row-between card-subtle">
              <code className="mono truncate">{initCommand}</code>
              <button
                type="button"
                className="btn btn-sm btn-primary"
                onClick={() => void onCopyInitCommand(initCommand)}
              >
                Copy Init
              </button>
            </div>
          </div>
        ) : null}
      </section>

      <section className="card" aria-label="Pipeline mode and flags">
        <div className="row-between">
          <h3 className="card-title">Pipeline Mode &amp; Flags</h3>
          <div className="tab-group" role="group" aria-label="Pipeline mode">
            <button
              type="button"
              className={`tab-btn mono${!isNoOptionals ? " active" : ""}`}
              aria-pressed={!isNoOptionals}
              onClick={() => handleModeChange("full")}
            >
              --full
            </button>
            <button
              type="button"
              className={`tab-btn mono${isNoOptionals ? " active" : ""}`}
              aria-pressed={isNoOptionals}
              onClick={() => handleModeChange("no_optionals")}
            >
              --no-optionals
            </button>
          </div>
        </div>

        {isNoOptionals ? (
          <div className="banner banner-info" role="status">
            <span>
              <strong>--no-optionals active:</strong>{" "}
              <code className="mono">--boost</code> and{" "}
              <code className="mono">--council</code> were cleared and disabled
              (Phases 4, 6, 8, 10 skipped). Orthogonal flags remain toggleable.
            </span>
          </div>
        ) : null}

        <div className="flags-grid">
          {FLAG_DESCRIPTORS.map((flag) => {
            const disabled = isNoOptionals && flag.lockedUnderNoOptionals;
            const checked = !disabled && normConfig[flag.key];
            return (
              <button
                key={flag.key}
                type="button"
                className={`flag-card${checked ? " selected" : ""}`}
                aria-pressed={checked}
                disabled={disabled}
                onClick={() => handleToggleFlag(flag.key)}
              >
                <div className="row-between">
                  <span className="mono" style={{ fontWeight: 600 }}>
                    {flag.label}
                  </span>
                  <span className="mono" style={{ fontSize: 11 }}>
                    {checked ? "ON" : "OFF"}
                  </span>
                </div>
                <span className="muted">{flag.description}</span>
              </button>
            );
          })}
        </div>

        {redundantWarning ? (
          <div className="banner banner-warning" role="status">
            <span>
              <strong>Redundant flags:</strong>{" "}
              <code className="mono">--no-visuals</code> skips Phase 5.5
              altogether, making <code className="mono">--auto-approve</code>{" "}
              have no effect unless visuals are enabled.
            </span>
          </div>
        ) : null}

        {mergedWarnings
          .filter((w) => !w.includes("--no-visuals"))
          .map((warning) => (
            <div key={warning} className="banner banner-warning" role="status">
              <span>{warning}</span>
            </div>
          ))}
      </section>

      <section className="card" aria-label="Prompt configuration">
        <div className="row-between">
          <h3 className="card-title">--prompt Input</h3>
          <div className="tab-group" role="group" aria-label="Prompt mode">
            <button
              type="button"
              className={`tab-btn${normConfig.prompt_mode === "inline" ? " active" : ""}`}
              aria-pressed={normConfig.prompt_mode === "inline"}
              onClick={() =>
                onConfigChange({ ...config, prompt_mode: "inline" })
              }
            >
              Inline Text
            </button>
            <button
              type="button"
              className={`tab-btn${normConfig.prompt_mode === "file" ? " active" : ""}`}
              aria-pressed={normConfig.prompt_mode === "file"}
              onClick={() => onConfigChange({ ...config, prompt_mode: "file" })}
            >
              File Path
            </button>
          </div>
        </div>

        {normConfig.prompt_mode === "inline" ? (
          <div className="stack">
            <textarea
              aria-label="Inline prompt"
              className="textarea mono"
              maxLength={MAX_PROMPT_TEXT_LENGTH}
              placeholder="Describe the feature or task to execute..."
              value={config.prompt_text}
              onChange={(ev) =>
                onConfigChange({ ...config, prompt_text: ev.target.value })
              }
            />
            <div className="row-between muted">
              <span>Newlines collapse safely on CLI preview.</span>
              <span className="mono tabular-nums">
                {config.prompt_text.length}/{MAX_PROMPT_TEXT_LENGTH}
              </span>
            </div>
          </div>
        ) : (
          <div className="stack">
            <input
              type="text"
              aria-label="Prompt file path"
              className="input mono"
              maxLength={MAX_PROMPT_FILE_LENGTH}
              placeholder="docs/my prompt spec.md"
              value={config.prompt_file}
              onChange={(ev) =>
                onConfigChange({ ...config, prompt_file: ev.target.value })
              }
            />
            <div className="row-between">{renderPromptFileStatus()}</div>
          </div>
        )}
      </section>

      <section className="card" aria-label="Live command preview and launch">
        <div className="row-between">
          <h3 className="card-title">Live Command Preview</h3>
          <span className="muted mono tabular-nums">
            {command.length} chars
          </span>
        </div>

        <pre className="command-pre mono" data-testid="command-preview">
          {command}
        </pre>

        {!capabilities.message ? (
          <div className="banner banner-info" role="status">
            <span>
              <strong>Global / Read-Only Surface:</strong> Conversation
              messaging is unavailable here. Use{" "}
              <strong>Copy Command</strong> to run in your target chat.
            </span>
          </div>
        ) : null}

        <div className="row">
          {capabilities.message ? (
            <>
              <button
                type="button"
                className="btn btn-primary"
                style={{ flex: "1 1 140px" }}
                disabled={!dispatchEnabled}
                onClick={() => void onRunCurrentChat(command)}
              >
                Run in This Chat
              </button>
              {capabilities.backgroundMessageSupported ? (
                <button
                  type="button"
                  className="btn"
                  disabled={!dispatchEnabled}
                  onClick={() => void onRunBackground(command)}
                >
                  Run in Background
                </button>
              ) : (
                <span className="pill muted">
                  Background dispatch unavailable
                </span>
              )}
            </>
          ) : null}

          <button
            type="button"
            className={`btn${!capabilities.message ? " btn-primary" : ""}`}
            style={!capabilities.message ? { flex: "1 1 140px" } : undefined}
            disabled={busy}
            onClick={() => void onCopyCommand(command)}
          >
            Copy Command
          </button>
        </div>
      </section>

      <PresetManager
        presets={presets}
        selectedPresetId={selectedPresetId}
        presetNameDraft={presetNameDraft}
        busy={busy}
        error={presetError}
        onSelectPreset={onSelectPreset}
        onNameDraftChange={onPresetNameDraftChange}
        onSavePreset={onSavePreset}
        onDeletePreset={onDeletePreset}
        onClearError={onClearPresetError}
      />

      {snapshot.recent_launches.length > 0 ? (
        <section className="card" aria-label="Recent launches">
          <h3 className="card-title">
            Recent Launches ({snapshot.recent_launches.length})
          </h3>
          <div className="stack" style={{ gap: 6 }}>
            {snapshot.recent_launches.slice(0, 5).map((launch) => (
              <div key={launch.id} className="row-between card-subtle">
                <span className="mono truncate" style={{ flex: "1 1 160px" }}>
                  {launch.command}
                </span>
                <span className="pill mono">{launch.target}</span>
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
