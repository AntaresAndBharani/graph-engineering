# Phase 1 Data Model: Interactive e2e-sdlc Process Manager MCP App

**Feature**: `001-e2e-sdlc-mcp-app` | **Date**: 2026-12-05 | **Spec**: [spec.md](spec.md)

---

## 1. Persistent Store Schema (`${PLUGIN_DATA}/state.json`)

All durable state is stored as a single schema-versioned JSON file validated by Pydantic v2 (`StoreState`). Every mutation acquires both an intra-process `threading.RLock` **and** a cross-process sidecar lock (`state.json.lock` using `msvcrt.locking` on Windows and `fcntl.flock` on POSIX with bounded timeout), **re-reads `state.json` from disk inside the lock before mutating** (preventing lost updates across concurrent stdio server processes), writes backup `state.json.bak`, and persists via temp-file + `fsync` + retry-backed `os.replace` (up to 5 quick backoffs for transient Windows `PermissionError` WinError 5/32). If `--data-dir` contains an unsubstituted literal `${` (such as `${PLUGIN_DATA}`), `store.py` falls back cleanly to `~/.config/swarm-dev-core/e2e-sdlc`. On startup corruption of `state.json`, the store recovers automatically from `state.json.bak` (or initializes an empty `StoreState` if absent) without crashing the server.

```text
StoreState
 ├── version: int = 1
 ├── active_repo: str | None                # Canonical resolved filesystem path (auto-detect excludes .gemini/config/plugins/)
 ├── recent_repos: list[RepoEntry]          # Max 10, MRU ordered by last_opened_at
 ├── presets: list[LauncherPreset]          # Max 25, keyed by unique id and case-insensitive name
 ├── runs: list[TelemetryRun]               # Max 20 recent runs across repos
 └── recent_launches: list[LaunchRecord]    # Max 25 recent dispatched commands
```

### Entity Specifications

#### `RepoEntry`
| Field | Type | Constraints | Description |
|---|---|---|---|
| `path` | `str` | Canonical absolute path (`Path.resolve()`), non-empty | Local git/Spec-Kit repository root |
| `name` | `str` | Derived from `Path(path).name` | Display label in repo switcher |
| `last_opened_at` | `datetime` | UTC ISO-8601 | Used for MRU ordering (cap 10) |

#### `LauncherConfig`
| Field | Type | Default | Validation / Invariants |
|---|---|---|---|
| `mode` | `Literal["full", "no_optionals"]` | `"full"` | Pipeline execution mode |
| `swarm` | `bool` | `false` | Enables `--swarm` |
| `council` | `bool` | `false` | Forced `false` when `mode == "no_optionals"` |
| `boost` | `bool` | `false` | Forced `false` when `mode == "no_optionals"` |
| `auto_approve` | `bool` | `false` | Enables `--auto-approve` |
| `no_visuals` | `bool` | `false` | Enables `--no-visuals` (triggers UI redundancy warning if `auto_approve=true`) |
| `watch_ci` | `bool` | `false` | Enables `--watch-ci` |
| `prompt_mode` | `Literal["inline", "file"]` | `"inline"` | Mutually exclusive prompt mode |
| `prompt_text` | `str` | `""` | Max 1,500 chars; sanitized against control chars (`\x00`) so 25 presets stay well within the `< 64 KiB` snapshot budget |
| `prompt_file` | `str` | `""` | Max 512 chars; workspace-relative or absolute path when `prompt_mode == "file"` |

#### `LauncherPreset`
| Field | Type | Constraints | Description |
|---|---|---|---|
| `id` | `str` | Slugified unique ID (`^[a-z0-9-]{1,64}$`) | Stable identifier |
| `name` | `str` | `1..60` chars, trimmed, unique case-insensitively | Human preset label |
| `config` | `LauncherConfig` | Validated & normalized (conflict rules applied) | Saved flags + optional prompt |
| `created_at` | `datetime` | UTC ISO-8601 | Creation timestamp |
| `updated_at` | `datetime` | UTC ISO-8601 | Last modification timestamp |

*Cap & Collision Rules*:
- Saving with empty/whitespace-only `name` returns `error_code = "preset_name_empty"`.
- Saving with a `preset_id` matching an existing preset updates that preset in place **unless** the new `name` case-insensitively matches a *different* existing preset ID, in which case the mutation fails with `error_code = "preset_name_conflict"`.
- Saving without `preset_id` when `name` matches an existing preset case-insensitively updates that existing preset in place.
- Creating a 26th distinct preset returns `error_code = "max_presets_reached"`.

#### `TelemetryRun` & `PhaseRecord`
| Field | Type | Constraints | Description |
|---|---|---|---|
| `run_id` | `str` | `1..80` chars (`[A-Za-z0-9._:-]+`) | Caller-supplied or generated ID (`run-<utc>-<short>`) |
| `repo_path` | `str` | Canonical directory path | Repository owning the run |
| `feature_dir` | `str` | Relative path like `specs/001-demo` or `""` before Phase 3 | Active feature directory |
| `flags` | `list[str]` | Known `/e2e-sdlc` flags | Active flags reported by executing agent |
| `current_phase` | `PhaseId` | `"0"\|"1"\|"2"\|"3"\|"4"\|"5"\|"5.5"\|"6"\|"7"\|"8"\|"9"\|"10"\|"11"` | Current active milestone |
| `status` | `RunStatus` | `"running"\|"waiting_approval"\|"completed"\|"failed"` | Overall run state |
| `started_at` | `datetime` | UTC ISO-8601 | Initial registration timestamp |
| `heartbeat_at` | `datetime` | UTC ISO-8601 | Updated on every `report_sdlc_phase` call |
| `dismissed` | `bool` | `false` | User-dismissed stale/old telemetry banner |
| `phase_records` | `dict[PhaseId, PhaseRecord]` | Keyed by canonical phase ID | Per-phase telemetry map |

`PhaseRecord`:
- `status`: `"idle" | "in_progress" | "waiting_approval" | "completed" | "failed" | "skipped"`
- `note`: `str` (max 500 chars)
- `updated_at`: `datetime` (UTC ISO-8601)

*`RunStatus` Derivation Rule* (on `report_sdlc_phase`):
- `phase_status == "failed"` -> `run.status = "failed"`
- `phase_status == "waiting_approval"` -> `run.status = "waiting_approval"`
- `phase == "11" and phase_status == "completed"` -> `run.status = "completed"`
- Otherwise -> `run.status = "running"`

*Staleness Rule*: Computed at read time strictly for active running executions: `stale = (run.status == "running") and ((now_utc - run.heartbeat_at).total_seconds() > 1800)`. Legitimate human pauses (`run.status == "waiting_approval"`, such as Phase 5.5) are **never** marked `stale` (they report `heartbeat_age_minutes`, remain dismissible via `app_clear_stale_telemetry`, and are superseded once downstream Phase 6/7 artifacts exist on disk).

#### `LaunchRecord`
| Field | Type | Constraints | Description |
|---|---|---|---|
| `id` | `str` | UUID/timestamp ID | Launch identifier |
| `repo_path` | `str` | Canonical path | Repository targeted |
| `command` | `str` | Exact rendered `/e2e-sdlc ...` command (snapshot preview truncated to 400 chars with ellipsis) | Dispatched string |
| `target` | `Literal["current", "new_background", "copied"]` | Dispatch mode | How the command was launched |
| `launched_at` | `datetime` | UTC ISO-8601 | Timestamp |

---

## 2. Read Snapshot & Tool Response Schemas

`CockpitSnapshot` is returned in `structured_content` by `open_sdlc_cockpit`, `show_sdlc_launcher`, `show_sdlc_status`, and `app_get_snapshot` and strictly stays `< 64 KiB` (typically 4–14 KiB):

```text
CockpitSnapshot
 ├── generated_at: datetime
 ├── view_hint: Literal["cockpit", "launcher", "inline-launcher", "inline-status"]
 ├── initial_preset_id: str | None          # Resolved preset ID when show_sdlc_launcher(preset_name=...) matches
 ├── active_repo: str | None
 ├── repo_valid: bool
 ├── repo_error: str | None
 ├── spec_kit: SpecKitStatus
 │    ├── initialized: bool                 # .specify/ directory present
 │    ├── init_command: str                 # "specify init --here --integration agy --script py"
 │    ├── active_feature_dir: str | None    # e.g. "specs/001-e2e-sdlc-mcp-app"
 │    ├── feature_source: Literal["feature_json", "branch", "latest_dir", "none"]
 │    └── available_features: list[str]     # Up to 30 sorted specs/* directories
 ├── phases: list[PhaseSnapshot]            # Ordered 13 milestones: 0,1,2,3,4,5,5.5,6,7,8,9,10,11
 │    ├── id: PhaseId
 │    ├── label: str
 │    ├── optional_gate: bool               # True for 4, 6, 8, 10 (skipped under --no-optionals)
 │    ├── status: PhaseDisplayStatus        # idle|in_progress|waiting_approval|completed|failed|skipped|stale
 │    ├── source: Literal["telemetry", "inferred", "idle"]
 │    ├── detail: str                       # Short note or filesystem summary (e.g. "12/18 tasks done")
 │    └── updated_at: datetime | None
 ├── tasks_progress: TasksProgress
 │    ├── total: int
 │    ├── completed: int
 │    └── percent: int                      # 0 when total == 0 (zero-division guard)
 ├── artifacts: list[ArtifactRef]           # Capped metadata list (no raw file content)
 │    ├── key: str                          # constitution|spec|checklists|research|data_model|plan|architecture_html|mockups_html|tasks|quickstart
 │    ├── label: str
 │    ├── relative_path: str
 │    ├── exists: bool
 │    ├── file_uri: str | None              # file:///... URI when exists == true
 │    ├── size_bytes: int | None
 │    └── modified_at: datetime | None
 ├── git: GitSummary
 │    ├── is_git_repo: bool
 │    ├── branch: str | None
 │    ├── dirty: bool
 │    ├── changed_files: int
 │    ├── ahead: int
 │    ├── behind: int
 │    └── error: str | None
 ├── pr: PrSummary
 │    ├── state: Literal["open", "merged", "closed", "pending", "none", "unavailable"]
 │    ├── number: int | None
 │    ├── title: str | None
 │    ├── url: str | None
 │    ├── ci_rollup: Literal["passing", "pending", "failing", "none", "unavailable"]
 │    ├── checks_total: int
 │    ├── checks_passed: int
 │    ├── checks_failed: int
 │    ├── checks_pending: int
 │    ├── cached_at: datetime | None
 │    └── status_reason: str | None         # e.g. "Refreshing...", "gh CLI not authenticated", "Offline"
 ├── telemetry: TelemetrySummary | None
 │    ├── run_id: str
 │    ├── status: RunStatus
 │    ├── stale: bool
 │    ├── heartbeat_age_minutes: int
 │    ├── flags: list[str]
 │    ├── current_phase: PhaseId
 │    └── heartbeat_at: datetime
 ├── recent_repos: list[RepoEntry]
 ├── presets: list[LauncherPreset]
 └── recent_launches: list[LaunchRecord]    # Last 5 for quick display (command capped <= 400 chars)
```

### Uniform Error Envelope & App Tool Response Models

All `app_*` mutation/action tools return structured Pydantic models embedding a uniform envelope (`ok: bool`, `error_code: ErrorCode | None = None`, `error_message: str | None = None`) and **never** raise MCP `isError=True` for domain validation errors:

- `ErrorCode = Literal["invalid_repo_path", "preset_name_empty", "preset_name_conflict", "max_presets_reached", "preset_not_found", "invalid_config"]`
- `SelectRepoResult`: `{ok, error_code, error_message, snapshot: CockpitSnapshot}`
- `SavePresetResult`: `{ok, error_code, error_message, preset: LauncherPreset | None, presets: list[LauncherPreset]}`
- `DeletePresetResult`: `{ok, error_code, error_message, deleted: bool, deleted_id: str, presets: list[LauncherPreset]}`
- `CommandBuildResult`: `{ok, error_code, error_message, command: str, normalized_config: LauncherConfig, warnings: list[str], prompt_file_exists: bool | None, spec_kit_initialized: bool}`
- `RecordLaunchResult`: `{ok, error_code, error_message, launch: LaunchRecord | None, recent_launches: list[LaunchRecord]}`
- `ClearTelemetryResult`: `{ok, error_code, error_message, cleared_count: int, snapshot: CockpitSnapshot}`
- `ReportPhaseResult`: `{ok, error_code, error_message, run_id: str, run_status: RunStatus, repo_path: str, feature_dir: str, phase: PhaseId, status: PhaseStatus, heartbeat_at: datetime}`

---

## 3. Phase Inference State Machine (`Phase 0..11 + 5.5`)

When no active non-dismissed telemetry overrides a phase (or for phases not yet reported in `phase_records`), `infer_phases()` derives deterministic baseline status:

| Phase ID | Label | Optional? | Deterministic Inferred Completion Rule |
|---|---|---|---|
| `0` | Pre-Flight & Discovery | No | `completed` iff `.specify/` directory exists |
| `1` | Requirement Discovery (`/grill-me`) | No | `completed` when Phase `3` (`spec.md`) exists (implied finished before specify) |
| `2` | Governance (`constitution`) | No | `completed` iff `.specify/memory/constitution.md` exists and contains zero `[ALL_CAPS]` unfilled template markers |
| `3` | Feature Spec (`specify`) | No | `completed` iff `<feature_dir>/spec.md` exists and is non-empty |
| `4` | Spec Clarification (`clarify`) | Yes | `skipped` if active flags include `--no-optionals`; `completed` if `spec.md` contains `## Clarifications` or `plan.md` exists |
| `5` | Technical Plan (`plan`) | No | `completed` iff `<feature_dir>/plan.md` exists and is non-empty |
| `5.5` | Visual Gate (`architecture` & `mockups`) | Yes* | `skipped` if `--no-visuals` in active flags; `completed` if `visuals/architecture.html` exists and Phase `6` or `7` artifacts exist; `waiting_approval` if `visuals/architecture.html` exists and neither `checklists/` (beyond `requirements.md`) nor `tasks.md` exists |
| `6` | Quality Checklist (`checklist`) | Yes | `skipped` if `--no-optionals`; `completed` iff `<feature_dir>/checklists/` contains a non-`requirements.md` checklist (or `tasks.md` exists alongside `requirements.md`) |
| `7` | Task Breakdown (`tasks`) | No | `completed` iff `<feature_dir>/tasks.md` exists and parses `>= 1` task checkboxes |
| `8` | Cross-Artifact Analysis (`analyze`) | Yes | `skipped` if `--no-optionals`; `completed` when `tasks.md` has `>= 1` completed task `[x]`/`[X]` |
| `9` | Implementation (`implement`) | No | `completed` if `tasks_progress.total > 0` and `completed == total`; `in_progress` if `completed > 0`; `idle` otherwise |
| `10` | Convergence (`converge`) | Yes | `skipped` if `--no-optionals`; `completed` if PR exists/merged or telemetry reports converged while Phase `9` is `completed` |
| `11` | PR & CI Verification | No | `completed` if `pr.state in {"open", "merged"}` (and CI passing if `--watch-ci`); `in_progress` if `pr.state == "open"` and CI pending/failing under `--watch-ci`; `idle` otherwise |

### Telemetry Merge Precedence
1. Find the latest non-dismissed `TelemetryRun` where `run.repo_path == canonical_repo_path`:
   - If `run.feature_dir != ""`: matches ONLY when `run.feature_dir == active_feature_dir`.
   - If `run.feature_dir == ""` (early Phase 0–2 run before `spec.md` exists): matches ONLY while **not stale** (`not stale`) AND overlays ONLY Phases `0..2` (`{"0", "1", "2"}`), preventing abandoned pre-spec telemetry from bleeding into Phases `3..11` of another feature.
2. Compute `stale = (run.status == "running") and ((now_utc - run.heartbeat_at).total_seconds() > 1800)`. (`waiting_approval` is never `stale`.)
3. Supersession check for `waiting_approval`: if `run.status == "waiting_approval"` at `Phase 5.5`, once deterministic inference shows Phase `6` (extra checklist) or Phase `7` (`tasks.md`) is `completed`, telemetry no longer holds `Phase 5.5` in `waiting_approval` and falls back to filesystem inference.
4. For each phase `p` within scope:
   - If `stale` is `True`: **only** `run.current_phase` displays `"stale"` (unless deterministic filesystem inference already marks that phase `"completed"`, in which case fresher filesystem state wins); every other phase falls back purely to deterministic filesystem inference so stale runs never mask completed local artifacts.
   - If `stale` is `False` and `p` is in `run.phase_records`: overlay `status`, `note` (`detail`), and `updated_at` with `source="telemetry"` (unless deterministic inference already shows `completed` for downstream Phase `5.5` after Phase 6/7).
   - Structural artifact list, `tasks_progress`, `git`, and `pr` ALWAYS come from live inspection (never stale telemetry).
