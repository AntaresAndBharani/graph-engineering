import { useEffect, useState } from "react";
import {
  formatBytes,
  getPhaseStatusDisplay,
  getRepoChoices,
  normalizePhasesList,
  resolveActivePhaseId,
  type ArtifactRef,
  type CockpitSnapshot,
  type HostCapabilitiesSnapshot,
  type PhaseId,
} from "../types";

export interface CockpitViewProps {
  snapshot: CockpitSnapshot;
  capabilities: HostCapabilitiesSnapshot;
  isRefreshing?: boolean;
  lastOpenedArtifactPath?: string | null;
  repoError?: { error_code: string | null; error_message: string } | null;
  onSelectRepo: (repoPath: string, featureDir?: string | null) => Promise<void> | void;
  onRefresh: () => Promise<void> | void;
  onDismissTelemetry: (runId?: string | null) => Promise<void> | void;
  onOpenArtifact: (artifact: ArtifactRef) => Promise<void> | void;
  onOpenPrLink: (url: string) => Promise<void> | void;
  onOpenLauncher?: () => void;
  onClearRepoError?: () => void;
}

export function CockpitView({
  snapshot,
  capabilities,
  isRefreshing = false,
  lastOpenedArtifactPath = null,
  repoError = null,
  onSelectRepo,
  onRefresh,
  onDismissTelemetry,
  onOpenArtifact,
  onOpenPrLink,
  onOpenLauncher,
  onClearRepoError,
}: CockpitViewProps) {
  const [selectedPhaseId, setSelectedPhaseId] = useState<PhaseId>(() =>
    resolveActivePhaseId(snapshot),
  );
  const [customRepoPath, setCustomRepoPath] = useState("");

  useEffect(() => {
    setSelectedPhaseId(resolveActivePhaseId(snapshot));
  }, [snapshot.active_repo, snapshot.spec_kit.active_feature_dir]);

  const phases = normalizePhasesList(snapshot);
  const selectedPhase =
    phases.find((p) => p.id === selectedPhaseId) ?? phases[0];
  const selectedPhaseDisplay = getPhaseStatusDisplay(
    selectedPhase.status,
    selectedPhase.status === "waiting_approval"
      ? snapshot.telemetry?.heartbeat_age_minutes
      : null,
  );

  const repoChoices = getRepoChoices(snapshot);
  const existingArtifactsCount = snapshot.artifacts.filter(
    (a) => a.exists,
  ).length;

  const renderPrStatus = () => {
    const { pr } = snapshot;
    if (pr.state === "pending") {
      return (
        <span className="pill pill-info" role="status">
          {pr.status_reason || "Refreshing PR status..."}
        </span>
      );
    }
    if (pr.state === "unavailable") {
      return (
        <span
          className="pill pill-warning"
          title={pr.status_reason ?? "gh CLI unavailable"}
          role="status"
        >
          PR Unavailable{pr.status_reason ? ` — ${pr.status_reason}` : ""}
        </span>
      );
    }
    if (pr.state === "none") {
      return <span className="muted mono">No open PR · CI: none</span>;
    }

    const ciTone =
      pr.ci_rollup === "passing"
        ? "pill-success"
        : pr.ci_rollup === "failing"
          ? "pill-danger"
          : "pill-warning";

    return (
      <div className="row" style={{ gap: 6 }}>
        {pr.url ? (
          <button
            type="button"
            className="btn btn-sm mono"
            onClick={() => void onOpenPrLink(pr.url!)}
            title={
              capabilities.openLinks
                ? "Open PR in browser"
                : "Copy PR URL"
            }
          >
            PR #{pr.number} ({pr.state})
          </button>
        ) : (
          <span className="pill mono">
            PR #{pr.number} ({pr.state})
          </span>
        )}
        <span className={`pill mono ${ciTone}`}>
          CI {pr.ci_rollup} ({pr.checks_passed}/{pr.checks_total})
        </span>
      </div>
    );
  };

  const renderTelemetryBanner = () => {
    const tel = snapshot.telemetry;
    if (!tel) {
      return null;
    }

    if (tel.status === "waiting_approval") {
      return (
        <section
          className="banner banner-warning"
          aria-label="Approval pause telemetry"
        >
          <div className="row-between">
            <strong>
              Waiting for Approval · {tel.heartbeat_age_minutes}m
            </strong>
            <div className="row" style={{ gap: 6 }}>
              <span className="pill pill-warning mono">
                Human Gate · Non-Stale
              </span>
              <button
                type="button"
                className="btn btn-sm"
                aria-label="Dismiss telemetry banner"
                onClick={() => void onDismissTelemetry(tel.run_id)}
              >
                Dismiss
              </button>
            </div>
          </div>
          <span className="muted">
            Pipeline paused at Phase {tel.current_phase} awaiting operator
            sign-off. Excluded from 30-minute staleness marking.
          </span>
          {tel.flags.length > 0 ? (
            <div className="row" style={{ gap: 4 }}>
              {tel.flags.map((flag) => (
                <span key={flag} className="pill mono">
                  {flag}
                </span>
              ))}
            </div>
          ) : null}
        </section>
      );
    }

    if (tel.stale) {
      return (
        <section
          className="banner banner-danger"
          aria-label="Stale telemetry banner"
        >
          <div className="row-between">
            <strong>
              Stale Running Telemetry · {tel.heartbeat_age_minutes}m (&gt;30m)
            </strong>
            <button
              type="button"
              className="btn btn-sm btn-danger"
              onClick={() => void onDismissTelemetry(tel.run_id)}
            >
              Dismiss Run
            </button>
          </div>
          <span className="muted">
            Stalled at Phase {tel.current_phase}; completed local artifacts remain
            unmasked. Dismissing clears telemetry without changing repo files.
          </span>
        </section>
      );
    }

    return (
      <section className="banner banner-info" aria-label="Live telemetry banner">
        <div className="row-between">
          <div className="row" style={{ gap: 6 }}>
            <span className="pill pill-info mono">LIVE</span>
            <strong>
              Phase {tel.current_phase} ({tel.status})
            </strong>
          </div>
          {tel.flags.length > 0 ? (
            <div className="row" style={{ gap: 4 }}>
              {tel.flags.map((flag) => (
                <span key={flag} className="pill mono">
                  {flag}
                </span>
              ))}
            </div>
          ) : null}
        </div>
      </section>
    );
  };

  return (
    <div className="stack" data-testid="cockpit-view">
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

      <section className="card" aria-label="Active repository">
        <div className="row-between">
          <span className="muted">
            Active Repository (Recent: {snapshot.recent_repos.length}/10)
          </span>
          <button
            type="button"
            className="btn btn-sm"
            aria-label="Refresh snapshot"
            disabled={isRefreshing}
            onClick={() => void onRefresh()}
          >
            {isRefreshing ? "Refreshing..." : "Refresh"}
          </button>
        </div>

        <div className="row">
          <select
            aria-label="Active repository"
            className="select select-inline mono"
            value={snapshot.active_repo ?? ""}
            onChange={(ev) => {
              if (ev.target.value) {
                void onSelectRepo(ev.target.value);
              }
            }}
          >
            {repoChoices.length === 0 ? (
              <option value="">-- No repository selected --</option>
            ) : null}
            {repoChoices.map((repo) => (
              <option key={repo.path} value={repo.path}>
                {repo.name} ({repo.path})
              </option>
            ))}
          </select>

          {snapshot.spec_kit.available_features.length > 1 &&
          snapshot.active_repo ? (
            <select
              aria-label="Active feature"
              className="select mono"
              style={{ width: "auto", minWidth: 160 }}
              value={snapshot.spec_kit.active_feature_dir ?? ""}
              onChange={(ev) =>
                void onSelectRepo(snapshot.active_repo!, ev.target.value || null)
              }
            >
              {snapshot.spec_kit.available_features.map((feat) => (
                <option key={feat} value={feat}>
                  {feat}
                </option>
              ))}
            </select>
          ) : null}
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
            aria-label="Open repository path"
            className="input mono"
            style={{ flex: "1 1 180px", width: "auto" }}
            placeholder="Open repository path..."
            value={customRepoPath}
            onChange={(ev) => setCustomRepoPath(ev.target.value)}
          />
          <button
            type="submit"
            className="btn btn-sm"
            disabled={!customRepoPath.trim()}
          >
            Open
          </button>
        </form>

        <div className="row-between muted mono">
          <span className="truncate">
            {snapshot.active_repo ?? "Select a local repository to monitor"}
          </span>
          <span>source: {snapshot.spec_kit.feature_source}</span>
        </div>
      </section>

      <section className="card" aria-label="Git and PR status">
        <div className="row-between">
          <div className="row" style={{ gap: 6 }}>
            <span className="mono" style={{ fontWeight: 600 }}>
              {snapshot.git.is_git_repo
                ? snapshot.git.branch || "(detached)"
                : "Not a git repo"}
            </span>
            {snapshot.git.is_git_repo ? (
              <span
                className={`pill mono ${
                  snapshot.git.dirty ? "pill-warning" : "pill-success"
                }`}
              >
                {snapshot.git.dirty
                  ? `${snapshot.git.changed_files} dirty`
                  : "Clean"}
              </span>
            ) : null}
            {snapshot.git.ahead > 0 ? (
              <span className="muted mono">↑{snapshot.git.ahead}</span>
            ) : null}
            {snapshot.git.behind > 0 ? (
              <span className="muted mono">↓{snapshot.git.behind}</span>
            ) : null}
          </div>
          <span className="muted mono">
            {snapshot.spec_kit.active_feature_dir ?? "No active feature"}
          </span>
        </div>

        <div
          className="row-between"
          style={{
            paddingTop: 6,
            borderTop: "1px solid var(--color-border-secondary, var(--sdlc-border-secondary))",
          }}
        >
          {renderPrStatus()}
        </div>
      </section>

      {renderTelemetryBanner()}

      <section className="card" aria-label="13-milestone pipeline stepper">
        <div className="row-between">
          <h3 className="card-title">
            13-Milestone Pipeline Stepper (Phase 0..11 + 5.5)
          </h3>
          <span className="muted mono">Select a phase to inspect</span>
        </div>

        <div className="stepper-list">
          {phases.map((phase) => {
            const isSelected = phase.id === selectedPhase.id;
            const badge = getPhaseStatusDisplay(
              phase.status,
              phase.status === "waiting_approval"
                ? snapshot.telemetry?.heartbeat_age_minutes
                : null,
            );
            return (
              <button
                key={phase.id}
                type="button"
                className={`phase-row${isSelected ? " selected" : ""}`}
                aria-current={isSelected ? "step" : undefined}
                onClick={() => setSelectedPhaseId(phase.id)}
              >
                <div className="row" style={{ gap: 6, minWidth: 0 }}>
                  <span className="mono muted" style={{ fontWeight: 600 }}>
                    P{phase.id}
                  </span>
                  <span className="truncate" style={{ fontWeight: 500 }}>
                    {phase.label}
                  </span>
                  {phase.optional_gate ? (
                    <span className="pill mono" style={{ fontSize: 10 }}>
                      opt
                    </span>
                  ) : null}
                  {phase.id === "5.5" ? (
                    <span
                      className="pill pill-warning mono"
                      style={{ fontSize: 10 }}
                    >
                      gate
                    </span>
                  ) : null}
                </div>
                <div className="row" style={{ gap: 5, flexShrink: 0 }}>
                  {phase.source === "telemetry" ? (
                    <span
                      className="pill pill-info mono"
                      style={{ fontSize: 10 }}
                    >
                      LIVE
                    </span>
                  ) : null}
                  <span className={`pill ${badge.toneClass}`}>
                    {badge.label}
                  </span>
                </div>
              </button>
            );
          })}
        </div>

        <div className="card-subtle stack" style={{ gap: 6 }}>
          <div className="row-between">
            <div className="row" style={{ gap: 6 }}>
              <span className="pill mono">Phase {selectedPhase.id}</span>
              <strong>{selectedPhase.label}</strong>
            </div>
            <div className="row" style={{ gap: 6 }}>
              <span className="pill mono">source: {selectedPhase.source}</span>
              <span className={`pill ${selectedPhaseDisplay.toneClass}`}>
                {selectedPhaseDisplay.label}
              </span>
            </div>
          </div>
          <span>{selectedPhase.detail || "No detail reported."}</span>
          {selectedPhase.updated_at ? (
            <span className="muted mono">
              updated: {selectedPhase.updated_at}
            </span>
          ) : null}
        </div>
      </section>

      <section className="card" aria-label="tasks.md progress">
        <div className="row-between">
          <h3 className="card-title">tasks.md Progress</h3>
          <span className="mono tabular-nums" style={{ fontWeight: 600 }}>
            {snapshot.tasks_progress.completed}/{snapshot.tasks_progress.total} ·{" "}
            {snapshot.tasks_progress.percent}%
          </span>
        </div>
        <div
          className="progress-track"
          role="progressbar"
          aria-valuenow={snapshot.tasks_progress.percent}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="tasks.md completion percentage"
        >
          <div
            className="progress-fill"
            style={{ width: `${snapshot.tasks_progress.percent}%` }}
          />
        </div>
        {snapshot.tasks_progress.total === 0 ? (
          <span className="muted">
            No task checkboxes parsed yet (0/0 -&gt; 0%).
          </span>
        ) : null}
      </section>

      <section className="card" aria-label="Spec-Kit artifacts">
        <div className="row-between">
          <h3 className="card-title">
            Spec-Kit Artifacts ({existingArtifactsCount} files)
          </h3>
          <span className="muted mono">Click to inspect</span>
        </div>

        {snapshot.artifacts.length === 0 ? (
          <div className="card-subtle stack" style={{ alignItems: "center" }}>
            <span className="muted">No feature artifacts found yet.</span>
            {onOpenLauncher ? (
              <button
                type="button"
                className="btn btn-sm btn-primary"
                onClick={onOpenLauncher}
              >
                Open Launcher
              </button>
            ) : null}
          </div>
        ) : (
          <div className="stack" style={{ gap: 5 }}>
            {snapshot.artifacts.map((artifact) => {
              if (!artifact.exists) {
                return (
                  <div key={artifact.key} className="artifact-missing">
                    <span className="mono truncate">{artifact.label}</span>
                    <span className="muted">Not created yet</span>
                  </div>
                );
              }
              const isActive =
                lastOpenedArtifactPath === artifact.relative_path;
              return (
                <button
                  key={artifact.key}
                  type="button"
                  className={`artifact-btn${isActive ? " active" : ""}`}
                  onClick={() => void onOpenArtifact(artifact)}
                >
                  <span className="mono truncate">{artifact.label}</span>
                  <span className="muted mono" style={{ flexShrink: 0 }}>
                    {formatBytes(artifact.size_bytes)}
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
