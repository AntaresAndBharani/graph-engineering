# Feature Specification: Interactive e2e-sdlc Process Manager App

**Feature Branch**: `feat/001-e2e-sdlc-mcp-app`

**Created**: 2026-12-05

**Status**: Draft

**Input**: User description: "Create an MCP app to manage the e2e-sdlc process itself — supporting Side Pane, Full-Page Sidebar, and Inline Chat Cards with Visual Launcher & Flag Builder, Live Pipeline Cockpit (Phases 0–11 including 5.5), Hybrid Auto-Inference + Live Skill Telemetry, and global plugin packaging."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Visual Pipeline Launcher & Flag Builder (Priority: P1)

A developer wants to configure and launch `/e2e-sdlc` runs through a visual builder instead of memorizing CLI flags, manually resolving mutually exclusive options, or retyping repeated prompt templates. From the launcher, the developer picks the target repository, switches between `--full` and `--no-optionals`, toggles optional gates (`--swarm`, `--council`, `--boost`, `--auto-approve`, `--no-visuals`, `--watch-ci`), enters either inline prompt text or a relative/absolute prompt file path, inspects the live generated `/e2e-sdlc ...` command string, saves/reuses named flag presets, and dispatches the command either into the active chat or into a new background conversation.

**Why this priority**: Constructing valid `/e2e-sdlc` invocations and dispatching runs is the primary entry point for managing the workflow and eliminates flag syntax errors before an expensive multi-agent run begins.

**Independent Test**: Can be fully tested by opening the launcher on a repository with `.specify/` and on a repository without `.specify/`, toggling `--no-optionals` while optional flags are checked, saving/reloading a named preset, copying the generated command, and triggering a launch action when chat messaging is available.

**Acceptance Scenarios**:

1. **Given** a target repository has `.specify/` initialized, **When** the user selects `--full`, enables `--swarm`, `--council`, `--boost`, and `--watch-ci`, and enters a feature description, **Then** the command preview displays a properly formatted `/e2e-sdlc` invocation with those exact flags and enables launch actions.
2. **Given** the user has enabled `--boost`, `--council`, or `--swarm`, **When** the user switches mode from `--full` to `--no-optionals`, **Then** `--boost` and `--council` are automatically cleared and disabled with an explicit explanation that `--no-optionals` skips those phases, while orthogonal flags (`--swarm`, `--auto-approve`, `--no-visuals`, `--watch-ci`) remain toggleable.
3. **Given** the user toggles `--auto-approve` and `--no-visuals`, **When** the command preview updates, **Then** the UI surfaces a clear indicator noting that `--no-visuals` skips Phase 5.5 altogether (making `--auto-approve` redundant unless visuals are enabled).
4. **Given** the selected repository is missing `.specify/`, **When** the launcher inspects the repository, **Then** it displays an explicit pre-flight warning badge, disables direct chat dispatch buttons (`Run in This Chat` and `Run in Background`), and keeps **Copy Command** plus a one-click copyable initialization command (`specify init --here --integration agy --script py`) enabled.
5. **Given** the user saves the current flag configuration as a named preset (e.g., `"Full Quality Gate"`), **When** the user closes and reopens the view, **Then** the saved preset persists, appears in the preset selector, can be applied in one click, and can be deleted cleanly.
6. **Given** the user clicks **Run in This Chat** or **Run in Background**, **When** chat dispatch is supported on the current surface, **Then** the launcher dispatches the composed `/e2e-sdlc` command to the intended conversation target and records the launch in recent run metadata.

---

### User Story 2 - Live 13-Milestone Pipeline Cockpit (Phases 0–11 including 5.5) (Priority: P1)

While an `/e2e-sdlc` run executes (or when resuming work on an existing feature), a developer wants a live cockpit that visualizes progress across every milestone (`Phase 0: Pre-Flight` through `Phase 11: PR & CI`, including `Phase 5.5: Visual Approval Gate`), shows current git branch and working-tree status, displays linked GitHub PR and CI check status, lists generated Spec-Kit artifacts (`constitution.md`, `spec.md`, `research.md`, `plan.md`, `visuals/architecture.html`, `visuals/mockups.html`, `checklists/`, `tasks.md`), lets the user click any artifact to open it in a side-pane viewer tab, switch between recent repositories, and dismiss stale telemetry runs.

**Why this priority**: Without a real-time cockpit, developers have to manually inspect `.specify/feature.json`, `specs/`, `git`, and `gh pr checks` across multiple files and terminals to see where an autonomous pipeline stands or where it paused.

**Independent Test**: Can be tested independently against a repository containing `.specify/feature.json` and partial/complete `specs/<NNN>/` artifacts, verifying accurate phase status inference, task completion counts, clickable file-open requests, recent repository switching, and graceful PR degradation when offline.

**Acceptance Scenarios**:

1. **Given** a repository has `.specify/memory/constitution.md` (filled with project principles, zero `[ALL_CAPS]` markers), `.specify/feature.json` pointing to `specs/001-demo`, and `specs/001-demo` containing `spec.md`, `checklists/requirements.md`, `plan.md`, `visuals/architecture.html`, and `tasks.md` with 3 of 5 completed tasks (and no open PR), **When** the cockpit loads, **Then** it reports all 13 milestones deterministically: Phases `0` through `8` (including `5.5`) as `completed`, Phase `9` as `in_progress` with `3/5` (`60%`) tasks complete, Phases `10` and `11` as `idle`, and renders clickable entries for every existing artifact.
2. **Given** the active repository is on branch `feat/001-demo` with an open GitHub PR whose checks are passing, pending, or failing, **When** the cockpit refreshes, **Then** it displays the branch name, dirty file count, PR number/title, external PR link, and aggregated CI check status (`passing`, `pending`, `failing`, or `none`) without blocking the UI.
3. **Given** GitHub CLI is offline, unauthenticated, or no remote PR exists, **When** the cockpit refreshes, **Then** PR/CI indicators degrade gracefully to an informative non-blocking status badge while all local filesystem and git phase indicators continue working normally.
4. **Given** the user clicks an existing artifact (such as `spec.md` or `visuals/mockups.html`), **When** the surface supports opening workspace files in a side-pane tab, **Then** the file opens directly in its own tab; when the surface cannot open side-pane tabs, the UI displays a clear non-crashing fallback notice or copyable path.
5. **Given** a prior live `running` telemetry run was interrupted (`heartbeat > 30 minutes`), **When** the user views the cockpit, **Then** the stalled active phase is clearly labeled `stale` (while never converting `waiting_approval` pauses at Phase 5.5 into `stale`) and the run can be dismissed without deleting any repository files.
6. **Given** the user switches to a different local repository path, **When** the switch succeeds, **Then** the cockpit validates the path, persists it in the durable recent repositories list (capped at the 10 most recent), and reloads the pipeline state for that repository.

---

### User Story 3 - Bidirectional Agent Live Telemetry & Skill Integration (Priority: P1)

When an agent executes `/e2e-sdlc`, it should optionally notify the process manager as it enters or finishes each phase (especially in-memory or iterative steps like `Phase 1: Grill-Me`, `Phase 4: Clarify`, `--boost`, `--council`, `Phase 8: Analyze`, `Phase 10: Converge`, and `Phase 5.5` pauses) and refresh the open side pane automatically so the cockpit mirrors live execution with fine-grained phase notes rather than only coarse file existence.

**Why this priority**: In-memory phases (`Grill-Me`, `Clarify`, `Analyze`, `Converge`, `--council`, `--boost`) do not always emit distinct files while running; hybrid telemetry turns the cockpit from a passive file viewer into a live execution monitor.

**Independent Test**: Can be tested by submitting phase transitions for a `(repo_path, feature_dir)` pair and verifying that the snapshot merges live telemetry status, active flags, phase notes, and timestamps over filesystem inference, while confirming `/e2e-sdlc` documentation marks telemetry calls as strictly optional with silent degradation.

**Acceptance Scenarios**:

1. **Given** an active `/e2e-sdlc` run reports `phase: "5"`, `status: "in_progress"`, flags `["--full", "--boost", "--council"]`, and note `"Running Architect Council review"`, **When** the cockpit refreshes or polls, **Then** Phase `5` displays `in_progress` with that live note, active flags badge strip, and `Live` telemetry badge.
2. **Given** a run reports `phase: "5.5"` with `status: "waiting_approval"`, **When** the cockpit renders, **Then** Phase `5.5` is highlighted as `Waiting for Approval` so the user immediately sees why the pipeline paused.
3. **Given** the MCP server is disabled, uninstalled, or unreachable while an agent executes `/e2e-sdlc`, **When** the workflow runs, **Then** `/e2e-sdlc` proceeds normally from Phase 0 to Phase 11 without errors or delays.

---

### User Story 4 - Multi-Surface Adaptive Experience (Priority: P2)

A user opens the e2e-sdlc process manager in whichever surface fits their workflow: the **Side Pane** alongside an active conversation, the **Full-Page Sidebar** for wide multi-preset/cockpit visibility across repos, or **Compact Inline Chat Cards** (`Launcher` card and `Status` card) emitted directly inside chat messages. Each surface adapts cleanly to available host capabilities and light/dark themes.

**Why this priority**: Different stages of work call for different ergonomics—a compact card for quick chat sign-off/launching, a live side pane while monitoring an active run, and a full-page sidebar for setup and inspection.

**Independent Test**: Can be tested by rendering the app in simulated `aux_pane`, `global`, and `inline` surface contexts (with and without `message` / `openLinks` / side-pane capabilities, and in both light and dark host themes) and verifying height discipline, capability gating, and zero uncaught errors.

**Acceptance Scenarios**:

1. **Given** the app opens in a **Global Full-Page Sidebar** where conversation messaging is unavailable, **When** the user builds a `/e2e-sdlc` command, **Then** chat-dispatch buttons (`Run in This Chat`, `Run in Background`) are hidden/replaced with a clear **Copy Command** workflow and capability note rather than failing silently.
2. **Given** an agent triggers the **Inline Launcher** or **Inline Status** card inside a conversation, **When** the card renders inline, **Then** it presents a focused, compact view (`<= 450px` target height, never exceeding `800px`) with only essential controls and a clear button/cue to open the full Side Pane cockpit when deeper inspection is needed.
3. **Given** the user switches the IDE theme between light and dark modes, **When** host context updates arrive, **Then** surfaces, text contrast, borders, and status badges update immediately without losing unsaved launcher inputs or active repository selection.

---

### User Story 5 - Global Plugin Distribution & Safe Iteration (Priority: P2)

A maintainer updates or syncs `graph-engineering` skills and tools using the global sync script so the e2e-sdlc process manager automatically becomes available inside the `swarm-dev-core` global plugin across all repositories, without leaking personal directory paths or breaking existing tests and builds.

**Why this priority**: The app manages `/e2e-sdlc` across any repository on the workstation, so it must ship cleanly as part of the single-source-of-truth global plugin sync workflow.

**Independent Test**: Can be tested by running the sync workflow against a temporary/isolated plugin directory and verifying portable configuration output, preserved existing operator config files, and passing test/package build checks.

**Acceptance Scenarios**:

1. **Given** a maintainer runs the global sync script in `graph-engineering`, **When** synchronization completes, **Then** the `swarm-dev-core` plugin directory contains portable server launch configuration using relative plugin root/data tokens while preserving existing operator configuration files (`architect-council-review.json`, `developer.json`).
2. **Given** a developer sets a local UI override environment variable during UI iteration, **When** the server serves the app resource, **Then** reopening the view reflects updated UI markup without requiring a full plugin reinstall, while falling back to the packaged self-contained bundle when the override is unset.

---

### Edge Cases

- **Missing or empty initialization**: Opening any entrypoint surface (`aux_pane`, `global`, or inline) with zero arguments (`{}`) must select the active/last-used repository (or show an empty onboarding prompt to pick a repository path if none exists) without throwing errors.
- **Invalid or non-existent repository path**: Selecting a nonexistent path, a file instead of a directory, or a path containing unresolved traversal segments must return a clear inline validation error and preserve the previously valid selected repository.
- **Conflicting flag combinations**:
  - Enabling `--no-optionals` MUST disable `--boost` and `--council` and clear their active selection.
  - Entering `--prompt` text with quotes, backticks, newlines, or file paths containing spaces must serialize safely for preview/copy and validate file readability indicator cleanly (distinguishing inline prompt vs existing file path).
- **Empty or multi-feature repositories**: A repository with `.specify/` initialized but zero features under `specs/` must report Phase `0` complete, Phase `2` reflecting `.specify/memory/constitution.md` state, and Phases `1` and `3..11` idle; a repository with multiple features (`001-*`, `002-*`) must default to `.specify/feature.json` when valid and allow viewing/identifying the selected feature cleanly.
- **Interrupted runs & stale telemetry**: If a `running` run writes telemetry for `Phase 5` and crashes before completion, telemetry older than the staleness threshold (30 minutes without heartbeat) must render a `Stale` warning badge on that stalled active phase with a **Dismiss** control rather than staying stuck as `Live` forever. Legitimate human approval pauses (`waiting_approval`, such as Phase 5.5) are NEVER converted to `stale` (they may display an age hint and remain dismissible or superseded once downstream Phase 6/7 artifacts exist on disk).
- **Concurrent updates & sudden view teardown**: Because embedded views can reload or close without a teardown signal, saved presets, recent repositories, and live telemetry updates must persist eagerly and atomically on the server on every change, safe against concurrent reads/writes.
- **Large specification repositories & payload size**: Snapshot payloads must summarize artifact metadata (existence, relative path, size/modified time, task counts) rather than embedding full markdown/HTML file bodies, keeping every tool result well within payload limits.
- **Offline, missing `gh`, or non-GitHub remotes**: When `git` or `gh` is missing, unauthenticated, or times out, local phase inference and launcher features must stay responsive with cached or degraded status indicators.

### Explicit Non-Goals (Out of Scope for v1)

- Interactive in-app markdown editing of `spec.md`, `plan.md`, `tasks.md`, or `constitution.md`.
- Multi-repository portfolio dashboard matrix aggregating dozens of repositories simultaneously in one grid.
- In-app buttons that directly mutate or finalize the Phase 5.5 Visual Approval Gate or resolve `--council` deadlocks outside the chat workflow.
- Executing mutating repository initialization (`specify init`) automatically from the UI without explicit user action in terminal/chat.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST expose unified UI entrypoints supporting Side Pane (`aux_pane`), Full-Page Sidebar (`global`), and compact Inline Chat Cards (`inline-launcher` and `inline-status`).
- **FR-002**: Entrypoint operations MUST accept empty `{}` inputs and always resolve to a valid initial view state without requiring manual configuration first.
- **FR-003**: System MUST inspect a target repository's `.specify/` directory and clearly report Spec-Kit initialization readiness (`initialized` vs `missing`) along with a copyable initialization command when missing.
- **FR-004**: Launcher MUST allow selecting pipeline mode (`--full` default vs `--no-optionals`) and toggling `--swarm`, `--council`, `--boost`, `--auto-approve`, `--no-visuals`, and `--watch-ci`.
- **FR-005**: Launcher MUST enforce mutually exclusive flag semantics: when `--no-optionals` is selected, `--boost` and `--council` MUST be automatically disabled and excluded from the generated command; when `--no-visuals` is selected alongside `--auto-approve`, the UI MUST display a clear informational badge noting Phase 5.5 is skipped.
- **FR-006**: Launcher MUST support `--prompt` input in both inline text mode and file path mode, indicating whether a specified prompt file path exists inside/readable from the workspace and safely quoting/formatting the live `/e2e-sdlc ...` command string.
- **FR-007**: Launcher MUST support saving, updating, applying, and deleting up to 25 named flag presets stored durably on the server across view reloads and host restarts.
- **FR-008**: On surfaces where conversation messaging is supported, Launcher MUST allow dispatching the generated `/e2e-sdlc` command either to the current conversation or to a newly spawned background conversation.
- **FR-009**: On surfaces where conversation messaging is unavailable (such as Full-Page Sidebar), Launcher MUST hide unsupported chat-dispatch controls and provide a one-click **Copy Command** fallback.
- **FR-010**: Cockpit MUST track and display all 13 workflow milestones (`Phase 0`, `Phase 1`, `Phase 2`, `Phase 3`, `Phase 4`, `Phase 5`, `Phase 5.5`, `Phase 6`, `Phase 7`, `Phase 8`, `Phase 9`, `Phase 10`, `Phase 11`) with clear states (`idle`, `in_progress`, `waiting_approval`, `completed`, `failed`, `skipped`, `stale`).
- **FR-011**: Cockpit MUST deterministically infer baseline phase completion and progress from repository filesystem signals (`.specify/memory/constitution.md`, `.specify/feature.json`, `specs/<NNN>/spec.md`, `checklists/`, `research.md`, `plan.md`, `visuals/`, `tasks.md` task checkbox counts `[x]`/`[ ]`).
- **FR-012**: Cockpit MUST display git branch, clean/dirty status, and tracked/untracked modification count for the active repository without blocking UI rendering.
- **FR-013**: Cockpit MUST query GitHub PR and CI check status (`passing`, `pending`, `failing`, `none`, `unavailable`) for the active feature branch using a short TTL cache (20 seconds) and graceful error degradation when offline, unauthenticated, or lacking a remote PR.
- **FR-014**: Cockpit MUST allow selecting or switching the active repository path, validating directory existence safely, and maintaining up to 10 recent repositories durably on the server.
- **FR-015**: Cockpit MUST list existing Spec-Kit artifacts for the active feature and allow clicking an artifact to open it in a side-pane file viewer tab when supported by the host surface, with graceful fallback otherwise.
- **FR-016**: System MUST expose a phase telemetry reporting tool allowing an active `/e2e-sdlc` execution to register or update `run_id`, `repo_path`, `feature_dir`, `phase`, `status`, active `flags`, and `note`, persisted eagerly on the server.
- **FR-017**: Cockpit MUST merge live telemetry with deterministic filesystem inference so in-memory phases (`Phase 1`, `Phase 4`, `Phase 8`, `Phase 10`, `--boost`, `--council`, `Phase 5.5` pause) reflect live agent activity while stale `running` telemetry (`> 30 minutes` since last heartbeat) flags only its active stalled phase as `stale` (without masking newer filesystem completions or mislabeling `waiting_approval`) and can be dismissed by the user.
- **FR-018**: System MUST bound concurrent background refreshes from the UI (at most 1 active snapshot refresh at a time; never exceeding host concurrency limits) and refresh adaptively while a pipeline run is active.
- **FR-019**: `e2e-sdlc` skill instructions MUST document optional integration hooks (`open_sdlc_cockpit` at Phase 0 and `report_sdlc_phase` at phase transitions) with explicit silent degradation so workflows never block or fail when the MCP server is disabled.
- **FR-020**: System MUST serve a single self-contained UI bundle conforming to host CSP restrictions (zero external script/style/font CDNs, zero reliance on browser `localStorage`/`IndexedDB`) and dynamically adapt to host light/dark theme changes.
- **FR-021**: Global sync tooling (`scripts/link-global-skills.ps1`) MUST register and synchronize the MCP server configuration into the `swarm-dev-core` plugin using portable variables without overwriting existing operator config files or committing machine-specific paths.
- **FR-022**: System MUST support an optional environment variable override for serving a development UI build without repackaging, while falling back to the packaged self-contained UI artifact in normal operation.

### Key Entities

- **Pipeline Snapshot**: Complete read-only summary of the currently selected repository's Spec-Kit initialization status, active feature directory, inferred and live-merged phase statuses (`0`..`11` + `5.5`), task checklist metrics, artifact references, git summary, PR/CI rollup, active/stale telemetry run, saved presets, and recent repositories.
- **Phase Milestone**: Represents one of the 13 `/e2e-sdlc` steps (`id`, `label`, `optional_gate`, `status`, `source` [`telemetry` | `inferred`], `detail`, `updated_at`).
- **Launcher Configuration & Preset**: Structured representation of pipeline mode (`full` | `no_optionals`), boolean flags (`swarm`, `council`, `boost`, `auto_approve`, `no_visuals`, `watch_ci`), prompt mode (`inline` | `file`), prompt content, and preset metadata (`id`, `name`, `updated_at`).
- **Telemetry Run**: Durable record of an active or historical `/e2e-sdlc` execution (`run_id`, `repo_path`, `feature_dir`, `flags`, `current_phase`, `phase_history`, `status`, `started_at`, `heartbeat_at`, `stale`, `dismissed`).
- **Artifact Reference**: Lightweight descriptor of a Spec-Kit artifact (`label`, `relative_path`, `exists`, `file_uri`, `size_bytes`, `modified_at`) without embedding raw file contents.
- **Persistent Store State**: Server-side JSON document stored in plugin data holding `active_repo`, `recent_repos` (max 10), `presets` (max 25), `runs` (bounded recent telemetry history), and `recent_launches`.

### Assumptions

- Users operate inside Antigravity IDE/CLI with Python 3.11+ available and `git` installed; `gh` CLI may or may not be installed or authenticated.
- Repositories managed via `/e2e-sdlc` follow standard Spec-Kit conventions (`.specify/`, `specs/<NNN-short-name>/`, `feat/<NNN-short-name>`).
- Existing `graph-orchestrator` workflows (`orchestrator/` CLI, `tests/`) remain untouched and fully compatible.
- Building the standalone single-file UI asset for development requires Node.js/npm during asset authoring, while the resulting pre-built self-contained UI bundle is committed/packaged so standard Python CI and runtime users require only Python.

## Clarifications

### Session 2026-12-05

- **Feature directory resolution fallback**: If `.specify/feature.json` is missing, unreadable, or points to a non-existent directory, the cockpit resolves the active feature by matching the active git branch (`feat/<NNN-short-name>` -> `specs/<NNN-short-name>`) first, then falling back to the highest-numbered `specs/<NNN-*>` directory (or `none` if `specs/` is empty).
- **Prompt mode & preset payload**: Inline text mode and file path mode are mutually exclusive; only the currently active mode populates `--prompt`. Named presets store mode, boolean flags, and optional prompt mode/content (capped at 25 presets, FIFO/LRU overwrite blocked with explicit error or overwrite-by-name allowed).
- **Telemetry & filesystem merge precedence**: Live telemetry overrides `status` and `detail` only for the matching `(repo_path, feature_dir)` pair while not `dismissed` and (for `running` runs) within the 30-minute heartbeat staleness window; `waiting_approval` runs stay non-stale until dismissed or superseded by Phase 6/7 disk artifacts; runs with `feature_dir == ""` match only while non-stale and overlay only Phases `0..2`; structural counts (artifact existence, `tasks.md` `[x]`/`[ ]` progress, git, PR) always reflect real-time repository inspection.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can compose a valid `/e2e-sdlc` command (with mode, flags, and prompt) and dispatch or copy it in under 15 seconds with zero invalid flag combinations allowed in the generated output.
- **SC-002**: Opening any UI surface with `{}` empty arguments renders an actionable initial state (populated cockpit or onboarding view) within 1 second for local filesystem/git state without blocking on remote PR queries.
- **SC-003**: Hybrid phase inference accurately reports completion status across all 13 milestones (`Phase 0` through `Phase 11`, including `Phase 5.5`) and exact `tasks.md` `[x]`/`[ ]` counts on any Spec-Kit repository with 100% deterministic reproducibility.
- **SC-004**: Saved flag presets and recent repository selections survive 100% of view closes, pane reloads, and server restarts when stored server-side.
- **SC-005**: Inline chat cards remain compact (`<= 450px` target height) without inner vertical scrollbar trapping in typical states, while Side Pane and Full-Page Sidebar surfaces render cleanly in both light and dark host themes with zero console or CSP violations.
- **SC-006**: When `gh` CLI is absent, unauthenticated, or offline, 100% of local phase tracking, artifact navigation, and command launching capabilities remain operational with clear non-blocking status indicators.
- **SC-007**: All existing `graph-engineering` tests plus new unit/integration tests for server state, inference, command validation, subprocess safety, and UI components pass 100% in CI across Python 3.11 and 3.12 (`python -m build` succeeds cleanly).
