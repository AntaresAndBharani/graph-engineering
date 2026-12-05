"""Pydantic v2 domain, persistence, snapshot, and uniform RPC response schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PipelineMode = Literal["full", "no_optionals"]
PromptMode = Literal["inline", "file"]
PhaseId = Literal["0", "1", "2", "3", "4", "5", "5.5", "6", "7", "8", "9", "10", "11"]
PhaseStatus = Literal["idle", "in_progress", "waiting_approval", "completed", "failed", "skipped"]
PhaseDisplayStatus = Literal["idle", "in_progress", "waiting_approval", "completed", "failed", "skipped", "stale"]
PhaseSource = Literal["telemetry", "inferred", "idle"]
RunStatus = Literal["running", "waiting_approval", "completed", "failed"]
LaunchTarget = Literal["current", "new_background", "copied"]
ViewHint = Literal["cockpit", "launcher", "inline-launcher", "inline-status"]
FeatureSource = Literal["feature_json", "branch", "latest_dir", "none"]
PrState = Literal["open", "merged", "closed", "pending", "none", "unavailable"]
CiRollup = Literal["passing", "pending", "failing", "none", "unavailable"]
ErrorCode = Literal[
    "invalid_repo_path",
    "preset_name_empty",
    "preset_name_conflict",
    "max_presets_reached",
    "preset_not_found",
    "invalid_config",
]

PHASE_IDS: tuple[PhaseId, ...] = ("0", "1", "2", "3", "4", "5", "5.5", "6", "7", "8", "9", "10", "11")
OPTIONAL_PHASE_IDS: frozenset[str] = frozenset({"4", "6", "8", "10"})

MAX_RECENT_REPOS = 10
MAX_PRESETS = 25
MAX_RUNS = 20
MAX_RECENT_LAUNCHES = 25
SNAPSHOT_RECENT_LAUNCHES = 5
MAX_PROMPT_TEXT_CHARS = 1500
MAX_PROMPT_FILE_CHARS = 512
MAX_PRESET_NAME_CHARS = 60
MAX_NOTE_CHARS = 500
MAX_LAUNCH_PREVIEW_CHARS = 400
MAX_AVAILABLE_FEATURES = 30
MAX_ARTIFACTS = 30
MAX_SNAPSHOT_BYTES = 65536
STALE_HEARTBEAT_SECONDS = 1800

DEFAULT_INIT_COMMAND = "specify init --here --integration agy --script py"

PHASE_METADATA: tuple[tuple[PhaseId, str, bool], ...] = (
    ("0", "Pre-Flight & Discovery", False),
    ("1", "Requirement Discovery", False),
    ("2", "Governance", False),
    ("3", "Feature Spec", False),
    ("4", "Spec Clarification", True),
    ("5", "Technical Plan", False),
    ("5.5", "Visual Gate", False),
    ("6", "Quality Checklist", True),
    ("7", "Task Breakdown", False),
    ("8", "Cross-Artifact Analysis", True),
    ("9", "Implementation", False),
    ("10", "Convergence", True),
    ("11", "PR & CI Verification", False),
)


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a datetime instance to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def truncate_text(text: str, max_chars: int) -> str:
    """Truncate text to ``max_chars`` characters, appending ``...`` when trimmed."""
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 3] + "..."


class RepoEntry(BaseModel):
    """Persisted recent repository entry."""

    model_config = ConfigDict(extra="ignore")

    path: str
    name: str
    last_opened_at: datetime

    @field_validator("last_opened_at")
    @classmethod
    def _normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class LauncherConfig(BaseModel):
    """User-configurable `/e2e-sdlc` launcher flags and prompt specification."""

    model_config = ConfigDict(extra="ignore")

    mode: PipelineMode = "full"
    swarm: bool = False
    council: bool = False
    boost: bool = False
    auto_approve: bool = False
    no_visuals: bool = False
    watch_ci: bool = False
    prompt_mode: PromptMode = "inline"
    prompt_text: str = ""
    prompt_file: str = ""


class LauncherPreset(BaseModel):
    """Named reusable `/e2e-sdlc` launcher configuration preset."""

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    config: LauncherConfig
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def _normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class PhaseRecord(BaseModel):
    """Single phase telemetry update reported by an executing `/e2e-sdlc` agent."""

    model_config = ConfigDict(extra="ignore")

    status: PhaseStatus
    note: str = ""
    updated_at: datetime

    @field_validator("note")
    @classmethod
    def _cap_note(cls, value: str) -> str:
        return value[:MAX_NOTE_CHARS]

    @field_validator("updated_at")
    @classmethod
    def _normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class TelemetryRun(BaseModel):
    """Durable record of an active or historical `/e2e-sdlc` run."""

    model_config = ConfigDict(extra="ignore")

    run_id: str
    repo_path: str
    feature_dir: str = ""
    flags: list[str] = Field(default_factory=list)
    current_phase: PhaseId = "0"
    status: RunStatus = "running"
    started_at: datetime
    heartbeat_at: datetime
    dismissed: bool = False
    phase_records: dict[PhaseId, PhaseRecord] = Field(default_factory=dict)

    @field_validator("started_at", "heartbeat_at")
    @classmethod
    def _normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class LaunchRecord(BaseModel):
    """Recorded `/e2e-sdlc` command launch or copy event."""

    model_config = ConfigDict(extra="ignore")

    id: str
    repo_path: str
    command: str
    target: LaunchTarget
    launched_at: datetime

    @field_validator("launched_at")
    @classmethod
    def _normalize_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class StoreState(BaseModel):
    """Root persisted JSON state schema (`state.json`)."""

    model_config = ConfigDict(extra="ignore")

    version: int = 1
    active_repo: str | None = None
    recent_repos: list[RepoEntry] = Field(default_factory=list)
    presets: list[LauncherPreset] = Field(default_factory=list)
    runs: list[TelemetryRun] = Field(default_factory=list)
    recent_launches: list[LaunchRecord] = Field(default_factory=list)


class SpecKitStatus(BaseModel):
    """Spec-Kit initialization and feature discovery state."""

    model_config = ConfigDict(extra="ignore")

    initialized: bool = False
    init_command: str = DEFAULT_INIT_COMMAND
    active_feature_dir: str | None = None
    feature_source: FeatureSource = "none"
    available_features: list[str] = Field(default_factory=list)


class PhaseSnapshot(BaseModel):
    """Resolved status of one pipeline milestone in `CockpitSnapshot`."""

    model_config = ConfigDict(extra="ignore")

    id: PhaseId
    label: str
    optional_gate: bool
    status: PhaseDisplayStatus
    source: PhaseSource
    detail: str = ""
    updated_at: datetime | None = None


class TasksProgress(BaseModel):
    """Parsed `tasks.md` checkbox progress summary."""

    model_config = ConfigDict(extra="ignore")

    total: int = 0
    completed: int = 0
    percent: int = 0


class ArtifactRef(BaseModel):
    """Lightweight Spec-Kit artifact descriptor (never embeds raw file content)."""

    model_config = ConfigDict(extra="ignore")

    key: str
    label: str
    relative_path: str
    exists: bool
    file_uri: str | None = None
    size_bytes: int | None = None
    modified_at: datetime | None = None


class GitSummary(BaseModel):
    """Local git working tree summary."""

    model_config = ConfigDict(extra="ignore")

    is_git_repo: bool = False
    branch: str | None = None
    dirty: bool = False
    changed_files: int = 0
    ahead: int = 0
    behind: int = 0
    error: str | None = None


class PrSummary(BaseModel):
    """GitHub Pull Request and CI rollup summary."""

    model_config = ConfigDict(extra="ignore")

    state: PrState = "none"
    number: int | None = None
    title: str | None = None
    url: str | None = None
    ci_rollup: CiRollup = "none"
    checks_total: int = 0
    checks_passed: int = 0
    checks_failed: int = 0
    checks_pending: int = 0
    cached_at: datetime | None = None
    status_reason: str | None = None


class TelemetrySummary(BaseModel):
    """Summary of the active/matched telemetry run attached to a snapshot."""

    model_config = ConfigDict(extra="ignore")

    run_id: str
    status: RunStatus
    stale: bool = False
    heartbeat_age_minutes: int = 0
    flags: list[str] = Field(default_factory=list)
    current_phase: PhaseId
    heartbeat_at: datetime


class CockpitSnapshot(BaseModel):
    """Complete read-only UI snapshot returned in tool `structured_content`."""

    model_config = ConfigDict(extra="ignore")

    generated_at: datetime
    view_hint: ViewHint = "cockpit"
    initial_preset_id: str | None = None
    active_repo: str | None = None
    repo_valid: bool = False
    repo_error: str | None = None
    spec_kit: SpecKitStatus = Field(default_factory=SpecKitStatus)
    phases: list[PhaseSnapshot] = Field(default_factory=list)
    tasks_progress: TasksProgress = Field(default_factory=TasksProgress)
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    git: GitSummary = Field(default_factory=GitSummary)
    pr: PrSummary = Field(default_factory=PrSummary)
    telemetry: TelemetrySummary | None = None
    recent_repos: list[RepoEntry] = Field(default_factory=list)
    presets: list[LauncherPreset] = Field(default_factory=list)
    recent_launches: list[LaunchRecord] = Field(default_factory=list)


class RpcEnvelope(BaseModel):
    """Uniform domain response envelope; domain errors use ``ok=False`` + ``error_code``."""

    model_config = ConfigDict(extra="ignore")

    ok: bool = True
    error_code: ErrorCode | None = None
    error_message: str | None = None


class SelectRepoResult(RpcEnvelope):
    """Response model for ``app_select_repo``."""

    snapshot: CockpitSnapshot


class SavePresetResult(RpcEnvelope):
    """Response model for ``app_save_preset``."""

    preset: LauncherPreset | None = None
    presets: list[LauncherPreset] = Field(default_factory=list)


class DeletePresetResult(RpcEnvelope):
    """Response model for ``app_delete_preset``."""

    deleted: bool = False
    deleted_id: str = ""
    presets: list[LauncherPreset] = Field(default_factory=list)


class CommandBuildResult(RpcEnvelope):
    """Response model for ``app_build_command``."""

    command: str = ""
    normalized_config: LauncherConfig
    warnings: list[str] = Field(default_factory=list)
    prompt_file_exists: bool | None = None
    spec_kit_initialized: bool = False


class RecordLaunchResult(RpcEnvelope):
    """Response model for ``app_record_launch``."""

    launch: LaunchRecord | None = None
    recent_launches: list[LaunchRecord] = Field(default_factory=list)


class ClearTelemetryResult(RpcEnvelope):
    """Response model for ``app_clear_stale_telemetry``."""

    cleared_count: int = 0
    snapshot: CockpitSnapshot


class ReportPhaseResult(RpcEnvelope):
    """Response model for ``report_sdlc_phase``."""

    run_id: str = ""
    run_status: RunStatus = "running"
    repo_path: str = ""
    feature_dir: str = ""
    phase: PhaseId = "0"
    status: PhaseStatus = "idle"
    heartbeat_at: datetime


def truncate_launch_preview(record: LaunchRecord) -> LaunchRecord:
    """Return a copy of ``record`` with ``command`` capped for snapshot payloads."""
    if len(record.command) <= MAX_LAUNCH_PREVIEW_CHARS:
        return record
    return record.model_copy(update={"command": truncate_text(record.command, MAX_LAUNCH_PREVIEW_CHARS)})


def enforce_snapshot_budget(snapshot: CockpitSnapshot, max_bytes: int = MAX_SNAPSHOT_BYTES) -> CockpitSnapshot:
    """Ensure ``snapshot`` serializes strictly below ``max_bytes`` (UTF-8 JSON)."""
    capped_launches = [truncate_launch_preview(item) for item in snapshot.recent_launches[:SNAPSHOT_RECENT_LAUNCHES]]
    capped_presets = [
        preset.model_copy(
            update={
                "config": preset.config.model_copy(
                    update={
                        "prompt_text": truncate_text(preset.config.prompt_text, MAX_PROMPT_TEXT_CHARS),
                        "prompt_file": truncate_text(preset.config.prompt_file, MAX_PROMPT_FILE_CHARS),
                    }
                )
            }
        )
        for preset in snapshot.presets[:MAX_PRESETS]
    ]
    bounded = snapshot.model_copy(
        update={
            "recent_repos": snapshot.recent_repos[:MAX_RECENT_REPOS],
            "presets": capped_presets,
            "recent_launches": capped_launches,
            "artifacts": snapshot.artifacts[:MAX_ARTIFACTS],
            "spec_kit": snapshot.spec_kit.model_copy(
                update={"available_features": snapshot.spec_kit.available_features[:MAX_AVAILABLE_FEATURES]}
            ),
        }
    )

    def _size(obj: CockpitSnapshot) -> int:
        return len(obj.model_dump_json().encode("utf-8"))

    if _size(bounded) < max_bytes:
        return bounded

    # Progressive tightening when multi-byte UTF-8 characters inflate encoded byte length.
    for prompt_limit in (800, 400, 160, 60):
        shrunk_presets = [
            preset.model_copy(
                update={
                    "config": preset.config.model_copy(
                        update={"prompt_text": truncate_text(preset.config.prompt_text, prompt_limit)}
                    )
                }
            )
            for preset in bounded.presets
        ]
        bounded = bounded.model_copy(update={"presets": shrunk_presets})
        if _size(bounded) < max_bytes:
            return bounded

    # Last-resort guard: trim launch history previews if still above budget.
    while bounded.recent_launches and _size(bounded) >= max_bytes:
        bounded = bounded.model_copy(update={"recent_launches": bounded.recent_launches[:-1]})

    return bounded
