export type PipelineMode = "full" | "no_optionals";
export type PromptMode = "inline" | "file";
export type LaunchTarget = "current" | "new_background" | "copied";

export type PhaseId =
  | "0"
  | "1"
  | "2"
  | "3"
  | "4"
  | "5"
  | "5.5"
  | "6"
  | "7"
  | "8"
  | "9"
  | "10"
  | "11";

export type RunStatus = "running" | "waiting_approval" | "completed" | "failed";

export type PhaseDisplayStatus =
  | "idle"
  | "in_progress"
  | "waiting_approval"
  | "completed"
  | "failed"
  | "skipped"
  | "stale";

export type ViewHint =
  | "cockpit"
  | "launcher"
  | "inline-launcher"
  | "inline-status";

export type FeatureSource = "feature_json" | "branch" | "latest_dir" | "none";

export type PrState =
  | "open"
  | "merged"
  | "closed"
  | "pending"
  | "none"
  | "unavailable";

export type CiRollup =
  | "passing"
  | "pending"
  | "failing"
  | "none"
  | "unavailable";

export type ErrorCode =
  | "invalid_repo_path"
  | "preset_name_empty"
  | "preset_name_conflict"
  | "max_presets_reached"
  | "preset_not_found"
  | "invalid_config";

export interface RepoEntry {
  path: string;
  name: string;
  last_opened_at: string;
}

export interface LauncherConfig {
  mode: PipelineMode;
  swarm: boolean;
  council: boolean;
  boost: boolean;
  auto_approve: boolean;
  no_visuals: boolean;
  watch_ci: boolean;
  prompt_mode: PromptMode;
  prompt_text: string;
  prompt_file: string;
}

export interface LauncherPreset {
  id: string;
  name: string;
  config: LauncherConfig;
  created_at: string;
  updated_at: string;
}

export interface LaunchRecord {
  id: string;
  repo_path: string;
  command: string;
  target: LaunchTarget;
  launched_at: string;
}

export interface SpecKitStatus {
  initialized: boolean;
  init_command: string;
  active_feature_dir: string | null;
  feature_source: FeatureSource;
  available_features: string[];
}

export interface PhaseSnapshot {
  id: PhaseId;
  label: string;
  optional_gate: boolean;
  status: PhaseDisplayStatus;
  source: "telemetry" | "inferred" | "idle";
  detail: string;
  updated_at: string | null;
}

export interface TasksProgress {
  total: number;
  completed: number;
  percent: number;
}

export interface ArtifactRef {
  key: string;
  label: string;
  relative_path: string;
  exists: boolean;
  file_uri: string | null;
  size_bytes: number | null;
  modified_at: string | null;
}

export interface GitSummary {
  is_git_repo: boolean;
  branch: string | null;
  dirty: boolean;
  changed_files: number;
  ahead: number;
  behind: number;
  error: string | null;
}

export interface PrSummary {
  state: PrState;
  number: number | null;
  title: string | null;
  url: string | null;
  ci_rollup: CiRollup;
  checks_total: number;
  checks_passed: number;
  checks_failed: number;
  checks_pending: number;
  cached_at: string | null;
  status_reason: string | null;
}

export interface TelemetrySummary {
  run_id: string;
  status: RunStatus;
  stale: boolean;
  heartbeat_age_minutes: number;
  flags: string[];
  current_phase: PhaseId;
  heartbeat_at: string;
}

export interface CockpitSnapshot {
  generated_at: string;
  view_hint: ViewHint;
  initial_preset_id: string | null;
  active_repo: string | null;
  repo_valid: boolean;
  repo_error: string | null;
  spec_kit: SpecKitStatus;
  phases: PhaseSnapshot[];
  tasks_progress: TasksProgress;
  artifacts: ArtifactRef[];
  git: GitSummary;
  pr: PrSummary;
  telemetry: TelemetrySummary | null;
  recent_repos: RepoEntry[];
  presets: LauncherPreset[];
  recent_launches: LaunchRecord[];
}

export interface ToolEnvelope {
  ok: boolean;
  error_code: ErrorCode | null;
  error_message: string | null;
}

export interface SelectRepoResult extends ToolEnvelope {
  snapshot: CockpitSnapshot;
}

export interface SavePresetResult extends ToolEnvelope {
  preset: LauncherPreset | null;
  presets: LauncherPreset[];
}

export interface DeletePresetResult extends ToolEnvelope {
  deleted: boolean;
  deleted_id: string;
  presets: LauncherPreset[];
}

export interface CommandBuildResult extends ToolEnvelope {
  command: string;
  normalized_config: LauncherConfig;
  warnings: string[];
  prompt_file_exists: boolean | null;
  spec_kit_initialized: boolean;
}

export interface RecordLaunchResult extends ToolEnvelope {
  launch: LaunchRecord | null;
  recent_launches: LaunchRecord[];
}

export interface ClearTelemetryResult extends ToolEnvelope {
  cleared_count: number;
  snapshot: CockpitSnapshot;
}

export interface HostCapabilitiesSnapshot {
  message: boolean;
  openLinks: boolean;
  serverTools: boolean;
  backgroundMessageSupported: boolean;
}

export interface ToastNotice {
  id: number;
  kind: "info" | "success" | "warning" | "error";
  title: string;
  detail: string;
  copyValue?: string;
}

export const DEFAULT_LAUNCHER_CONFIG: LauncherConfig = {
  mode: "full",
  swarm: false,
  council: false,
  boost: false,
  auto_approve: false,
  no_visuals: false,
  watch_ci: false,
  prompt_mode: "inline",
  prompt_text: "",
  prompt_file: "",
};

export const DEFAULT_SPEC_INIT_COMMAND =
  "specify init --here --integration agy --script py";

export const CANONICAL_MILESTONES: ReadonlyArray<{
  id: PhaseId;
  shortLabel: string;
  label: string;
  optional: boolean;
  isGate?: boolean;
}> = [
  { id: "0", shortLabel: "Pre-Flight", label: "Pre-Flight & Discovery", optional: false },
  { id: "1", shortLabel: "Grill-Me", label: "Requirement Discovery (/grill-me)", optional: false },
  { id: "2", shortLabel: "Constitution", label: "Governance (constitution)", optional: false },
  { id: "3", shortLabel: "Specify", label: "Feature Spec (specify)", optional: false },
  { id: "4", shortLabel: "Clarify", label: "Spec Clarification (clarify)", optional: true },
  { id: "5", shortLabel: "Plan", label: "Technical Plan (plan)", optional: false },
  {
    id: "5.5",
    shortLabel: "Visual Gate",
    label: "Visual Gate (architecture & mockups)",
    optional: false,
    isGate: true,
  },
  { id: "6", shortLabel: "Checklist", label: "Quality Checklist (checklist)", optional: true },
  { id: "7", shortLabel: "Tasks", label: "Task Breakdown (tasks)", optional: false },
  { id: "8", shortLabel: "Analyze", label: "Cross-Artifact Analysis (analyze)", optional: true },
  { id: "9", shortLabel: "Implement", label: "Implementation (implement)", optional: false },
  { id: "10", shortLabel: "Converge", label: "Convergence (converge)", optional: true },
  { id: "11", shortLabel: "PR & CI", label: "PR & CI Verification", optional: false },
];

export function getRepoChoices(
  snapshot: CockpitSnapshot,
): Array<{ path: string; name: string }> {
  const seen = new Set<string>();
  const list: Array<{ path: string; name: string }> = [];
  if (snapshot.active_repo) {
    seen.add(snapshot.active_repo);
    const parts = snapshot.active_repo.split(/[\\/]/).filter(Boolean);
    list.push({
      path: snapshot.active_repo,
      name: parts[parts.length - 1] || snapshot.active_repo,
    });
  }
  for (const repo of snapshot.recent_repos) {
    if (!seen.has(repo.path)) {
      seen.add(repo.path);
      list.push({ path: repo.path, name: repo.name });
    }
  }
  return list;
}

export function getPhaseStatusDisplay(
  status: PhaseDisplayStatus,
  heartbeatAgeMinutes?: number | null,
): { label: string; toneClass: string } {
  switch (status) {
    case "completed":
      return { label: "Completed", toneClass: "pill-success" };
    case "in_progress":
      return { label: "In Progress", toneClass: "pill-info" };
    case "waiting_approval": {
      const suffix =
        typeof heartbeatAgeMinutes === "number"
          ? ` · ${heartbeatAgeMinutes}m`
          : "";
      return {
        label: `Waiting for Approval${suffix}`,
        toneClass: "pill-warning",
      };
    }
    case "stale":
      return { label: "Stale", toneClass: "pill-danger" };
    case "failed":
      return { label: "Failed", toneClass: "pill-danger" };
    case "skipped":
      return { label: "Skipped", toneClass: "" };
    default:
      return { label: "Idle", toneClass: "" };
  }
}

export function normalizePhasesList(snapshot: CockpitSnapshot): PhaseSnapshot[] {
  if (snapshot.phases.length > 0) {
    return snapshot.phases;
  }
  return CANONICAL_MILESTONES.map((m) => ({
    id: m.id,
    label: m.label,
    optional_gate: m.optional,
    status: "idle",
    source: "idle",
    detail: "Idle",
    updated_at: null,
  }));
}

export function resolveActivePhaseId(snapshot: CockpitSnapshot): PhaseId {
  if (snapshot.telemetry?.current_phase) {
    return snapshot.telemetry.current_phase;
  }
  const phases = normalizePhasesList(snapshot);
  const active = phases.find(
    (p) =>
      p.status === "waiting_approval" ||
      p.status === "in_progress" ||
      p.status === "stale" ||
      p.status === "failed",
  );
  if (active) {
    return active.id;
  }
  const completed = [...phases].reverse().find((p) => p.status === "completed");
  return completed ? completed.id : "0";
}

export function formatBytes(bytes: number | null): string {
  if (bytes === null || bytes === undefined) {
    return "—";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  return `${(bytes / 1024).toFixed(1)} KiB`;
}
