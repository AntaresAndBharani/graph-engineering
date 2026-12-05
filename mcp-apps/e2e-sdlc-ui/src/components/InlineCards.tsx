import { buildE2eSdlcCommand, normalizeLauncherConfig } from "../lib/command";
import {
  CANONICAL_MILESTONES,
  DEFAULT_SPEC_INIT_COMMAND,
  getPhaseStatusDisplay,
  normalizePhasesList,
  resolveActivePhaseId,
  type CockpitSnapshot,
  type HostCapabilitiesSnapshot,
  type LauncherConfig,
  type LauncherPreset,
} from "../types";

export interface InlineLauncherCardProps {
  snapshot: CockpitSnapshot;
  config: LauncherConfig;
  capabilities: HostCapabilitiesSnapshot;
  presets: LauncherPreset[];
  selectedPresetId: string;
  busy?: boolean;
  onConfigChange: (next: LauncherConfig) => void;
  onSelectPreset: (presetId: string) => void;
  onRunCurrentChat: (command: string) => Promise<void> | void;
  onCopyCommand: (command: string) => Promise<void> | void;
  onCopyInitCommand: (initCmd: string) => Promise<void> | void;
  onOpenFullCockpit: () => void;
}

const COMPACT_FLAGS: Array<{
  key: "swarm" | "council" | "boost" | "auto_approve" | "no_visuals" | "watch_ci";
  label: string;
}> = [
  { key: "swarm", label: "--swarm" },
  { key: "council", label: "--council" },
  { key: "boost", label: "--boost" },
  { key: "auto_approve", label: "--auto-approve" },
  { key: "no_visuals", label: "--no-visuals" },
  { key: "watch_ci", label: "--watch-ci" },
];

export function InlineLauncherCard({
  snapshot,
  config,
  capabilities,
  presets,
  selectedPresetId,
  busy = false,
  onConfigChange,
  onSelectPreset,
  onRunCurrentChat,
  onCopyCommand,
  onCopyInitCommand,
  onOpenFullCockpit,
}: InlineLauncherCardProps) {
  const norm = normalizeLauncherConfig(config);
  const command = buildE2eSdlcCommand(norm);
  const isNoOptionals = norm.mode === "no_optionals";
  const dispatchEnabled =
    capabilities.message && snapshot.spec_kit.initialized && snapshot.repo_valid && !busy;
  const initCmd = snapshot.spec_kit.init_command || DEFAULT_SPEC_INIT_COMMAND;
  const repoLabel =
    snapshot.active_repo?.split(/[\\/]/).filter(Boolean).pop() ??
    "No repository";

  return (
    <section className="inline-card" data-testid="inline-launcher-card">
      <div className="row-between">
        <div className="row" style={{ gap: 6 }}>
          <strong style={{ fontSize: 12 }}>Launch /e2e-sdlc</strong>
          <span className="pill mono">{repoLabel}</span>
        </div>
        <select
          aria-label="Inline preset selector"
          className="select mono"
          style={{ width: "auto", maxWidth: 180, padding: "3px 6px" }}
          value={selectedPresetId}
          onChange={(ev) => onSelectPreset(ev.target.value)}
        >
          <option value="">Preset...</option>
          {presets.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>

      {!snapshot.spec_kit.initialized ? (
        <div className="banner banner-warning" style={{ padding: "5px 8px" }}>
          <div className="row-between">
            <span style={{ fontSize: 11 }}>
              .specify/ missing — chat dispatch disabled
            </span>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => void onCopyInitCommand(initCmd)}
            >
              Copy Init
            </button>
          </div>
        </div>
      ) : null}

      <div className="row" style={{ gap: 4 }}>
        <button
          type="button"
          className="btn btn-sm mono"
          onClick={() =>
            onConfigChange(
              normalizeLauncherConfig({
                ...config,
                mode: isNoOptionals ? "full" : "no_optionals",
              }),
            )
          }
        >
          {isNoOptionals ? "--no-optionals" : "--full"}
        </button>

        {COMPACT_FLAGS.map((flag) => {
          const locked =
            isNoOptionals && (flag.key === "council" || flag.key === "boost");
          const active = !locked && norm[flag.key];
          return (
            <button
              key={flag.key}
              type="button"
              className={`btn btn-sm mono${active ? " btn-primary" : ""}`}
              disabled={locked}
              aria-pressed={active}
              onClick={() =>
                onConfigChange(
                  normalizeLauncherConfig({
                    ...config,
                    [flag.key]: !config[flag.key],
                  }),
                )
              }
            >
              {flag.label}
            </button>
          );
        })}
      </div>

      <input
        type="text"
        aria-label="Inline prompt input"
        className="input mono"
        placeholder={
          norm.prompt_mode === "file"
            ? "Prompt file path..."
            : "Feature description..."
        }
        value={
          norm.prompt_mode === "file" ? config.prompt_file : config.prompt_text
        }
        onChange={(ev) =>
          onConfigChange(
            norm.prompt_mode === "file"
              ? { ...config, prompt_file: ev.target.value }
              : { ...config, prompt_text: ev.target.value },
          )
        }
      />

      <div className="command-pre mono truncate" title={command}>
        {command}
      </div>

      <div className="row-between">
        <div className="row" style={{ gap: 6 }}>
          {capabilities.message ? (
            <button
              type="button"
              className="btn btn-sm btn-primary"
              disabled={!dispatchEnabled}
              onClick={() => void onRunCurrentChat(command)}
            >
              Run in This Chat
            </button>
          ) : null}
          <button
            type="button"
            className="btn btn-sm"
            disabled={busy}
            onClick={() => void onCopyCommand(command)}
          >
            Copy Command
          </button>
        </div>
        <button
          type="button"
          className="btn btn-sm"
          onClick={onOpenFullCockpit}
        >
          Open Full Cockpit
        </button>
      </div>
    </section>
  );
}

export interface InlineStatusCardProps {
  snapshot: CockpitSnapshot;
  onCopyFeaturePath: (path: string) => Promise<void> | void;
  onOpenFullCockpit: () => void;
}

export function InlineStatusCard({
  snapshot,
  onCopyFeaturePath,
  onOpenFullCockpit,
}: InlineStatusCardProps) {
  const phases = normalizePhasesList(snapshot);
  const activeId = resolveActivePhaseId(snapshot);
  const activePhase = phases.find((p) => p.id === activeId) ?? phases[0];
  const activeDisplay = getPhaseStatusDisplay(
    activePhase.status,
    activePhase.status === "waiting_approval"
      ? snapshot.telemetry?.heartbeat_age_minutes
      : null,
  );
  const repoLabel =
    snapshot.active_repo?.split(/[\\/]/).filter(Boolean).pop() ??
    "No repository";

  const prLabel =
    snapshot.pr.state === "pending"
      ? "PR: Refreshing..."
      : snapshot.pr.state === "unavailable"
        ? "PR: Unavailable"
        : snapshot.pr.number
          ? `PR #${snapshot.pr.number} · CI ${snapshot.pr.ci_rollup}`
          : "PR: none";

  const copyTarget =
    snapshot.spec_kit.active_feature_dir ?? snapshot.active_repo ?? "";

  return (
    <section className="inline-card" data-testid="inline-status-card">
      <div className="row-between">
        <div className="row" style={{ gap: 6, minWidth: 0 }}>
          <strong style={{ fontSize: 12 }}>{repoLabel}</strong>
          <span className="muted mono truncate">
            {snapshot.spec_kit.active_feature_dir ?? "0 features"}
          </span>
        </div>
        <span className={`pill mono ${activeDisplay.toneClass}`}>
          P{activePhase.id} · {activeDisplay.label}
        </span>
      </div>

      <div className="inline-strip" role="list" aria-label="13 milestones">
        {CANONICAL_MILESTONES.map((milestone) => {
          const ph = phases.find((p) => p.id === milestone.id);
          const status = ph?.status ?? "idle";
          const isCurrent = milestone.id === activeId;
          return (
            <div
              key={milestone.id}
              className="inline-step"
              role="listitem"
              title={`P${milestone.id} ${milestone.shortLabel}: ${status}`}
              aria-label={`Phase ${milestone.id} ${milestone.shortLabel}: ${status}`}
            >
              <div
                className={`inline-step-bar ${status}${isCurrent ? " current" : ""}`}
              />
              <span className="mono muted" style={{ fontSize: 9 }}>
                {milestone.id}
              </span>
            </div>
          );
        })}
      </div>

      <div className="row-between card-subtle" style={{ padding: "5px 8px" }}>
        <span className="mono" style={{ fontSize: 11 }}>
          Tasks: {snapshot.tasks_progress.completed}/
          {snapshot.tasks_progress.total} ({snapshot.tasks_progress.percent}%)
        </span>
        <span className="mono" style={{ fontSize: 11 }}>
          {prLabel}
        </span>
      </div>

      <div className="row-between">
        <span className="muted truncate" style={{ flex: "1 1 160px" }}>
          {activePhase.detail}
        </span>
        <div className="row" style={{ gap: 6, flexShrink: 0 }}>
          {copyTarget ? (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => void onCopyFeaturePath(copyTarget)}
            >
              Copy Path
            </button>
          ) : null}
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={onOpenFullCockpit}
          >
            Open Full Cockpit
          </button>
        </div>
      </div>
    </section>
  );
}
