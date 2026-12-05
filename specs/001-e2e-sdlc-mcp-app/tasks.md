---
description: "Actionable, dependency-ordered tasks for 001-e2e-sdlc-mcp-app organized by User Story and disjoint parallel swarm ownership"
---

# Tasks: Interactive `e2e-sdlc` Process Manager MCP App

**Input**: Design documents from `specs/001-e2e-sdlc-mcp-app/`
**Prerequisites**: [plan.md](plan.md) (required), [spec.md](spec.md) (required), [data-model.md](data-model.md), [contracts/mcp-tools-contract.md](contracts/mcp-tools-contract.md), [research.md](research.md), [quickstart.md](quickstart.md), [visuals/architecture.html](visuals/architecture.html), [visuals/mockups.html](visuals/mockups.html)

**Format**: `- [ ] T### [P?] [US?] Description (exact file path)`
- **`[P]`**: Parallelizable task touching disjoint files with no dependency on incomplete sibling tasks
- **`[US#]`**: Maps directly to User Stories `US1`–`US5` from `spec.md`

---

## Phase 1: Setup & Shared Packaging Foundation

**Purpose**: Configure optional Python packaging, git ignores, golden cross-language command vectors, and verified `mcp>=2.3.0` installation on branch `feat/001-e2e-sdlc-mcp-app`.

- [ ] T001 Configure `[project.optional-dependencies]` (`mcp = ["mcp>=2.3.0"]`, included in `dev`), script `e2e-sdlc-mcp = "sdlc_mcp.server:main"`, `[tool.pytest.ini_options]` (`pythonpath = ["."]`), Hatchling wheel `packages = ["orchestrator", "sdlc_mcp"]`, and `[tool.hatch.build.targets.sdist]` excluding `mcp-apps/**/node_modules` and `mcp-apps/**/dist` in `pyproject.toml`
- [ ] T002 [P] Ignore `mcp-apps/**/node_modules/` and `mcp-apps/**/dist/` while keeping `sdlc_mcp/assets/app.html` trackable in `.gitignore`
- [ ] T003 [P] Create canonical 5-vector golden command escaping and flag-conflict fixture (inline flags, `--no-optionals` stripping `--boost` & `--council`, quotes/backticks/backslashes/newlines, quoted file path with spaces, unquoted file path) in `specs/001-e2e-sdlc-mcp-app/contracts/command-vectors.json`
- [ ] T004 Install editable package extras (`pip install -e ".[dev]" build`) into `.venv` and inspect `mcp>=2.3.0` (`MCPServer`, `Apps`, `CallToolResult`) signatures via `.venv/Scripts/python.exe`

---

## Phase 2: Foundational Backend Modules (`sdlc_mcp/`)

**Purpose**: Core Pydantic v2 schemas, cross-process atomic store, non-blocking command/git/gh/inference services, and `MCPServer` + `Apps` stdio server required by all user stories.

- [ ] T005 Create lightweight package init without eager `mcp` import (keeping stdlib-only helpers runnable cleanly) in `sdlc_mcp/__init__.py` and CLI module entrypoint `--data-dir` runner in `sdlc_mcp/__main__.py`
- [ ] T006 Define Pydantic v2 schemas (`StoreState` version=1, `RepoEntry` with UTC ISO-8601, `LauncherConfig` with `prompt_text <= 1500` chars and `prompt_file <= 512` chars and `--no-optionals` normalization, `LauncherPreset` with slugified ID `^[a-z0-9-]{1,64}$` and trimmed `1..60` char name, `TelemetryRun` / `PhaseRecord` with note `<= 500` chars, `LaunchRecord`, `CockpitSnapshot` with `initial_preset_id: str | None = None` and `< 64 KiB` budget helpers, `ErrorCode`, and uniform `{ok, error_code, error_message}` envelopes `SelectRepoResult`, `SavePresetResult`, `DeletePresetResult`, `CommandBuildResult`, `RecordLaunchResult`, `ClearTelemetryResult`, `ReportPhaseResult`) in `sdlc_mcp/models.py`
- [ ] T007 Implement `resolve_data_dir` (unsubstituted literal `${` and blank fallback to `~/.config/swarm-dev-core/e2e-sdlc/`) and `JsonStateStore` (intra-process `threading.RLock`, cross-process sidecar `state.json.lock` using `msvcrt.locking` on Windows and `fcntl.flock` on POSIX, disk re-read under lock on every mutation, `.bak` backup & corruption recovery, temp + `fsync` + 5-retry `os.replace` for WinError 5/32, enforced caps `recent_repos <= 10`, `presets <= 25` with `preset_name_empty` / `preset_name_conflict` / `max_presets_reached`, `runs <= 20`, `recent_launches <= 25`) in `sdlc_mcp/store.py`
- [ ] T008 [P] Implement flag normalization (`no_optionals` clears `boost` & `council`), warning emission (`--auto-approve` + `--no-visuals`, empty prompt, external `prompt_file`), NUL/control-byte rejection, `Path.resolve().is_relative_to(repo_path)` safe file-existence checking, and golden-vector `/e2e-sdlc` command formatting in `sdlc_mcp/command_builder.py`
- [ ] T009 [P] Implement non-blocking `git` (3s timeout) and `gh` (6s timeout) inspector (`shell=False`, `stdin=DEVNULL`, Windows `CREATE_NO_WINDOW`, 20s TTL PR cache keyed by `(canonical_repo, branch)`) where `refresh_pr=False` never spawns `gh` synchronously on cold/expired cache (returns `pr.state="pending"` immediately) and `refresh_pr=True` degrades gracefully to `"none"` or `"unavailable"` in `sdlc_mcp/git_gh.py`
- [ ] T010 Implement `resolve_default_repo` (auto-detecting `cwd` only when `.specify/` or `.git` exists and excluding `.gemini/config/plugins/`), 4-tier `feature_dir` resolver (`feature.json` -> `feat/<slug>` branch -> highest `specs/<NNN-*>` -> `None`, capped at 30 features), fenced-code-safe `tasks.md` parser (`[x]`/`[X]`/`[ ]`, `total == 0 -> percent = 0`), deterministic 13-milestone `infer_phases()` (Phases `0`..`11` including `5.5` with `data-model.md` §3 rules), artifact metadata builder with `file:///...` URIs, and hybrid telemetry merge (`stale = (status == "running") and (age > 1800s)`, `waiting_approval` never `stale`, superseded by Phase 6/7 artifacts, `feature_dir == ""` matching non-stale Phases `0..2` only, stale flagging only `current_phase` without masking completed filesystem phases) in `sdlc_mcp/inference.py`
- [ ] T011 Implement `SdlcManagerService` coordinating off-loop `git`/`gh` via `anyio.to_thread.run_sync`, deterministic `RunStatus` transitions (`failed` -> `failed`, `waiting_approval` -> `waiting_approval`, Phase `11` `completed` -> `completed`, else `running`), uniform domain error envelopes (never raising `isError=True`), `< 64 KiB` snapshot serialization enforcement (`recent_launches` preview `<= 400` chars), and UI-only `app_*` / telemetry / entrypoint handlers in `sdlc_mcp/service.py`
- [ ] T012 Implement `MCPServer` + `Apps` server (`ui://e2e-sdlc/app.html`, `text/html;profile=mcp-app`, `prefers_border=False`, `SDLC_MCP_APP_HTML` override + packaged `sdlc_mcp/assets/app.html` fallback), entrypoint tools `open_sdlc_cockpit` (with `aux_pane` & `global` `com.google.antigravity/ui.entrypoints`), `show_sdlc_launcher`, `show_sdlc_status`, model-only `report_sdlc_phase`, 7 app-only `app_*` tools (`visibility=["app"]`), concise text `content` alongside `structured_content`, and stdio `main()` in `sdlc_mcp/server.py`

**Checkpoint**: Backend package passes unit, concurrency, subprocess isolation, and wire-contract verification independently.

---

## Phase 3: User Story 1 — Visual Pipeline Launcher & Flag Builder (Priority: P1)

**Goal**: Enable developers to validate `.specify/` readiness, configure flags without invalid combinations, compose escaped `/e2e-sdlc` commands with inline or file prompts, persist up to 25 named presets, and dispatch commands to current or background conversations.

**Independent Test**: Open launcher on repos with and without `.specify/`, toggle `--no-optionals`, serialize golden-vector prompts, save/rename/delete presets concurrently across processes, and dispatch or copy commands.

### Backend & Contract Tests for US1

- [ ] T013 [P] [US1] Add cross-process `state.json.lock` two-process lost-update concurrency test, preset cap (`max_presets_reached`), case-insensitive rename conflict (`preset_name_conflict`), empty name (`preset_name_empty`), `.bak` corruption recovery, WinError 5/32 retry, and literal `${PLUGIN_DATA}` fallback tests in `tests/test_sdlc_mcp_store.py`
- [ ] T014 [P] [US1] Add shared `contracts/command-vectors.json` escaping assertions, `--no-optionals` conflict clearing, `--auto-approve` + `--no-visuals` warning, NUL/control-byte rejection, and relative `..` / external `prompt_file` containment tests in `tests/test_sdlc_mcp_command.py`

### Frontend Implementation & Tests for US1

- [ ] T015 [P] [US1] Initialize React 19 + TypeScript + `@modelcontextprotocol/ext-apps` (`^2.0.4`) + `vite-plugin-singlefile` (`^2.3.4`) + Vitest workspace in `mcp-apps/e2e-sdlc-ui/package.json`, `mcp-apps/e2e-sdlc-ui/tsconfig.json`, `mcp-apps/e2e-sdlc-ui/vite.config.ts`, `mcp-apps/e2e-sdlc-ui/vitest.config.ts`, and `mcp-apps/e2e-sdlc-ui/index.html`
- [ ] T016 [P] [US1] Define TypeScript domain & response contracts mirroring `data-model.md` and uniform `{ok, error_code, error_message}` envelopes in `mcp-apps/e2e-sdlc-ui/src/types.ts`
- [ ] T017 [P] [US1] Implement client-side flag normalizer, instant command preview serializer matching `contracts/command-vectors.json`, and Vitest suite verifying byte-identical output on all 5 golden vectors in `mcp-apps/e2e-sdlc-ui/src/lib/command.ts` and `mcp-apps/e2e-sdlc-ui/src/lib/command.test.ts`
- [ ] T018 [P] [US1] Implement capability-gated host action helpers (`sendMessage` current chat, separately gated `target: "new"` background dispatch with graceful rejection fallback, `openLink`, `com.google.antigravity/toggle-aux-pane` with `-32601`/`isError` copyable fallback, clipboard helper) in `mcp-apps/e2e-sdlc-ui/src/lib/hostBridge.ts`
- [ ] T019 [US1] Implement preset selector, save/rename/delete actions, 25-preset counter, and `preset_name_conflict` / `max_presets_reached` error surfacing in `mcp-apps/e2e-sdlc-ui/src/components/PresetManager.tsx`
- [ ] T020 [US1] Implement Visual Launcher & Flag Builder UI (`.specify/` pre-flight gate disabling chat dispatch while keeping copyable `specify init --here --integration agy --script py` + **Copy Command**, `--full`/`--no-optionals` toggle, orthogonal flag pills, conflict hints, mutually exclusive inline/file `--prompt`, live command preview, and dispatch buttons) in `mcp-apps/e2e-sdlc-ui/src/components/LauncherView.tsx`
- [ ] T021 [US1] Add React Testing Library unit tests verifying capability gating, missing-`.specify/` dispatch disabling, `--no-optionals` clearing `--boost`/`--council`, and preset conflict surfacing in `mcp-apps/e2e-sdlc-ui/src/components/LauncherView.test.tsx`

---

## Phase 4: User Stories 2 & 3 — Live 13-Milestone Cockpit & Bidirectional Telemetry (Priority: P1)

**Goal**: Deliver deterministic 13-milestone progress visualization (`0..11` + `5.5`), clickable Spec-Kit artifacts, non-blocking git/PR/CI monitoring, recent repo switching (cap 10), live hybrid telemetry overlay, and optional silent-degrading `/e2e-sdlc` skill hooks.

**Independent Test**: Inspect fixtures matching US2 AC1 and abandoned/paused telemetry runs, simulate stalled/missing `gh` returning `< 1s`, switch repos, and verify skill docs remain non-blocking when MCP is disabled.

### Backend & Skill Integration Tests + Docs for US2 & US3

- [ ] T022 [P] [US2] Add inference & telemetry unit tests covering US2 AC1 exact 13-milestone assertions (`0..8` `completed`, `9` `in_progress` `3/5` `60%`, `10..11` `idle`), 31-minute `waiting_approval` non-staleness + Phase 6/7 supersession, stale non-masking of filesystem-completed phases, `feature_dir == ""` Phases `0..2` scoping, 4-tier `feature_dir` fallback (corrupt `feature.json`, branch match, latest dir), `.gemini/config/plugins/` exclusion, and fenced-code-block `tasks.md` parsing in `tests/test_sdlc_mcp_inference.py`
- [ ] T023 [P] [US2] Add `git_gh` subprocess isolation and timing tests verifying stalled-`gh` (`time.sleep(5)` mock) cold-cache snapshot returns `pr.state="pending"` in `< 1.0s`, 20s TTL cache hits, `refresh_pr=True` PR/CI rollup states (`passing`/`pending`/`failing`/`none`), offline/missing `gh` degradation to `"unavailable"`, `shell=False` / `stdin=DEVNULL` / `CREATE_NO_WINDOW` flags in `tests/test_sdlc_mcp_git_gh.py`
- [ ] T024 [P] [US3] Document optional non-blocking `open_sdlc_cockpit` (Phase 0) and `report_sdlc_phase` (phase transitions including `waiting_approval` at Phase 5.5) hooks with explicit silent-degradation rules in `skills/e2e-sdlc/SKILL.md` and extend contract assertions in `tests/test_e2e_sdlc_skill.py`

### Frontend Implementation & Tests for US2 & US3

- [ ] T025 [P] [US2] Implement single-flight adaptive polling hook (`inFlightRef` max 1 call at a time, immediate `refresh_pr: true` when `pr.state === "pending"`, 3000ms active / 15000ms idle cadence, paused when hidden) in `mcp-apps/e2e-sdlc-ui/src/hooks/useAdaptivePolling.ts`
- [ ] T026 [US2] Implement 13-milestone Cockpit UI (repository switcher + recent repos cap 10, `git` branch/dirty badges, clickable PR + CI rollup badge, `tasks.md` progress bar, interactive 13-milestone timeline with `Live` / `Waiting for Approval · Xm` / `Stale` badges + Dismiss button, and clickable Spec-Kit artifact list calling `toggle-aux-pane` with copy-path fallback) matching approved `visuals/mockups.html` hierarchy in `mcp-apps/e2e-sdlc-ui/src/components/CockpitView.tsx`
- [ ] T027 [US3] Add React Testing Library tests covering `Waiting for Approval` age hint vs `Stale` dismissal button, `toggle-aux-pane` error fallback banner, `pending` PR immediate hydration trigger, and empty/error states in `mcp-apps/e2e-sdlc-ui/src/components/CockpitView.test.tsx`

---

## Phase 5: User Story 4 — Multi-Surface Adaptive Experience & CSP Single-File Bundle (Priority: P2)

**Goal**: Unify Side Pane (`aux_pane`), Full-Page Sidebar (`global`), and Compact Inline Chat Cards (`inline-launcher`, `inline-status`) into one `< 500 KiB` self-contained single-file HTML bundle with dynamic light/dark Antigravity theming.

**Independent Test**: Render all surface `view_hint` modes in Vitest, compile `sdlc_mcp/assets/app.html`, and verify MCP server wire registration, `< 64 KiB` snapshot cap, zero external CDNs/storage, and mockup parity.

- [ ] T028 [US4] Implement compact `<= 450px` height-disciplined `inline-launcher` and `inline-status` card components with overflow-free essential controls and Side Pane cockpit drill-down cue in `mcp-apps/e2e-sdlc-ui/src/components/InlineCards.tsx`
- [ ] T029 [US4] Implement root MCP Apps shell using `useApp` & `useHostStyles` from `@modelcontextprotocol/ext-apps/react`, handler registration before `connect()`, responsive `aux_pane` tabbed vs `global` 2-column vs `inline-*` layout routing, host theme subscription preserving unsaved form state, and Antigravity fallback CSS tokens in `mcp-apps/e2e-sdlc-ui/src/App.tsx`, `mcp-apps/e2e-sdlc-ui/src/styles.css`, and `mcp-apps/e2e-sdlc-ui/src/main.tsx`
- [ ] T030 [US4] Run `npm test` and `npm run build` in `mcp-apps/e2e-sdlc-ui/` generating self-contained `< 500 KiB` bundle at `mcp-apps/e2e-sdlc-ui/dist/index.html` and copying atomically to committed `sdlc_mcp/assets/app.html`
- [ ] T031 [US4] Add server & packaging tests in `tests/test_sdlc_mcp_server.py` verifying all 11 tools & visibilities (`["app"]`, `["model"]`, UI entrypoints `aux_pane` + `global`), `{}` empty arguments, `initial_preset_id`, `ui://e2e-sdlc/app.html` `text/html;profile=mcp-app` MIME, `SDLC_MCP_APP_HTML` override, `< 64 KiB` worst-case snapshot budget, and committed `sdlc_mcp/assets/app.html` CSP checks (`< 500 KiB`, zero external CDNs, zero `localStorage`/`IndexedDB`)

---

## Phase 6: User Story 5 — Global Plugin Distribution & Portable Sync (Priority: P2)

**Goal**: Package `sdlc_mcp` cleanly into `$HOME\.gemini\config\plugins\swarm-dev-core` via non-destructive JSON merging using portable `${PLUGIN_ROOT}` and `${PLUGIN_DATA}` variables while keeping existing skills and configs untouched.

**Independent Test**: Execute cross-platform merge helper tests on Linux/Windows and run `scripts/link-global-skills.ps1 -PluginSkillsDir <temp>` on Windows verifying non-destructive plugin layout and server startup config.

- [ ] T032 [P] [US5] Implement stdlib-only `build_e2e_sdlc_server_entry()`, `sync_mcp_config(config_path)` non-destructive atomic upsert preserving sibling `mcpServers` entries and extra keys, and CLI `--mcp-config` entrypoint in `sdlc_mcp/plugin_sync.py`
- [ ] T033 [US5] Extend `scripts/link-global-skills.ps1` backwards-compatibly (preserving `-PluginSkillsDir` and existing `config/*.json`) to mirror `sdlc_mcp/` into `$PluginRoot\sdlc_mcp` via `robocopy /MIR /XD __pycache__ .pytest_cache` (checking `$LASTEXITCODE -ge 8`) and invoke `sdlc_mcp/plugin_sync.py --mcp-config "$PluginRoot\mcp_config.json"`
- [ ] T034 [US5] Add cross-platform `plugin_sync.py` merge/idempotency/portability tests (unconditional on Linux & Windows CI) plus Windows-gated `link-global-skills.ps1` end-to-end temp-directory sync test in `tests/test_link_global_skills_mcp.py`

---

## Phase 7: Integration, Polish, Packaging & PR Delivery (`--watch-ci`)

**Purpose**: Land all swarm slices onto `feat/001-e2e-sdlc-mcp-app`, execute holistic integration/UI parity/wheel verification, converge specs, update global plugin & changelog, open PR, and watch remote CI to 100% green.

- [ ] T035 Cherry-pick/merge `backend-core`, `frontend-ui`, and `plugin-integration` share-workspace commits onto `feat/001-e2e-sdlc-mcp-app` in `graph-engineering`
- [ ] T036 Run full Python suite (`pytest -v --tb=short`), frontend Vitest (`npm test` + `npm run build`), `orchestrator` isolation check (zero `mcp`/`sdlc_mcp` imports), `python -m build` wheel (`sdlc_mcp/assets/app.html` included) + sdist (`node_modules`/`dist` excluded) audit, real stdio MCP server JSON-RPC handshake/tool/resource smoke test, and visual parity review against `specs/001-e2e-sdlc-mcp-app/visuals/mockups.html`
- [ ] T037 Execute `scripts/link-global-skills.ps1` to update local global `swarm-dev-core` plugin and verify portable `mcp_config.json` and intact `config/architect-council-review.json`
- [ ] T038 Update `## [Unreleased]` in `CHANGELOG.md` following Keep a Changelog format, commit cleanly on `feat/001-e2e-sdlc-mcp-app`, load GitHub authentication for `AntaresAndBharani` per repository workflow, push branch, open PR via `gh pr create`, and monitor `gh pr checks --watch` until Python 3.11 & 3.12 CI checks are 100% green

---

## Dependencies & Execution Order

### Story & Phase Dependencies

- **Phase 1 (Setup)**: Must complete first as shared base commit before parallel swarm branching.
- **Phase 2 (`backend-core`) & Phase 6 (`plugin-integration`)**: Can execute in parallel after Phase 1 because `plugin_sync.py` uses stdlib only and edits disjoint files from `sdlc_mcp/` core.
- **Phases 3, 4, 5 (`frontend-ui` UI slice & backend tests)**: Frontend Vite/React slices execute in parallel with backend modules (`backend-core`) using shared `types.ts` + `contracts/command-vectors.json`; `T031` (`test_sdlc_mcp_server.py` `app.html` CSP assertions) runs full unfiltered once `T030` (`sdlc_mcp/assets/app.html`) lands on the feature branch during `T035`.
- **Phase 7 (Verification, Convergence & PR)**: Depends on `T035` integrating all 3 author slices.

### Parallel Swarm File Ownership Matrix (Zero File Overlap)

| Swarm Role | Workspace Mode | Exclusive Owned Files | Tasks Covered |
|---|---|---|---|
| **Coordinator** *(Pre-Swarm + Merge)* | `inherit` | `pyproject.toml`, `.gitignore`, `contracts/command-vectors.json`, `tasks.md`, `CHANGELOG.md` | `T001`–`T004`, `T035`, `T037`–`T038` |
| **`backend-core`** | `share` | `sdlc_mcp/{__init__,__main__,models,store,command_builder,git_gh,inference,service,server}.py`, `tests/test_sdlc_mcp_{store,command,inference,git_gh,server}.py` | `T005`–`T014`, `T022`–`T023`, `T031` |
| **`frontend-ui`** | `share` | `mcp-apps/e2e-sdlc-ui/**`, `sdlc_mcp/assets/app.html` | `T015`–`T021`, `T025`–`T030` |
| **`plugin-integration`** | `share` | `sdlc_mcp/plugin_sync.py`, `scripts/link-global-skills.ps1`, `skills/e2e-sdlc/SKILL.md`, `tests/test_e2e_sdlc_skill.py`, `tests/test_link_global_skills_mcp.py` | `T024`, `T032`–`T034` |
| **`verifier`** | `inherit` *(read/verify after merge)* | Read-only audit across integrated branch (`pytest`, `vitest`, `python -m build`, stdio smoke, `visuals/mockups.html` parity) | `T036` |
