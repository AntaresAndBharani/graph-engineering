# Implementation Plan: Interactive e2e-sdlc Process Manager MCP App

**Branch**: `feat/001-e2e-sdlc-mcp-app` | **Date**: 2026-12-05 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-e2e-sdlc-mcp-app/spec.md`

---

## Summary

Build an interactive Antigravity MCP App (`e2e_sdlc` inside the `swarm-dev-core` global plugin) to visually compose, launch, and monitor `/e2e-sdlc` workflows across all three Antigravity surfaces (**Side Pane `aux_pane`**, **Full-Page Sidebar `global`**, and **Compact Inline Chat Cards**). The solution pairs a Python `mcp>=2.3.0` (`MCPServer` + `Apps`) backend (`sdlc_mcp/`) with a React + TypeScript + `@modelcontextprotocol/ext-apps` single-file HTML bundle (`mcp-apps/e2e-sdlc-ui/` -> `sdlc_mcp/assets/app.html`). Progress tracking uses a hybrid engine combining deterministic `.specify/` / `specs/` / `git` / `gh` inference with optional live phase telemetry hooks in `skills/e2e-sdlc/SKILL.md`.

---

## Technical Context

**Language/Version**: Python `>=3.11` (backend MCP server & tests); TypeScript 5.x + React 19 (frontend UI bundle compiled ahead-of-time into a single HTML artifact)

**Primary Dependencies**:
- Backend: `mcp>=2.3.0` (`MCPServer`, `Apps`) placed under `[project.optional-dependencies]` (`mcp = ["mcp>=2.3.0"]`, also included in `dev`) so existing `orchestrator` installs stay lean; `pydantic>=2.6.0` (already in `pyproject.toml`), `anyio`, Python stdlib (`subprocess`, `json`, `pathlib`, `threading`, `msvcrt`/`fcntl`)
- Frontend: `@modelcontextprotocol/ext-apps` (`^2.0.4`), `react`, `react-dom`, `vite`, `vite-plugin-singlefile` (`^2.3.4`), `zod`

**Storage**: Atomic JSON file at `${PLUGIN_DATA}/state.json` (detects unsubstituted `${` and falls back to `~/.config/swarm-dev-core/e2e-sdlc/state.json`) protected by intra-process `threading.RLock` + cross-process sidecar lock `state.json.lock` (`msvcrt.locking` on Windows / `fcntl.flock` on POSIX) + disk re-read inside the lock + `state.json.bak` + `temp + fsync + retry os.replace`. Stores active repo, up to 10 recent repos, up to 25 presets (`prompt_text <= 1500` chars), up to 20 telemetry runs, and up to 25 recent launches. Zero reliance on browser `localStorage`/`IndexedDB`.

**Testing**: `pytest` + `pytest-asyncio` (Python unit, contract, inference, subprocess isolation, and plugin sync tests across Python 3.11 & 3.12); `vitest` + `@testing-library/react` (frontend component, flag conflict, capability-gating, and height/CSP compliance tests).

**Target Platform**: Windows 11 & macOS/Linux inside Antigravity IDE/CLI (MCP stdio transport) + pure Python CI (`ubuntu-latest`, Python 3.11/3.12).

**Project Type**: Dual-package Python repo (`orchestrator/` untouched + new `sdlc_mcp/` MCP server package) with bundled static single-file React UI (`mcp-apps/e2e-sdlc-ui/` -> `sdlc_mcp/assets/app.html`) and global plugin sync (`scripts/link-global-skills.ps1` -> `swarm-dev-core`).

**Performance Goals**:
- Local snapshot (`app_get_snapshot` / `open_sdlc_cockpit`) responds in `< 250ms` (with cached PR lookup) and `< 1s` cold local inference.
- Single-file UI bundle `< 500 KiB` (well below 10 MiB resource limit).
- `CallToolResult` payloads `< 64 KiB` (well below 1 MiB trajectory cap).

**Constraints**:
- Strict SEP-1865 / Antigravity CSP (`default-src 'none'`; zero external scripts/CDNs/fonts).
- No hardcoded machine-specific paths committed in git; plugin launcher uses `${PLUGIN_ROOT}` and `${PLUGIN_DATA}`.
- Inline chat views target `<= 450px` height (never exceeding 800px).
- Max 1 concurrent background poll from UI (`<= 4` Antigravity in-flight limit).
- Zero `shell=True`, strict subprocess timeouts (`3s` git / `6s` gh), Windows `CREATE_NO_WINDOW`.

**Scale/Scope**: Single developer workstation managing multiple local repositories; up to 10 recent repos, 25 presets, 20 telemetry runs, 30 listed features per repo, 13 pipeline milestones (`0..11` + `5.5`).

---

## Constitution Check

*GATE: Evaluated against `.specify/memory/constitution.md` v1.0.0.*

| Principle | Gate Status | Compliance Design |
|---|---|---|
| **I. Global Skills Single Source of Truth** | **PASS** | `skills/e2e-sdlc/SKILL.md` remains exclusively in `skills/` and syncs to `$HOME\.gemini\config\plugins\swarm-dev-core\skills\e2e-sdlc` via `scripts/link-global-skills.ps1`. Zero shared skills copied into `.agents/skills/` or external repos. |
| **II. Environment & Machine Isolation** | **PASS** | Generated `mcp_config.json` and plugin wrapper use `${PLUGIN_ROOT}` and `${PLUGIN_DATA}` only. Repository files contain zero user home or drive paths. Existing `config/architect-council-review.json` and `config/developer.json` are preserved untouched. |
| **III. Test & CI Parity** | **PASS** | Pre-built `sdlc_mcp/assets/app.html` is committed inside package data (`pyproject.toml` Hatchling artifacts) so `.github/workflows/ci.yml` (`pytest -v --tb=short` and `python -m build` on Python 3.11 & 3.12) requires zero Node.js dependency during Python CI. |
| **IV. MCP Apps Security, CSP & State Resilience** | **PASS** | Uses `MCPServer` + `Apps` (`ui://e2e-sdlc/app.html`, `text/html;profile=mcp-app`), single-file Vite bundle with zero external network domains, eager atomic `${PLUGIN_DATA}/state.json` persistence, capability gating (`getHostCapabilities()`), empty `{}` support on entrypoints, and `< 64 KiB` payloads. |
| **V. Non-Blocking Subprocess & Graceful Degradation** | **PASS** | `git` and `gh` execute with `shell=False`, `stdin=DEVNULL`, `CREATE_NO_WINDOW`, explicit `cwd`, 3s/6s timeouts, and 20s TTL PR cache. Missing/unauthenticated `gh` degrades to `"unavailable"`. Optional `report_sdlc_phase` / `open_sdlc_cockpit` hooks in `e2e-sdlc/SKILL.md` degrade silently if MCP is disabled. |

---

## Project Structure

### Documentation (this feature)

```text
specs/001-e2e-sdlc-mcp-app/
├── spec.md                              # Feature specification (US1–US5, FR-001–FR-022)
├── checklists/
│   └── requirements.md                  # Spec validation checklist
├── research.md                          # Phase 0 research (mcp v2, ext-apps, Vite, Windows packaging)
├── data-model.md                        # Pydantic schemas, store schema, phase inference state machine
├── quickstart.md                        # Build, test, sync, and verification guide
├── contracts/
│   └── mcp-tools-contract.md            # ui:// resource, 11 tools, visibility, and host API contract
├── visuals/
│   ├── architecture.html                # Phase 5.5 interactive architecture diagram
│   └── mockups.html                     # Phase 5.5 interactive multi-surface UI mockups
└── plan.md                              # This implementation plan
```

### Source Code (repository root)

```text
graph-engineering/
├── pyproject.toml                       # Optional [mcp] extra + dev inclusion, sdlc_mcp package, e2e-sdlc-mcp script, wheel html asset + sdist node_modules/dist exclude
├── sdlc_mcp/                            # New Python MCP App server package
│   ├── __init__.py
│   ├── __main__.py                      # python -m sdlc_mcp entrypoint (--data-dir parsing)
│   ├── models.py                        # Pydantic v2 schemas (StoreState, CockpitSnapshot, uniform app_* result envelopes)
│   ├── store.py                         # RLock + cross-process state.json.lock + re-read + .bak atomic JSON persistence
│   ├── command_builder.py               # Flag conflict normalizer, prompt sanitizer, golden-vector command formatter
│   ├── inference.py                     # Deterministic Spec-Kit, task checkbox, artifact, and telemetry merge engine
│   ├── git_gh.py                        # Non-blocking git & cached gh PR/CI inspector (cold-cache "pending", 20s TTL)
│   ├── service.py                       # High-level SdlcManagerService + off-loop anyio.to_thread execution
│   ├── plugin_sync.py                   # Cross-platform non-destructive "e2e_sdlc" mcp_config.json merge helper
│   ├── server.py                        # MCPServer + Apps resource/tool definitions & stdio runner (`main()`)
│   └── assets/
│       └── app.html                     # Self-contained Vite singlefile React UI bundle (< 500 KiB)
├── mcp-apps/
│   └── e2e-sdlc-ui/                     # Frontend React + TypeScript + @modelcontextprotocol/ext-apps workspace
│       ├── package.json
│       ├── tsconfig.json
│       ├── vite.config.ts               # vite-plugin-singlefile -> ../../sdlc_mcp/assets/app.html
│       ├── vitest.config.ts             # Vitest test configuration
│       ├── index.html
│       └── src/
│           ├── main.tsx
│           ├── App.tsx                  # useApp, useHostStyles, surface routing & capability detection
│           ├── types.ts                 # TypeScript interfaces mirroring CockpitSnapshot & uniform error envelopes
│           ├── hooks/
│           │   └── useAdaptivePolling.ts # Single-flight polling hook (immediate pending PR hydrate + 3s active / paused hidden)
│           ├── lib/
│           │   ├── command.ts           # Instant flag preview & escaping matching golden vectors
│           │   ├── command.test.ts      # Shared golden-vector escaping & conflict tests
│           │   └── hostBridge.ts        # Capability-gated sendMessage (chat & background), openLink, toggle-aux-pane
│           └── components/
│               ├── CockpitView.tsx      # Repo switcher, git/PR header, 13-milestone stepper, artifacts list
│               ├── CockpitView.test.tsx # Waiting-approval exemption, stale banner, fallback tests
│               ├── LauncherView.tsx     # Mode toggle, flag pills, conflict hints, prompt input, presets, dispatch
│               ├── LauncherView.test.tsx# Capability gating & missing-.specify disabled dispatch tests
│               ├── InlineCards.tsx      # Compact <=450px inline-launcher and inline-status views
│               └── PresetManager.tsx    # Save/apply/delete preset controls + conflict error surfacing
├── skills/
│   └── e2e-sdlc/
│       └── SKILL.md                     # Add optional non-blocking open_sdlc_cockpit & report_sdlc_phase hooks
├── scripts/
│   └── link-global-skills.ps1           # Mirror skills + sdlc_mcp/ and call sdlc_mcp/plugin_sync.py (preserves -PluginSkillsDir & config/*.json)
└── tests/
    ├── test_sdlc_mcp_store.py           # Atomic JSON store, two-process lock concurrency, cap enforcement, .bak recovery, literal ${ fallback
    ├── test_sdlc_mcp_command.py         # Flag conflict normalization, golden escaping vectors, prompt_file traversal safety
    ├── test_sdlc_mcp_inference.py       # 13-milestone inference (US2 AC1), 31m waiting_approval, stale non-masking, feature_dir=="" scoping
    ├── test_sdlc_mcp_git_gh.py          # Subprocess mocks, stalled-gh <1s cold-cache pending, Windows flag, 20s PR cache, offline fallback
    ├── test_sdlc_mcp_server.py          # MCPServer/Apps registration, ui:// MIME, empty {}, <64 KiB payload, wheel/CSP app.html checks
    └── test_link_global_skills_mcp.py   # Cross-platform plugin_sync.py merge/portability tests (robocopy E2E gated to Windows)
```

**Structure Decision**: Keep `orchestrator/` completely decoupled from `sdlc_mcp/`. Add `sdlc_mcp` as a peer top-level package in `pyproject.toml` (`packages = ["orchestrator", "sdlc_mcp"]`) and keep frontend build tooling isolated under `mcp-apps/e2e-sdlc-ui/` outputting the compiled single-file asset into `sdlc_mcp/assets/app.html`.

---

## Complexity Tracking

No Constitution violations requiring exception justification. All five principles pass cleanly within this design.

---

## Interface & Tool Surface Summary

- **UI Resource**: `ui://e2e-sdlc/app.html` (`text/html;profile=mcp-app`, `_meta.ui.prefersBorder = false`, strict `default-src 'none'`, resolved via `SDLC_MCP_APP_HTML` override or packaged `sdlc_mcp/assets/app.html`).
- **Model + UI Entrypoint Tools** (`@apps.tool(resource_uri="ui://e2e-sdlc/app.html")`, all parameters optional for `{}`):
  - `open_sdlc_cockpit(repo_path=None, feature_dir=None)` — declares `com.google.antigravity/ui.entrypoints` for both `aux_pane` and `global` (`title: "e2e-sdlc"`), returns `view_hint="cockpit"` (`< 64 KiB`). Never calls `gh` synchronously on cold/expired cache (returns `pr.state="pending"`).
  - `show_sdlc_launcher(repo_path=None, preset_name=None, compact=True)` — resolves `initial_preset_id` case-insensitively and renders `inline-launcher` or full `launcher`.
  - `show_sdlc_status(repo_path=None, feature_dir=None)` — renders compact 13-milestone `inline-status`.
- **Model-Only Telemetry Tool** (`visibility=["model"]`):
  - `report_sdlc_phase(repo_path, phase, status, run_id=None, feature_dir=None, flags=None, note="")` — merges live agent progress into `${PLUGIN_DATA}/state.json` under cross-process lock, deriving `RunStatus` (`failed` | `waiting_approval` | `completed` | `running`).
- **App-Only Backend RPC Tools** (`visibility=["app"]`, uniform `{ok, error_code, error_message}` envelope):
  - `app_get_snapshot`, `app_select_repo`, `app_save_preset` (with `preset_name_conflict` & `max_presets_reached`), `app_delete_preset`, `app_build_command`, `app_record_launch`, `app_clear_stale_telemetry`.

---

## Plugin Launcher Contract

1. **Plugin Layout & Sync (`scripts/link-global-skills.ps1` + `sdlc_mcp/plugin_sync.py`)**:
   - `link-global-skills.ps1` preserves its `-PluginSkillsDir` parameter backwards-compatibly (default `$HOME\.gemini\config\plugins\swarm-dev-core\skills`), derives `$PluginRoot = Split-Path $PluginSkillsDir -Parent`, mirrors `skills/` as before, mirrors `sdlc_mcp/` into `$PluginRoot\sdlc_mcp\` via `robocopy /MIR /XD __pycache__`, preserves all existing files in `$PluginRoot\config\` (`architect-council-review.json`, `developer.json`), and invokes `sdlc_mcp/plugin_sync.py --mcp-config "$PluginRoot\mcp_config.json"`.
2. **Non-Destructive `mcp_config.json` Merge (`sdlc_mcp/plugin_sync.py`)**:
   - Reads existing `mcp_config.json` if present (preserving every sibling entry under `mcpServers`) and writes/updates **only** `mcpServers["e2e_sdlc"]`:
     ```json
     {
       "mcpServers": {
         "e2e_sdlc": {
           "command": "uv",
           "args": [
             "run", "--no-project",
             "--with", "mcp>=2.3.0",
             "--with", "pydantic>=2.6.0",
             "python", "-m", "sdlc_mcp", "--data-dir", "${PLUGIN_DATA}"
           ],
           "env": {
             "PYTHONPATH": "${PLUGIN_ROOT}"
           }
         }
       }
     }
     ```
   - Zero machine-specific absolute paths (`C:\Users\...`) are ever written into repo files or `mcp_config.json`.
   - When `--data-dir` is omitted or contains an unsubstituted literal `${` (e.g., `"${PLUGIN_DATA}"`), `sdlc_mcp/store.py` falls back cleanly to `Path.home() / ".config" / "swarm-dev-core" / "e2e-sdlc" / "state.json"`. `sdlc_mcp/assets/app.html` resolves cleanly relative to `Path(__file__).resolve().parent / "assets" / "app.html"`.
3. **Cross-Platform CI Packaging**:
   - `pyproject.toml` isolates `mcp>=2.3.0` inside `[project.optional-dependencies]` (`mcp = ["mcp>=2.3.0"]`, included in `dev`), adds `sdlc_mcp` to Hatchling wheel packages with `assets/app.html` included, and excludes `mcp-apps/**/node_modules` and `mcp-apps/**/dist` from `sdist`.
   - `tests/test_link_global_skills_mcp.py` tests `plugin_sync.py` (merge preservation, literal `${` fallback, portable tokens) unconditionally on both Linux and Windows CI, gating only the PowerShell `robocopy` E2E test to `sys.platform == "win32"`.

---

## Boost Adversarial Audit & State Simulation

Executed via 5-step `sequentialthinking` state simulation and 4-lens evaluation prior to Architect Council Review (subsequently hardened with all 7 Council Compromise amendments).

### 1. State Machine Simulation Findings

| Simulated Scenario | Failure Vector Identified | Architectural Safeguard Applied |
|---|---|---|
| **Cold Start (`{}` on `global` vs `aux_pane`, Cold PR Cache)** | When launched from global sidebar, `os.getcwd()` may resolve inside `~/.gemini/config/plugins/`; `message` & `toggle-aux-pane` may be unavailable; synchronous cold `gh` call with 6s timeout breaks `< 1s` `SC-002`. | `resolve_default_repo()` auto-detects `cwd` **only** when it contains `.specify/` or `.git/` and does **not** reside under `.gemini/config/plugins/`. `open_sdlc_cockpit` and `app_get_snapshot(refresh_pr=False)` return immediately with cached PR or `pr.state="pending"` (`< 1s`), and UI triggers off-loop `refresh_pr=True` via `anyio.to_thread.run_sync`. UI gates `sendMessage`, `Run in Background` (`target: "new"`), and `toggle-aux-pane` cleanly on host capabilities. |
| **Concurrent Multi-Process Telemetry + Polling + Missing Teardown** | Multiple stdio `sdlc_mcp` processes (IDE, CLI, multiple chats) sharing `state.json` could lose read-modify-write updates; Windows file locks during `os.replace` raise `PermissionError`; polling could breach 4-call limit. | `JsonStateStore` acquires intra-process `threading.RLock` + cross-process `state.json.lock` (`msvcrt.locking` / `fcntl.flock`), re-reads `state.json` from disk inside the lock, writes `state.json.bak`, and persists via temp + `fsync` + retry `os.replace`. React `useAdaptivePolling` enforces a single `inFlightRef` lock. |
| **Subprocess & Path Security Boundaries** | Relative `..` in `prompt_file` could act as a host filesystem existence oracle; shell interpolation of inline `--prompt` text or `git`/`gh` args could inject commands; Windows spawns console flashes. | `CommandBuilder` rejects NUL/control bytes, confines relative `prompt_file` checks inside canonical `repo_path` (`is_relative_to`), and returns `prompt_file_exists=None` with warning for external paths. `git`/`gh` run strictly with `shell=False`, `stdin=DEVNULL`, `getattr(subprocess, "CREATE_NO_WINDOW", 0)`, and 3s/6s timeouts. |
| **Degraded `gh` / Telemetry Staleness / `tasks.md` Parsing** | Missing/unauthenticated/offline `gh` stalls snapshots; uniform staleness mislabels Phase 5.5 `waiting_approval`; stale runs or `feature_dir==""` bleed across features; fenced code in `tasks.md` skews counts. | `git_gh` degrades to `pr.state="unavailable"` with 20s TTL cache. Staleness applies strictly to `running` runs (`> 1800s`), never `waiting_approval`; stale runs flag only `current_phase` without masking completed filesystem phases; `feature_dir==""` matches only while non-stale for Phases `0..2`. `tasks.md` parser skips fenced code blocks and guards `total == 0 -> percent = 0`. |

### 2. Four-Lens Deep Evaluation & Traceability

- **Lens 1 — Architecture & Schema Integrity**: `sdlc_mcp` remains strictly decoupled from `orchestrator` (`state.db` untouched); single shared `ui://e2e-sdlc/app.html` bundle serves all 3 surfaces via `view_hint` + host capabilities, eliminating multi-bundle UI drift.
- **Lens 2 — Adversarial QA & Resilience**: Verified explicit state bounds (`recent_repos <= 10`, `presets <= 25` with `prompt_text <= 1500` chars, `runs <= 20`, `recent_launches <= 25` with snapshot command preview `<= 400` chars, `available_features <= 30`), `< 64 KiB` snapshot payloads, and zero-error fallback paths across every optional dependency.
- **Lens 3 — Security & Non-Interactive Subprocess Governance**: Verified zero hardcoded machine paths in repo files (`${PLUGIN_ROOT}` / `${PLUGIN_DATA}` via `plugin_sync.py` with literal-`${` fallback), strict CSP `default-src 'none'` single-file HTML bundle, and safe `Path.resolve()` + `is_relative_to()` checks.
- **Lens 4 — Product & INVEST Traceability**: All 5 User Stories (`US1`–`US5`) and `FR-001`–`FR-022` map cleanly to verified components and test suites without scope creep:
  - `FR-001`..`FR-002`, `FR-020`, `FR-022` (Surfaces, `{}` empty init, CSP, `SDLC_MCP_APP_HTML`) -> `sdlc_mcp/server.py`, `App.tsx`, `InlineCards.tsx` -> `test_sdlc_mcp_server.py`
  - `FR-003`..`FR-009` (Pre-flight, conflict rules, escaping vectors, presets, capability-gated dispatch) -> `command_builder.py`, `store.py`, `LauncherView.tsx`, `PresetManager.tsx`, `command.ts` -> `test_sdlc_mcp_command.py`, `test_sdlc_mcp_store.py`, `command.test.ts`, `LauncherView.test.tsx`
  - `FR-010`..`FR-018` (13 milestones, inference, git/PR non-blocking cache, artifact `toggle-aux-pane`, telemetry merge, polling) -> `inference.py`, `git_gh.py`, `service.py`, `CockpitView.tsx`, `useAdaptivePolling.ts` -> `test_sdlc_mcp_inference.py`, `test_sdlc_mcp_git_gh.py`, `CockpitView.test.tsx`
  - `FR-019`, `FR-021` (Optional `SKILL.md` hooks, portable `swarm-dev-core` sync) -> `skills/e2e-sdlc/SKILL.md`, `sdlc_mcp/plugin_sync.py`, `scripts/link-global-skills.ps1` -> `test_e2e_sdlc_skill.py`, `test_link_global_skills_mcp.py`

---

## Visual Artifacts

Generated and QA-verified in Phase 5.5 (`--swarm` design collaboration between `@solution-architect`, `@ux-mockup-designer`, and `@qa-guardian`):

- **Interactive Solution Architecture Explorer**: [visuals/architecture.html](visuals/architecture.html) — Before/After clickable SVG component topology across 6 swimlanes, 4 interactive step-through sequence flows, Constitution gates (`PASS`), `--boost` & 7 Council Compromise mitigations, and filterable `FR-001`..`FR-022` traceability.
- **Multi-Surface UI/UX Prototype**: [visuals/mockups.html](visuals/mockups.html) — Interactive screen tabs across all 3 Antigravity surfaces (`Side Pane: Cockpit`, `Side Pane: Launcher & Presets`, `Global Full-Page Sidebar`, `Inline Chat Cards <= 450px`), 4 state switcher (`Populated`, `Empty`, `Loading`, `Error`), viewport toggle (`420px` vs `960px`), live command & flag-conflict preview, 13-milestone stepper (`0..11 + 5.5`), and `US1..US5` / `FR-001..FR-022` traceability drawer.

## ⚖️ Council Round 1: Functional Architect (FA)
_Harness: `claude` · Model: `claude-opus-5-5` · Effort: `high` · Mode: Independent Review_

### Agreed Points
- The plan covers the whole problem. All 5 user stories and FR-001–FR-022 map to concrete components: the launcher/builder, the 13-milestone cockpit, hybrid telemetry, the three surfaces, and global plugin sync with the `SDLC_MCP_APP_HTML` override.
- The flag rules match `skills/e2e-sdlc/SKILL.md:40-54`. `--no-optionals` clears `--boost` and `--council` and leaves `--swarm`, `--auto-approve`, `--no-visuals` and `--watch-ci` alone. Using a warning (not a hard block) for `--auto-approve` + `--no-visuals` is correct.
- The optional-gate set {4, 6, 8, 10} in `data-model.md` matches the phases `SKILL.md` says `--no-optionals` skips.
- Allowing `feature_dir == ""` in the telemetry merge (`data-model.md:179`) means Phase 1 Grill-Me telemetry can show up before `spec.md` exists. That keeps US3's in-memory phase visibility intact.
- The preset cap is resolved precisely: a 26th preset returns `max_presets_reached`, and saving under an existing name (case-insensitive) or id updates in place. This removes the "FIFO/LRU … or overwrite" ambiguity in the spec's Clarifications.
- The plan respects the scope limits: no markdown editor, no multi-repo matrix, no gate-approval or council-deadlock buttons, and no automatic `specify init`. Extras such as `ahead/behind`, `state.json.bak` and the `data_model`/`quickstart` artifact keys are small additions, not scope creep.

### Objections
- [BLOCKING] **US2 Acceptance Scenario 1 cannot pass under the plan's own inference rules.** The scenario's starting state lists `spec.md`, `plan.md`, `visuals/architecture.html` and `tasks.md` (3/5 done), and expects Phases `0..5.5` to show completed. But `data-model.md:166` only marks Phase 2 completed if `.specify/memory/constitution.md` exists and is filled in, so with this fixture Phase 2 is `idle` and the test fails. The scenario also says nothing about Phases 6, 8, 10 and 11. Under the table, Phase 6 is `idle` (no extra checklist and no `requirements.md`) while 7, 8 and 9 have moved on, which leaves a misleading gap in the stepper. Phase 8 shows `completed` only because a task is ticked. **Fix:** (a) add a filled `constitution.md` (and `checklists/requirements.md` if 6 should be completed) to the scenario's starting state, or add a rule that a later required artifact implies the earlier required phase is complete (as Phase 1 already does); and (b) list the expected status of all 13 milestones for that fixture so QA can assert it exactly.
- [BLOCKING] **The staleness rule mislabels the legitimate Phase 5.5 approval pause.** `data-model.md:74` marks a run stale when `status ∈ {running, waiting_approval}` and there has been no heartbeat for more than 1800 s. During the Phase 5.5 gate the agent is blocked on `ask_question` and cannot send heartbeats, so any approval that takes longer than 30 minutes switches from "Waiting for Approval" to "Stale" with a Dismiss button. That defeats US3 AC2 ("so the user immediately sees why the pipeline paused"), and dismissing it hides the real pause. The spec's stale rule (Edge Cases, FR-017) is meant for crashed runs, not human gates. **Fix:** exclude `waiting_approval` from staleness. If an age indicator is wanted, show it as "Waiting for Approval · no activity for Xm", and keep `stale` for `running`/`in_progress` only. Add a test with a 31-minute-old `waiting_approval` heartbeat that expects `waiting_approval`.
- [NON-BLOCKING] The plan says "12-Phase" in Lens 4, and the contract's `show_sdlc_status` says "12-phase status card", while FR-010/SC-003 say 13 milestones. Change both to 13.
- [NON-BLOCKING] Lens 4 says v1 is "bounded to the 2 agreed modules", which misdescribes a 5-story scope. Replace it with a short FR→component/test traceability table so the scope claim can be checked.
- [NON-BLOCKING] US1 AC4 says "disables direct launch (or warns clearly before dispatch)" and the plan never picks one. Recommendation: when `.specify/` is missing, disable chat dispatch and keep **Copy Command** plus the copyable `init_command`. The test then has one expected result.
- [NON-BLOCKING] **Run in Background** relies on an unverified `_meta["com.google.antigravity/message"].target = "new"` extension. Gate that button separately from **Run in This Chat** (hide it if the host rejects it) so FR-008/US1 AC6 stays satisfiable on hosts that only support the current chat.
- [NON-BLOCKING] FR-006 and the edge case require safe serialization of quotes, backticks, newlines and paths with spaces, but no canonical escaping grammar is defined. Add 3–4 golden input→command examples to the contract so preview/copy behaviour can be tested and the frontend `command.ts` and backend `command_builder.py` stay consistent.
- [NON-BLOCKING] Payload targets disagree: `< 20 KiB` (Lens 2), `< 64 KiB` (Technical Context) and "4–12 KiB typical" (data-model). Pick one budget for the tests.
- [NON-BLOCKING] How the run-level `RunStatus` (`running/waiting_approval/completed/failed`) is derived from per-phase `report_sdlc_phase` statuses is never stated. The Live badge and the 3 s polling trigger both depend on it, so state the transition rule (e.g. Phase 11 `completed` → run `completed`; any `failed` → run `failed`).
- [NON-BLOCKING] The spec edge case for an empty repo ("Phases 1–11 idle") conflicts with the Phase 2 rule when a filled constitution already exists. Update the spec edge case to "Phases 1 and 3–11 idle; Phase 2 reflects constitution state".

### Position
The plan stays faithful to the problem and does not introduce scope creep. Its five-story decomposition, flag semantics, telemetry model and degradation paths match the spec and `SKILL.md`. However, two defects would ship wrong results: the main cockpit acceptance scenario (US2 AC1) contradicts the plan's own phase-inference table, so it cannot be tested as written; and the uniform 30-minute staleness rule turns the most important human pause (the Phase 5.5 approval gate) into a dismissible "Stale" badge, which undercuts US3's goal of showing the user why the pipeline paused.

### Proposed Compromise
Two changes would get my agreement:
1. Rewrite US2 AC1 so its starting state includes a filled `constitution.md` (and states whether `checklists/requirements.md` exists), and list the expected status for all 13 milestones. Optionally, add a rule that a later required artifact implies the earlier required phase is complete.
2. Limit the staleness computation to `running` runs with `in_progress` phases, and keep `waiting_approval` displayed as-is (with an optional age hint). Add the matching inference/merge unit test.

The non-blocking notes can be handled during implementation.

VERDICT: DISAGREED

## ⚖️ Council Round 1: Technical Lead (TL)
_Harness: `agy` · Model: `claude-opus-5-5-medium` · Effort: `medium (in model ID)` · Mode: Independent Review_

### Agreed Points
- Keeping `sdlc_mcp/` as a separate top-level package, fully decoupled from `orchestrator/` and `state.db`, is the right boundary. `orchestrator/` stays untouched, so the regression surface stays small.
- One shared `ui://e2e-sdlc/app.html` bundle serves all three surfaces through `view_hint` and host capability probing. That avoids keeping several UI bundles in sync.
- Committing the prebuilt single-file `app.html` lets the existing CI (`.github/workflows/ci.yml`: `pip install -e ".[dev]"`, `pytest`, `python -m build`) keep running without Node. That matches the repo's current CI.
- The subprocess rules are correct: `shell=False`, `stdin=DEVNULL`, `getattr(subprocess, "CREATE_NO_WINDOW", 0)`, explicit `cwd`, 3s/6s timeouts, a 20s PR cache, and `gh` reporting `unavailable` when it can't run.
- The `prompt_file` path check (`resolve()` plus `is_relative_to(repo_path)`), rejecting control bytes, and guarding `tasks.md` against `total == 0` and fenced code blocks are all correct and testable.
- The telemetry hooks in `skills/e2e-sdlc/SKILL.md` are optional and fail silently. They follow the single-source skill rule and don't break the workflow when the MCP server is disabled.

### Objections
- [BLOCKING] **The shared state file can lose data across processes.** `JsonStateStore` uses only `threading.RLock`, and that lock only works inside one process. Antigravity starts one stdio MCP server per session or window, so the IDE, the CLI and several chats will run separate `sdlc_mcp` processes against the same `${PLUGIN_DATA}/state.json`. If `report_sdlc_phase` in one process and `app_save_preset` in another each do a read-modify-write, the last writer silently drops the other's presets, runs or launches. The `.bak` file and the `os.replace` retries don't prevent this. **Fix:** add a lock that works across processes around every read-modify-write: a sidecar `state.json.lock` using `msvcrt.locking` on Windows and `fcntl.flock` on POSIX, or an `O_CREAT|O_EXCL` lock file with a timeout. Re-read the file from disk while holding the lock instead of trusting the in-memory copy. Add a test in `test_sdlc_mcp_store.py` that runs two processes and checks no update is lost.
- [BLOCKING] **The plan doesn't say how the plugin starts the server.** `link-global-skills.ps1` today only mirrors `skills/` and seeds configs (lines 33–75). The plan says it will be extended to "package the sdlc_mcp launcher + portable mcp_config.json", but it never says three things:
  1. Which Python interpreter runs it.
  2. How `mcp>=2.3.0` and `pydantic` become importable in that interpreter.
  3. Whether the `sdlc_mcp` source is copied into the plugin or imported from an editable install.

  The plan also relies on `${PLUGIN_ROOT}` and `${PLUGIN_DATA}` being substituted inside `mcp_config.json`. The only local example (`structural-biology/mcp_config.json`) uses a plugin-relative `args` path with `agy-node` and no variables, so that substitution is unproven. As written, the server may simply fail to start once installed, and `test_link_global_skills_mcp.py` can't check behaviour that isn't specified. **Fix:** write down the launcher contract:
  - the exact `command`/`args`, for example `uv run --with "mcp>=2.3.0" python -m sdlc_mcp` or a venv the sync script creates under the plugin directory;
  - how source is copied (a `robocopy /MIR` of `sdlc_mcp/` into `swarm-dev-core/sdlc_mcp/`);
  - a fallback when `${PLUGIN_DATA}` isn't substituted (detect the literal `${` and use `~/.config/swarm-dev-core/`).
- [NON-BLOCKING] **Blocking calls in async handlers.** `subprocess.run` for `git` (3s) and `gh` (6s) inside async tool handlers blocks the stdio event loop and stalls concurrent calls, against the <250ms target. Wrap them with `anyio.to_thread.run_sync` or `asyncio.create_subprocess_exec`.
- [NON-BLOCKING] **Two copies of the flag logic.** `lib/command.ts` repeats the backend's flag-conflict normalizer for "parity", so the two can drift. A smaller design: the UI calls `app_build_command` (debounced) as the only source of truth, or both sides read one generated JSON rules file.
- [NON-BLOCKING] **Frontend tests never run in CI.** The vitest suite (CSP, height and capability gating) has no CI job, and the committed `app.html` can fall out of sync with `src/`. Add a pytest that compares a committed `app.html.sha256` (or source hash) with the current sources, or add a separate optional Node job.
- [NON-BLOCKING] **`mcp` as a hard dependency.** Making `mcp>=2.3.0` a core dependency of `graph-orchestrator` forces it on every orchestrator user. Put it in an `[mcp]` extra, add it to `dev`, and confirm in `research.md` that the `MCPServer`/`Apps` API exists at that pinned version.
- [NON-BLOCKING] **Package build hygiene.** Changing to `packages = ["orchestrator", "sdlc_mcp"]` is correct. Also add `[tool.hatch.build.targets.sdist] exclude = ["mcp-apps/**/node_modules", "mcp-apps/**/dist"]` so a local frontend build doesn't bloat the sdist. Check that the wheel actually contains `assets/app.html`.
- [NON-BLOCKING] **Inconsistent numbers.**
  - Payload limits: <64 KiB (line 34), <20 KiB (line 172) and the "<1 MiB" check in `test_sdlc_mcp_server.py`. Pick one limit and assert it.
  - Phase count: "13 milestones (0..11 + 5.5)" versus "Live 12-Phase Cockpit" (line 174).

### Position
The design is sound and close to minimal. It adds a separate package, one UI bundle, safe subprocess rules and an opt-in hook in the skill, and it leaves `orchestrator/` and the current CI alone. Two problems stop it from shipping correctly. First, the store's locking only works inside one process, but several MCP server processes will run at once, so presets and telemetry can be silently lost. Second, how the plugin actually starts the server (which interpreter, how dependencies are installed, how source is copied, whether variable substitution works) is not defined, so the delivered server may not start and the sync test has nothing concrete to check. The other notes are hardening and consistency items.

### Proposed Compromise
Make two changes to the plan and nothing else. In `store.py`, add a file lock that works across processes (`msvcrt.locking`/`fcntl.flock` on `state.json.lock`) and re-read the file under that lock on every mutation, with a two-process lost-update test. In the Project Structure / Interface section, add a short "Plugin Launcher Contract" that gives the exact `mcp_config.json` `command`/`args`, how dependencies are provided (a `uv run --with` call or a venv the sync script creates), how `sdlc_mcp/` is copied into `swarm-dev-core`, and the fallback when `${PLUGIN_DATA}`/`${PLUGIN_ROOT}` aren't substituted, all checked by `test_link_global_skills_mcp.py`. With those two changes I would agree.

VERDICT: DISAGREED

## ⚖️ Council Round 1: Quality Assurance (QA)
_Harness: `agy` · Model: `gemini-4-neon-high` · Effort: `high (in model ID)` · Mode: Independent Review_

### Agreed Points
- Decoupling `sdlc_mcp/` from `orchestrator/` and isolating state in `${PLUGIN_DATA}/state.json` cleanly protects `orchestrator/state.db` and existing `graph-orchestrator` workflows from runtime or schema regressions.
- Committing the pre-built single-file `sdlc_mcp/assets/app.html` bundle inside Hatchling package data preserves Node-free Python CI parity in `.github/workflows/ci.yml` across Python 3.11 and 3.12 while enforcing strict `default-src 'none'` CSP with zero external network dependencies.
- Mandating optional parameters (`{}` support) on all UI-bound entrypoints, excluding `.gemini/config/plugins/` during `cwd` auto-detection, enforcing `shell=False` + `stdin=DEVNULL` + Windows `CREATE_NO_WINDOW`, and gating host capabilities (`message`, `openLinks`, `toggle-aux-pane`) establish strong baseline contract safety across surfaces.
- Bounding persistent collections (`recent_repos <= 10`, `presets <= 25`, `runs <= 20`, `recent_launches <= 25`, `available_features <= 30`) and rejecting `..` host-filesystem existence probing in `CommandBuilder` eliminate key stability and security regression vectors.

### Objections
- [BLOCKING] **Cold-start and cache-expiry synchronous `gh` calls violate the non-blocking `< 1s` snapshot contract (`SC-002`, `FR-012`, `FR-013`).** `plan.md` targets `< 1s` cold local inference and `spec.md` (`SC-002`) mandates returning actionable local filesystem/git state within 1 second *without blocking on remote PR queries*. However, `git_gh.py` invokes `gh pr view` / `gh pr checks` synchronously with a `6s` timeout behind a `20s` TTL cache. On every cold start (`open_sdlc_cockpit({})`) or `20s` cache expiry when offline, slow, or rate-limited, snapshot calls will stall for `6s`–`12s`. **Fix:** Make `open_sdlc_cockpit` and `app_get_snapshot(refresh_pr=False)` return immediately from local filesystem/git plus cached PR state (or a non-blocking pending/unavailable placeholder on cold cache) while refreshing PR status via a single-flight background worker (or async follow-up `refresh_pr=True`), and add a timeout-isolation test proving a stalled `gh` mock cannot delay initial snapshot return past `< 1s`.
- [BLOCKING] **Incomplete and inconsistent tool response contracts between `contracts/mcp-tools-contract.md` and `data-model.md`.** First, `show_sdlc_launcher(repo_path=None, preset_name=None, compact=True)` returns `CockpitSnapshot`, but `CockpitSnapshot` in `data-model.md` has no field carrying the resolved preset (e.g., `initial_preset_id` or `initial_config`), breaking the `preset_name` contract. Second, return models and error contracts for `app_select_repo`, `app_save_preset`, `app_delete_preset`, and `app_record_launch` are undefined in `data-model.md` (and `CommandBuildResult` exists only in `mcp-tools-contract.md`), leaving error signaling (structured `error_code` vs MCP `isError`) ambiguous for `types.ts` and contract tests. Third, `app_save_preset` leaves rename collisions undefined when an existing `preset_id` is updated to a `name` that case-insensitively matches a *different* preset. **Fix:** Define explicit Pydantic response schemas and error codes (including `preset_name_conflict`) for every `app_*` tool in both `data-model.md` and `contracts/mcp-tools-contract.md`, and add `initial_preset_id: str | None` to `CockpitSnapshot` so `show_sdlc_launcher(preset_name=...)` has a testable wire contract.
- [BLOCKING] **`scripts/link-global-skills.ps1` packaging backwards compatibility and `ubuntu-latest` CI testability gap.** `.github/workflows/ci.yml` runs `pytest` on `ubuntu-latest`, whereas `scripts/link-global-skills.ps1` is a Windows PowerShell script relying on `robocopy`; running it directly in `tests/test_link_global_skills_mcp.py` will break Linux CI, while skipping the file on non-Windows leaves plugin sync untested in CI (`SC-007`). Additionally, the plan does not guarantee non-destructive JSON *merging* into `$PluginRoot/mcp_config.json` (overwriting would break any sibling MCP server configured in `swarm-dev-core`), does not preserve `-PluginSkillsDir` backwards compatibility explicitly, and does not specify how `${PLUGIN_ROOT}` resolves the `sdlc_mcp` Python package when launched from an unrelated repository's environment. **Fix:** Extract portable `mcp_config.json` generation/merge logic into a cross-platform helper (merging only the `"e2e-sdlc"` server entry while keeping `-PluginSkillsDir` and existing `config/*.json` untouched), explicitly specify how `link-global-skills.ps1` packages/locates `sdlc_mcp` under `${PLUGIN_ROOT}`, and test the merge/portability contract unconditionally on Linux and Windows CI (gating only the `robocopy` E2E test to Windows).
- [BLOCKING] **Telemetry merge bleed-through and stale-overlay contradiction (`spec.md` vs `data-model.md`).** `data-model.md` matches any non-dismissed run with `run.feature_dir == ""` against any `active_feature_dir`, allowing an abandoned Phase 0/1 run to bleed onto a different feature later worked on without MCP telemetry. Moreover, `data-model.md` still overlays `completed`/`failed`/`skipped` phase records from a stale run (`> 1800s`) over live filesystem inference (only converting `in_progress`/`waiting_approval` to `"stale"`), contradicting `spec.md` Clarifications ("only while not `dismissed` and within the 30-minute heartbeat staleness window") and masking newly completed local artifacts after a crash. **Fix:** Restrict `feature_dir == ""` telemetry matching to Phases `0..2` (or uninitialized/no-feature states) and prevent stale runs from overriding fresher deterministic filesystem completions for non-stalled phases; cover both scenarios in `test_sdlc_mcp_inference.py`.
- [NON-BLOCKING] **Worst-case `CockpitSnapshot` payload can exceed the `< 64 KiB` budget.** Allowing 25 presets × 8,000-char `prompt_text` (~200 KiB) plus 5 `recent_launches` × 8,000-char commands (~40 KiB) embedded in every `CockpitSnapshot` poll produces ~240+ KiB payloads (exceeding `plan.md`'s `< 64 KiB` goal and Lens 2's `< 20 KiB` claim, while `test_sdlc_mcp_server.py` only asserts `< 1 MiB`). Truncate/summarize `recent_launches.command` or tighten preset prompt bounds in snapshots and align the payload-size test assertion with the stated `< 64 KiB` ceiling.
- [NON-BLOCKING] **Test matrix gaps for cross-language command parity, committed `app.html` CSP/wheel packaging, and edge-case coverage.** `plan.md` duplicates flag normalization and prompt escaping across `sdlc_mcp/command_builder.py` and `mcp-apps/e2e-sdlc-ui/src/lib/command.ts` without shared golden test vectors, omits frontend test files (`vitest.config.ts`, `src/**/*.test.tsx`) from Project Structure, and omits a Python CI test verifying that committed `sdlc_mcp/assets/app.html` is `< 500 KiB`, free of external CDN URLs and `localStorage`/`IndexedDB`, and actually present inside the built Hatchling wheel (not only editable installs). Also include explicit backend test cases for the 4-tier `feature_dir` fallback chain (including corrupt/dangling `feature.json`), Windows/POSIX `.gemini/config/plugins/` exclusion, fenced code blocks and `[X]` in `tasks.md`, and simulated WinError 5/32 `os.replace` retries + `.bak` recovery.
- [NON-BLOCKING] **Cross-process lock dropped between `research.md` and `plan.md`.** `research.md` specifies an intra-process `threading.RLock` plus a cross-process file lock fallback, but `plan.md` retains only `threading.RLock`. If two Antigravity windows/CLI sessions share `${PLUGIN_DATA}/state.json`, concurrent read-modify-write mutations can silently drop presets or telemetry updates; retain a lightweight cross-process lock around store mutations.
- [NON-BLOCKING] **Regression verification for `skills/e2e-sdlc/SKILL.md` and `mcp>=2.3.0` core dependency footprint.** Ensure `SKILL.md` hook additions explicitly preserve existing strictly bounded pause rules and zero-MCP execution, and verify existing `orchestrator/` tests and CLI imports pass cleanly across Python 3.11 and 3.12 with `mcp>=2.3.0` added to `pyproject.toml`.

### Position
From a QA, contract stability, and backwards-compatibility standpoint, the overall architecture is well-scoped and properly isolated from `orchestrator/`, but the plan currently has four blocking defects that would cause CI regressions, broken wire contracts, or violated non-blocking/inference guarantees if implemented as written. Specifically, synchronous `gh` calls on cold cache break `SC-002`, several `app_*` and `show_sdlc_launcher` wire contracts are incomplete, `link-global-skills.ps1` packaging and Linux CI testability are under-specified for safe rollout, and the telemetry merge rules allow cross-feature bleed-through and stale-state masking.

### Proposed Compromise
Update `plan.md`, `data-model.md`, and `contracts/mcp-tools-contract.md` before implementation to: (1) make cold/cached PR inspection non-blocking for snapshot rendering with a single-flight background refresh and a delayed-`gh` regression test, (2) specify explicit response/error schemas for all `app_*` tools plus `initial_preset_id` on `CockpitSnapshot` and preset rename-collision rules, (3) define non-destructive `mcp_config.json` merging, `${PLUGIN_ROOT}` module resolution, and a Linux-CI-safe cross-platform test strategy for `test_link_global_skills_mcp.py`, and (4) tighten telemetry matching so `feature_dir == ""` and stale runs cannot bleed across features or mask completed local artifacts. Addressing those four items (plus optionally tightening the snapshot payload/test-matrix notes) resolves all blocking concerns cleanly.

VERDICT: DISAGREED

## ⚖️ Council Round 2: Functional Architect (FA)
_Harness: `claude` · Model: `claude-opus-5-5` · Effort: `high` · Mode: Cross-Rebuttal_

### Agreed Points
- The plan stays within the stated problem. US1–US5 and FR-001–FR-022 each map to a component, and none of the excluded items (markdown editor, multi-repo matrix, gate-approval buttons, automatic `specify init`) come back in.
- The flag semantics match `skills/e2e-sdlc/SKILL.md`. `--no-optionals` clears only `--boost` and `--council`, the optional-gate set is {4, 6, 8, 10}, and `--auto-approve` + `--no-visuals` only warns.
- Keeping `sdlc_mcp/` separate from `orchestrator/`, using one shared `ui://` bundle, and committing a prebuilt `app.html` for Node-free CI are all sound. Both peers agree.
- The preset cap is clear: the 26th save returns `max_presets_reached`, and saving under an existing id or name (case-insensitive) updates in place.
- The `prompt_file` containment check, the `tasks.md` fenced-block and `total == 0` guards, and the degradation of `gh` to `"unavailable"` are correct and testable.

### Objections
- [BLOCKING] **(Held, my Round 1) US2 AC1 can't pass under the inference table.** With the scenario's fixture, Phase 2 is `idle` because there is no filled `constitution.md`. Phase 6 is `idle` while Phases 7–9 have moved on, and Phases 6, 8, 10 and 11 have no expected values. Fix: add a filled `constitution.md` to the fixture and say whether `checklists/requirements.md` exists. Then list the expected status of all 13 milestones so QA can assert it exactly.
- [BLOCKING] **(Held, now combined with QA #4) The staleness rule is wrong in both directions.**
  - `data-model.md:74/180` marks `waiting_approval` runs stale after 1800s. That turns the Phase 5.5 human gate into a "Stale" badge the user can dismiss, which breaks US3 AC2.
  - `data-model.md:182` still overlays `completed`/`failed`/`skipped` from a stale run. That contradicts spec Clarification `spec.md:167`, under which telemetry overrides status "only while… within the 30-minute heartbeat staleness window".

  Fix: see Proposed Compromise, item 2.
- [BLOCKING] **(Adopted from TL #1) A lost update is data loss.** Presets and telemetry are lost when several `sdlc_mcp` processes run a read-modify-write on the same `state.json` at once. This goes against the "persists eagerly" guarantee in FR/research. Fix as TL proposed: a cross-process lock file, re-read the file under the lock, and a two-process test.
- [BLOCKING] **(Adopted from QA #1) The cold start breaks SC-002 as written.** `spec.md:174` says the initial state renders "within 1 second … without blocking on remote PR queries". A cold-cache `gh` call with a 6s timeout breaks that.
- [BLOCKING] **(Combined from TL #2 and QA #3) The launcher and sync deliverable for US5 isn't specified, so it can't be tested.** The spec never mentions `${PLUGIN_ROOT}`/`${PLUGIN_DATA}`. That substitution is an unproven assumption the plan depends on.
- [BLOCKING] **(Adopted from QA #2, scoped down) `show_sdlc_launcher(preset_name=…)` has no wire field that carries the resolved preset, and `app_*` error signaling is undefined.** The preset part of US1 can't be tested.
- [NON-BLOCKING] Use 13 milestones everywhere (not "12-Phase"). Pick one payload budget and assert it. Add an FR→component/test traceability table in place of "2 agreed modules".
- [NON-BLOCKING] US1 AC4: when `.specify/` is missing, disable dispatch and keep Copy Command and `init_command`. Gate **Run in Background** separately from **Run in This Chat**.
- [NON-BLOCKING] Add 3–4 golden escaping vectors that both `command_builder.py` and `command.ts` must pass. This covers both peers' duplication concerns.
- [NON-BLOCKING] State the rule that derives run-level `RunStatus` from the per-phase reports.

### Rebuttals
- TL: Cross-process lost update in `JsonStateStore`. **ACCEPT.** Silently dropping presets or telemetry is data loss, so this is BLOCKING. It also covers QA's NON-BLOCKING item on the same issue.
- TL: Plugin launcher contract (interpreter, dependency install, source copy, variable substitution) is unspecified. **ACCEPT.** `spec.md` has no `PLUGIN_ROOT`/`PLUGIN_DATA` reference, so the plan depends on an unproven host behaviour. **MODIFY** to fold in QA #3: one "Plugin Launcher Contract" section that covers command/args, dependency provisioning, the `sdlc_mcp/` copy, the fallback when a literal `${` is left unsubstituted, and a non-destructive merge of only the `e2e-sdlc` server entry into `mcp_config.json`.
- TL: Blocking `subprocess.run` inside async handlers. **ACCEPT (NON-BLOCKING).** The fix for QA #1 covers the part that matters for acceptance.
- TL: Duplicated flag logic in `command.ts`. **ACCEPT (NON-BLOCKING).** It is resolved by the shared golden vectors.
- TL: Vitest never runs in CI, and `app.html` can drift from sources. **ACCEPT (NON-BLOCKING).**
- TL: Make `mcp` an optional `[mcp]` extra. **ACCEPT (NON-BLOCKING).** A hard dependency would push `mcp` onto every orchestrator user, which is outside this feature's scope.
- TL: sdist excludes and checking that the wheel contains `app.html`. **ACCEPT (NON-BLOCKING).**
- TL: Inconsistent payload and phase counts. **ACCEPT (NON-BLOCKING).** Same as my Round 1 note.
- QA #1: Cold-start `gh` call breaks SC-002. **ACCEPT (BLOCKING). MODIFY** the fix so it doesn't require a background worker. Amended wording: "Entrypoint tools and `app_get_snapshot(refresh_pr=False)` never call `gh` synchronously. On a cold or expired cache they return `pr.state="pending"`, and the UI's next poll issues `app_get_snapshot(refresh_pr=True)` off the critical path. A test with a stalled `gh` mock asserts the snapshot returns in under 1s."
- QA #2: Incomplete `app_*` contracts. **MODIFY (BLOCKING, narrowed).** The required changes are:
  - add `initial_preset_id: str | None` to `CockpitSnapshot`;
  - state each `app_*` tool's return model;
  - use one uniform error envelope (`error_code`/`error_message` fields, not `isError`, for domain errors);
  - define `preset_name_conflict` for a rename that collides with a different preset.

  A full Pydantic schema per tool is implementation detail.
- QA #3: Linux CI testability and non-destructive `mcp_config.json` merge. **ACCEPT (BLOCKING).** Merged with TL #2 above. The merge and portability logic is tested on all platforms, and only the `robocopy` end-to-end test is gated to Windows.
- QA #4: `feature_dir == ""` bleed-through and stale overlay. **ACCEPT the stale overlay half** (spec fidelity, `spec.md:167`). **MODIFY the bleed-through half.** I still want Phase 1 Grill-Me visibility before `spec.md` exists (my Round 1 agreed point), so restricting rather than removing the match is right. Amended wording: "A run with `feature_dir == ""` matches only if it is not stale, and it only overlays Phases 0–2."
- QA: Worst-case snapshot payload exceeds 64 KiB. **ACCEPT (NON-BLOCKING).** Truncate `recent_launches.command` and the preset `prompt_text` in snapshots, and assert the chosen budget.
- QA: Test matrix gaps. **ACCEPT (NON-BLOCKING).**
- QA: Cross-process lock dropped from `research.md`. **MODIFY:** upgraded to BLOCKING per TL #1.
- QA: `SKILL.md` regression and dependency footprint checks. **ACCEPT (NON-BLOCKING).**

### Position
The plan still has no scope creep and the decomposition is right, but I keep DISAGREED. Both my Round 1 blockers stand, and neither peer disputed them. The peers have also convinced me of four more blockers, each tied to an explicit requirement:
- the SC-002 non-blocking guarantee;
- spec Clarification precedence for stale telemetry;
- the eager-persistence guarantee (cross-process data loss);
- the testability of US5 and US1-preset.

QA's telemetry finding and my staleness finding are the same defect in the merge rule from two sides, so a single corrected rule resolves both. I narrowed QA #2 and the QA #1 remedy so they fix the contract gaps without prescribing implementation detail.

### Proposed Compromise
Amend `plan.md`, `data-model.md` and `contracts/mcp-tools-contract.md` with six changes:
1. **US2 AC1 fixture.** Add a filled `constitution.md` and state whether `requirements.md` exists. List the expected status of all 13 milestones.
2. **Merge rule.**
   - A run is stale iff its status is `running` and it has had no heartbeat for more than 1800s. `waiting_approval` is never stale; at most it shows an age hint.
   - For a stale run, only `current_phase` displays `"stale"`. Every other phase falls back to filesystem inference.
   - Runs with `feature_dir == ""` match only while not stale, and only for Phases 0–2.
   - Tests: a 31-minute `waiting_approval` run, a stale run that must not mask a completed artifact, and a `""` run that must not bleed into another feature.
3. **Store lock.** Add a cross-process lock file around every read-modify-write, re-read under the lock, and add a two-process lost-update test.
4. **Cold-start PR state.** Entrypoints never call `gh` synchronously on a cold cache; they return `pr.state="pending"` with a follow-up `refresh_pr=True`. Add a stalled-`gh` test that asserts the snapshot returns in under 1s.
5. **Plugin Launcher Contract.** Specify command/args, dependency provisioning, the `sdlc_mcp/` copy, the fallback for unsubstituted variables, and a non-destructive single-entry `mcp_config.json` merge. Test it on all platforms and gate only `robocopy` to Windows.
6. **Contracts.** Add `initial_preset_id` to `CockpitSnapshot`, state each `app_*` return model, use one uniform `error_code` envelope, and define `preset_name_conflict`.

NON-BLOCKING items can be handled during implementation.

VERDICT: DISAGREED

## ⚖️ Council Round 2: Technical Lead (TL)
_Harness: `agy` · Model: `claude-opus-5-5-medium` · Effort: `medium (in model ID)` · Mode: Cross-Rebuttal_

### Agreed Points
- Keeping `sdlc_mcp/` as a separate top-level package, fully decoupled from `orchestrator/` and `state.db`, is still the right boundary. All three members endorse it.
- One shared `ui://e2e-sdlc/app.html` bundle for all three surfaces, with a committed prebuilt asset, keeps CI free of Node. It is the minimal delivery path.
- The subprocess rules (`shell=False`, `stdin=DEVNULL`, `CREATE_NO_WINDOW`, explicit `cwd`, timeouts) and the `prompt_file` confinement are correct.
- The optional, silently-degrading hooks in `skills/e2e-sdlc/SKILL.md` keep the single-source skill rule.
- The flag semantics and the optional-gate set {4, 6, 8, 10} match `SKILL.md`. I accept FA's verification of these.

### Objections
- [BLOCKING] **The store has no cross-process lock (I keep this from Round 1).** I checked: `research.md:50` decides on "intra-process `threading.RLock` and cross-process file lock fallback", but `plan.md:23,165` keeps only `threading.RLock`. Implementers build from the plan, so the lock would be dropped. Several stdio server processes (IDE, CLI, multiple chats) share `${PLUGIN_DATA}/state.json`, and their read-modify-writes will lose updates. **Fix:**
  - Put a `state.json.lock` (`msvcrt.locking` / `fcntl.flock`) around every mutation.
  - Re-read the file from disk while holding the lock.
  - Add a lost-update test that runs two processes.
- [BLOCKING] **The plugin launcher contract is undefined (kept from Round 1, now merged with QA's packaging objection).** The plan does not say:
  - which interpreter and command start the server, or how dependencies are supplied;
  - how `sdlc_mcp/` reaches `${PLUGIN_ROOT}`;
  - what happens when `${PLUGIN_*}` is not substituted;
  - that writing `mcp_config.json` must merge with existing content, not overwrite it.

  **Fix:** add a "Plugin Launcher Contract" section. Generate and merge the config in a small Python helper that `link-global-skills.ps1` calls, so the logic can be tested on Linux CI. Only the `robocopy` end-to-end test is gated to Windows.
- [BLOCKING] **US2 AC1 contradicts the inference table (FA's objection, accepted).** I confirmed that `data-model.md:166` requires a filled `constitution.md` before Phase 2 shows completed. **Fix:** see FA's compromise item 1.
- [BLOCKING] **Staleness mislabels the Phase 5.5 approval pause (FA's objection, accepted).** `data-model.md:74,180` includes `waiting_approval` in the stale rule. **Fix:** see FA's compromise item 2.
- [BLOCKING] **A cold `gh` cache blocks the snapshot (QA's objection, modified).** **Fix:**
  - `open_sdlc_cockpit` and `app_get_snapshot` never call `gh` synchronously on a cache miss. They return `pr.state="pending"` or the cached value.
  - The UI's existing single-flight poll then calls `app_get_snapshot(refresh_pr=True)`.
  - Do not add a background worker thread.
  - Add a test with a stalled `gh` mock that checks the snapshot returns in under 1s.

  This also covers my earlier async-handler note.
- [BLOCKING] **Telemetry bleed-through and the stale overlay (QA's objection, accepted).** I confirmed the issue at `data-model.md:179-183`. **Fix:**
  - A run with `feature_dir==""` matches only when no active feature can be resolved, or only for Phases 0–2.
  - Telemetry from a stale run never overrides a phase that filesystem inference marks `completed`.
- [BLOCKING] **Wire-contract gaps (QA's objection, narrowed).** **Fix:**
  - Add `initial_preset_id: str | None` to `CockpitSnapshot`.
  - Add a `preset_name_conflict` error for renames that collide.
  - State one uniform error envelope for all `app_*` tools (structured `{ok, error_code, message}`, no `isError`). I do not ask for a separate document per tool.
- [NON-BLOCKING] Make `mcp` an `[mcp]` extra plus `dev`, and add an sdist exclude for `node_modules`/`dist`.
- [NON-BLOCKING] Pick one payload budget (64 KiB) and assert it in tests. Truncate `prompt_text`/`command` inside snapshots. Fix "12-phase" to 13 everywhere.
- [NON-BLOCKING] Check backend/frontend command parity with shared golden vectors. Add a Python test that the committed `app.html` is under 500 KiB, has no external URLs or `localStorage`, and is included in the wheel.

### Rebuttals
- FA: US2 AC1 cannot be tested against the inference table: ACCEPT. Verified at `data-model.md:166`.
- FA: staleness mislabels `waiting_approval`: ACCEPT. Verified at `data-model.md:74`. Gate staleness on `running` and `in_progress` only.
- FA: "12-phase" vs 13 milestones: ACCEPT as NON-BLOCKING.
- FA: the "2 modules" scope wording should be an FR traceability table: ACCEPT as NON-BLOCKING.
- FA: pick disable-dispatch when `.specify/` is missing: ACCEPT as NON-BLOCKING.
- FA: gate Run in Background separately: ACCEPT as NON-BLOCKING.
- FA: golden escaping examples: ACCEPT as NON-BLOCKING. They also cover my duplication concern.
- FA: payload budgets disagree: ACCEPT as NON-BLOCKING.
- FA: no rule for deriving `RunStatus`: ACCEPT as NON-BLOCKING.
- FA: empty-repo edge case wording: ACCEPT as NON-BLOCKING.
- QA: synchronous cold `gh` violates SC-002: MODIFY: use a non-blocking cold path plus a UI-driven `refresh_pr=True` follow-up on the existing poll. A background worker is unnecessary.
- QA: incomplete wire contracts: MODIFY: BLOCKING only for `initial_preset_id`, the rename-collision rule and a single error envelope. Full per-tool schemas are implementation detail.
- QA: packaging, Linux CI testing, config merge: ACCEPT, merged into my launcher-contract objection through a Python merge helper.
- QA: telemetry bleed-through and stale overlay: ACCEPT.
- QA: worst-case payload: ACCEPT as NON-BLOCKING.
- QA: test-matrix gaps: ACCEPT as NON-BLOCKING.
- QA: cross-process lock as NON-BLOCKING: REBUT. Silently losing presets and telemetry is data loss, and the plan (the build input) drops the lock that `research.md` decided on. That makes it BLOCKING.
- QA: `mcp` dependency footprint and SKILL regression: ACCEPT as NON-BLOCKING. Resolve it with an `[mcp]` extra.

### Position
The architecture is sound and close to minimal. The peers found real correctness defects that I had missed: the US2 AC1 contradiction, staleness during the approval gate, `gh` blocking on a cold cache, and telemetry bleed-through. I accept each one with the narrowest fix. I keep my two Round 1 blockers. The cross-process lock is a data-loss risk, and the plan, which is what gets built, drops the lock that research decided on. The launcher contract must be specified so the installed server actually starts. I narrowed QA's contract objection to the three items needed for a testable wire contract. Until these are written into the plan, I cannot agree.

### Proposed Compromise
Amend `plan.md`, `data-model.md` and `contracts/mcp-tools-contract.md` with these seven targeted changes and nothing more:
1. Add a cross-process `state.json.lock`, re-read the file under the lock, and add a two-process test.
2. Add a Plugin Launcher Contract: command/args, dependency provisioning, source copy, a fallback when `${PLUGIN_*}` is not substituted, and a merge-only `mcp_config.json` written by a Linux-testable Python helper.
3. Give US2 AC1 a filled constitution fixture and the expected status of all 13 milestones.
4. Exclude `waiting_approval` from staleness and add a 31-minute test.
5. Never call `gh` synchronously on a cold cache: return a `pending` PR state, refresh it through `refresh_pr=True`, and add a stalled-`gh` test.
6. Restrict `feature_dir==""` matching, and never let stale telemetry override phases the filesystem shows as completed.
7. Add `initial_preset_id`, `preset_name_conflict` and one uniform `app_*` error envelope.

VERDICT: DISAGREED

## ⚖️ Council Round 2: Quality Assurance (QA)
_Harness: `agy` · Model: `gemini-4-neon-high` · Effort: `high (in model ID)` · Mode: Cross-Rebuttal_

### Agreed Points
- Isolating `sdlc_mcp/` and `${PLUGIN_DATA}/state.json` from `orchestrator/` and `state.db` keeps the regression surface against existing `graph-orchestrator` workflows minimal.
- Serving all three surfaces (`aux_pane`, `global`, `inline`) from one pre-built, single-file `sdlc_mcp/assets/app.html` (`default-src 'none'`, zero CDN/storage dependencies) preserves Node-free Python CI parity across Python 3.11 and 3.12 and avoids multi-bundle drift.
- Enforcing optional `{}` entrypoints, `.gemini/config/plugins/` exclusion during `cwd` auto-detection, host capability probing, bounded store collections, `shell=False` + `stdin=DEVNULL` + `CREATE_NO_WINDOW`, and `is_relative_to` path confinement in `CommandBuilder` establishes strong baseline safety.
- Keeping `skills/e2e-sdlc/SKILL.md` telemetry hooks strictly optional with silent degradation preserves backwards compatibility when the MCP server is disabled.

### Objections
- [BLOCKING] **Cross-process lost updates on shared `${PLUGIN_DATA}/state.json` (elevated from Round 1 via TL).** `threading.RLock` only synchronizes within a single Python process, whereas multiple Antigravity sessions/windows run separate stdio `sdlc_mcp` processes against the same state file, allowing concurrent read-modify-write mutations to silently drop presets, telemetry, or launches. **Fix:** Guard every store mutation with a cross-process sidecar lock (`state.json.lock` via `msvcrt.locking` on Windows / `fcntl.flock` on POSIX, or atomic lockfile with timeout), re-read `state.json` from disk inside the lock before applying changes, and add a two-process concurrency test in `test_sdlc_mcp_store.py`.
- [BLOCKING] **Synchronous cold-start and cache-expiry `gh` calls break the `< 1s` non-blocking snapshot contract (`SC-002`, `FR-012`, `FR-013`).** Running `gh` synchronously with a `6s` timeout behind a `20s` TTL cache stalls `open_sdlc_cockpit({})` and post-expiry snapshots for `6s`–`12s` whenever offline, slow, or rate-limited. **Fix:** Make `open_sdlc_cockpit` and `app_get_snapshot(refresh_pr=False)` return immediately from local filesystem/git plus cached PR state (or a non-blocking pending/unavailable placeholder on cold cache), offload `git`/`gh` subprocesses off the async event loop, trigger PR refresh via a single-flight background worker (or async follow-up `refresh_pr=True`), and add a stalled-`gh` mock test asserting `< 1s` return time.
- [BLOCKING] **Incomplete and inconsistent wire contracts between `contracts/mcp-tools-contract.md` and `data-model.md`.** `CockpitSnapshot` has no field to carry the preset resolved by `show_sdlc_launcher(preset_name=...)`; response and error schemas for `app_select_repo`, `app_save_preset`, `app_delete_preset`, `app_build_command`, and `app_record_launch` are missing from `data-model.md`; preset rename collisions (updating `preset_id` to another preset's case-insensitive `name`) are undefined; and `RunStatus` transitions from `report_sdlc_phase` are unstated. **Fix:** Define explicit Pydantic response and error schemas (including `preset_name_conflict`) for all `app_*` tools in both docs, add `initial_preset_id: str | None` to `CockpitSnapshot`, and specify deterministic `RunStatus` transition rules so `types.ts` and `test_sdlc_mcp_server.py` have stable contracts.
- [BLOCKING] **Under-specified plugin launcher contract, backwards-compatible `mcp_config.json` merge, and Linux CI testability (`scripts/link-global-skills.ps1`).** The plan omits how `mcp_config.json` invokes Python, provides `mcp>=2.3.0`/`pydantic`, mirrors `sdlc_mcp/`, or handles unsubstituted `${PLUGIN_ROOT}`/`${PLUGIN_DATA}` tokens; does not guarantee non-destructive JSON merging into `$PluginRoot/mcp_config.json` or `-PluginSkillsDir` backwards compatibility; and relies on a Windows `robocopy` script that cannot execute on `ubuntu-latest` CI. **Fix:** Specify the exact `mcp_config.json` `command`/`args`, dependency provisioning (`uv run --with` or plugin venv), `sdlc_mcp/` mirroring, and literal-`${` fallback in `store.py`; extract non-destructive `"e2e-sdlc"` merge/generation into a cross-platform Python helper preserving sibling MCP entries, `-PluginSkillsDir`, and `config/*.json`; and run `test_link_global_skills_mcp.py` unconditionally on Linux and Windows CI (gating only `robocopy` E2E to Windows).
- [BLOCKING] **Telemetry merge bleed-through, stale-overlay masking, and Phase 5.5 `waiting_approval` mislabeling.** Matching `run.feature_dir == ""` against any `active_feature_dir` lets an abandoned Phase 0/1 run bleed onto a different feature; overlaying stale-run `completed`/`failed`/`skipped` records masks fresher local filesystem completions; and converting `waiting_approval` to `stale` after 30 minutes mislabels legitimate human approval pauses at Phase 5.5. **Fix:** Restrict `feature_dir == ""` matching to Phases `0..2`/no-feature states, prevent stale runs from overriding fresher deterministic filesystem completions, and exclude `waiting_approval` from the 30-minute `stale` status conversion (keeping old `waiting_approval` runs dismissible via `app_clear_stale_telemetry` and superseded once Phase 6/7 artifacts appear on disk); cover all three cases in `test_sdlc_mcp_inference.py`.
- [BLOCKING] **Untestable US2 AC1 fixture contradiction against `data-model.md` inference rules.** US2 AC1 expects Phases `0..5.5` completed without a filled `.specify/memory/constitution.md` in its starting state (so Phase 2 evaluates to `idle` under `data-model.md:166`) and leaves Phases `6`, `8`, `10`, and `11` unspecified. **Fix:** Update US2 AC1's starting fixture to include a filled `constitution.md` (and state whether `checklists/requirements.md` exists) and enumerate expected statuses for all 13 milestones so `test_sdlc_mcp_inference.py` can assert the full milestone matrix deterministically.
- [NON-BLOCKING] **Worst-case `CockpitSnapshot` payload size exceeds the `< 64 KiB` budget.** Embedding up to 25 presets × 8,000-char `prompt_text` plus 5 `recent_launches` × 8,000-char commands in every snapshot can exceed `240 KiB`. Truncate/summarize `recent_launches.command` or bound inline snapshot preset previews and enforce `< 64 KiB` in `test_sdlc_mcp_server.py`.
- [NON-BLOCKING] **Test matrix, packaging hygiene, and dependency isolation gaps.** Eliminate or lock `command_builder.py`/`command.ts` parity with shared golden vectors (or single-source JSON rules), list Vitest files in Project Structure, add Python CI tests verifying committed `sdlc_mcp/assets/app.html` (`< 500 KiB`, zero CDN/`localStorage`/`IndexedDB`, source-hash freshness, and presence inside the built Hatchling wheel) plus `sdist` exclusion of `mcp-apps/**/node_modules` and `dist`, and move `mcp>=2.3.0` to an `[mcp]` optional extra (included in `[dev]`) while confirming existing `orchestrator` imports/tests pass without `mcp` on Python 3.11/3.12.

### Rebuttals
- FA: US2 AC1 fixture contradicts `data-model.md` Phase 2 rule and omits Phases 6/8/10/11: ACCEPT: Verified against `spec.md:42` and `data-model.md:166-175`; without a filled `constitution.md`, Phase 2 evaluates to `idle` and breaks testability. Prefer fixing the fixture and enumerating all 13 expected statuses rather than inferring Phase 2 from `spec.md`, so missing/template constitutions remain visibly flagged.
- FA: Staleness rule mislabels Phase 5.5 `waiting_approval` after 30 minutes: MODIFY: Exclude `waiting_approval` from the 30-minute `stale` conversion (showing an optional age hint and adding a 31-minute unit test expecting `waiting_approval`), while also ensuring abandoned `waiting_approval` runs remain dismissible via `app_clear_stale_telemetry` and are superseded once deterministic Phase 6/7 artifacts appear on disk.
- FA: "12-Phase" vs "13 milestones" wording mismatch: ACCEPT: Standardizing on 13 milestones (`0..11` + `5.5`) across `plan.md` and `mcp-tools-contract.md` prevents contract ambiguity.
- FA: Lens 4 "bounded to the 2 agreed modules" misdescribes 5-story scope; add FR→component/test traceability table: ACCEPT: Adding an FR→component/test traceability table directly strengthens test-matrix completeness and regression tracking.
- FA: US1 AC4 ambiguity when `.specify/` is missing: ACCEPT: Deterministically disabling chat dispatch while keeping Copy Command and `init_command` gives UI and contract tests one unambiguous assertion.
- FA: Gate "Run in Background" separately from "Run in This Chat": ACCEPT: Isolating support for `_meta["com.google.antigravity/message"].target = "new"` protects backwards compatibility across hosts that support `sendMessage` without the background-target extension.
- FA: Canonical escaping grammar and 3–4 golden input→command examples in contract: ACCEPT: Matches QA Round 1; golden test vectors are required to prevent backend/frontend serialization drift.
- FA: Conflicting payload budget figures (`< 20 KiB` vs `< 64 KiB` vs `4–12 KiB` vs `< 1 MiB`): ACCEPT: Matches QA Round 1; standardize on `< 64 KiB` and assert it in `test_sdlc_mcp_server.py`.
- FA: Unstated `RunStatus` derivation from per-phase `report_sdlc_phase` statuses: ACCEPT: Required for deterministic contract testing of `report_sdlc_phase`, the Live badge, and the 3s polling trigger; incorporated into QA's contract blocking item.
- FA: Empty-repo edge case ("Phases 1–11 idle") conflicts with Phase 2 when filled `constitution.md` exists: ACCEPT: Updating to "Phases 1 and 3–11 idle; Phase 2 reflects constitution state" resolves the test-case contradiction cleanly.
- TL: Shared `state.json` can lose updates across multiple MCP server processes: ACCEPT: Convinced this is BLOCKING rather than non-blocking because Antigravity spawns separate stdio server processes per session/window; elevated to QA's blocking list with sidecar locking (`msvcrt.locking`/`fcntl.flock`), disk re-read under lock, and a two-process concurrency test.
- TL: Plugin launcher contract unspecified (`command`/`args`, dependency installation, `sdlc_mcp/` mirroring, literal-`${` fallback): MODIFY: Accept all four launcher-contract specifications and combine them with QA's backwards-compatibility and CI-parity requirements—non-destructive JSON merge of only the `"e2e-sdlc"` entry in `mcp_config.json`, preserved `-PluginSkillsDir` and `config/*.json`, and a cross-platform Python helper so `test_link_global_skills_mcp.py` runs on `ubuntu-latest` CI.
- TL: Blocking `subprocess.run` inside async handlers stalls the stdio event loop: ACCEPT: Offloading `git`/`gh` via `anyio.to_thread.run_sync` or `asyncio.create_subprocess_exec` complements QA's non-blocking PR refresh requirement to preserve event-loop responsiveness under concurrent tool calls.
- TL: Duplicated flag-normalization logic in `lib/command.ts` and `command_builder.py`: ACCEPT: Consolidating onto debounced `app_build_command` or a single shared JSON rules spec eliminates cross-language drift and reduces parity regression risk.
- TL: Frontend tests absent from CI and committed `app.html` can drift from `src/`: ACCEPT: Endorse a Python CI pytest check verifying a committed source hash alongside `< 500 KiB` size, zero external URLs/storage usage, and wheel inclusion.
- TL: Move `mcp>=2.3.0` from core dependencies to an `[mcp]` optional extra (included in `[dev]`): ACCEPT: Reduces dependency and regression footprint for existing `orchestrator` users while keeping CI coverage via `.[dev]`; also verify the exact `mcp` version exposing `MCPServer`/`Apps` in `research.md`.
- TL: Package build hygiene (`sdist` exclude `mcp-apps/**/node_modules` & `dist`; verify wheel contains `assets/app.html`): ACCEPT: Directly aligns with QA Round 1 wheel-packaging verification and prevents source distribution bloat.
- TL: Inconsistent payload limits and phase counts: ACCEPT: Align on `< 64 KiB` snapshot budget (asserted in tests) and 13 milestones (`0..11` + `5.5`).

### Position
From a QA, contract stability, backwards-compatibility, and test-matrix perspective, I hold `DISAGREED` in Round 2. The core isolation from `orchestrator/` and Node-free Python CI strategy remain sound, and cross-rebuttal surfaced strong alignment across all three reviewers: I adopt TL's cross-process store locking defect as blocking, merge TL's plugin launcher contract with my backwards-compatible `mcp_config.json` merge and Linux CI testability requirement, adopt FA's US2 AC1 inference-fixture fix as blocking, and integrate FA's `waiting_approval` staleness exception into my telemetry merge fix. Resolving these six concrete contract, concurrency, non-blocking, packaging, and testability defects before implementation will eliminate the highest-risk runtime and CI regressions cleanly.

### Proposed Compromise
Update `plan.md`, `spec.md`, `data-model.md`, and `contracts/mcp-tools-contract.md` prior to implementation with six targeted amendments: (1) add cross-process file locking (`state.json.lock` via `msvcrt.locking`/`fcntl.flock`) + disk re-read inside the lock and a two-process lost-update test in `test_sdlc_mcp_store.py`; (2) make `open_sdlc_cockpit` and `app_get_snapshot(refresh_pr=False)` return immediately from local state + cached/pending PR data with off-event-loop single-flight background PR refresh and a stalled-`gh` `< 1s` test; (3) publish explicit response/error schemas for all `app_*` tools (including `preset_name_conflict`), add `initial_preset_id` to `CockpitSnapshot`, and define `RunStatus` transitions from `report_sdlc_phase`; (4) define the complete Plugin Launcher Contract (`command`/`args`, dependency provisioning, `sdlc_mcp/` mirroring, literal-`${` fallback in `store.py`, non-destructive `"e2e-sdlc"` merge into `mcp_config.json`, preserved `-PluginSkillsDir`/`config/*.json`, and a cross-platform Python helper tested on `ubuntu-latest` CI); (5) constrain `feature_dir == ""` matching to Phases `0..2`/no-feature states, prevent stale telemetry from masking newer deterministic completions, and exclude `waiting_approval` from 30-minute staleness while keeping it dismissible and superseded by Phase 6/7 artifacts; and (6) update US2 AC1's fixture with a filled `constitution.md` and expected statuses for all 13 milestones. Once those six items are reflected in the plan artifacts, I will agree.

VERDICT: DISAGREED

## ⚠️ Council Deadlock Escalation Report (Round 2)

### 1. Consensus Items (Agreed)
- The plan stays within the stated problem. US1–US5 and FR-001–FR-022 each map to a component, and none of the excluded items (markdown editor, multi-repo matrix, gate-approval buttons, automatic `specify init`) come back in. (FA)
- The flag semantics match `skills/e2e-sdlc/SKILL.md`. `--no-optionals` clears only `--boost` and `--council`, the optional-gate set is {4, 6, 8, 10}, and `--auto-approve` + `--no-visuals` only warns. (FA)
- Keeping `sdlc_mcp/` separate from `orchestrator/`, using one shared `ui://` bundle, and committing a prebuilt `app.html` for Node-free CI are all sound. Both peers agree. (FA)
- The preset cap is clear: the 26th save returns `max_presets_reached`, and saving under an existing id or name (case-insensitive) updates in place. (FA)
- The `prompt_file` containment check, the `tasks.md` fenced-block and `total == 0` guards, and the degradation of `gh` to `"unavailable"` are correct and testable. (FA)
- Keeping `sdlc_mcp/` as a separate top-level package, fully decoupled from `orchestrator/` and `state.db`, is still the right boundary. All three members endorse it. (TL)
- One shared `ui://e2e-sdlc/app.html` bundle for all three surfaces, with a committed prebuilt asset, keeps CI free of Node. It is the minimal delivery path. (TL)
- The subprocess rules (`shell=False`, `stdin=DEVNULL`, `CREATE_NO_WINDOW`, explicit `cwd`, timeouts) and the `prompt_file` confinement are correct. (TL)
- The optional, silently-degrading hooks in `skills/e2e-sdlc/SKILL.md` keep the single-source skill rule. (TL)
- The flag semantics and the optional-gate set {4, 6, 8, 10} match `SKILL.md`. I accept FA's verification of these. (TL)
- Isolating `sdlc_mcp/` and `${PLUGIN_DATA}/state.json` from `orchestrator/` and `state.db` keeps the regression surface against existing `graph-orchestrator` workflows minimal. (QA)
- Serving all three surfaces (`aux_pane`, `global`, `inline`) from one pre-built, single-file `sdlc_mcp/assets/app.html` (`default-src 'none'`, zero CDN/storage dependencies) preserves Node-free Python CI parity across Python 3.11 and 3.12 and avoids multi-bundle drift. (QA)
- Enforcing optional `{}` entrypoints, `.gemini/config/plugins/` exclusion during `cwd` auto-detection, host capability probing, bounded store collections, `shell=False` + `stdin=DEVNULL` + `CREATE_NO_WINDOW`, and `is_relative_to` path confinement in `CommandBuilder` establishes strong baseline safety. (QA)
- Keeping `skills/e2e-sdlc/SKILL.md` telemetry hooks strictly optional with silent degradation preserves backwards compatibility when the MCP server is disabled. (QA)

### 2. Disputed Items (Unresolved)
- **FA Position** (Functional Architect, `VERDICT: DISAGREED`): The plan still has no scope creep and the decomposition is right, but I keep DISAGREED. Both my Round 1 blockers stand, and neither peer disputed them. The peers have also convinced me of four more blockers, each tied to an explicit requirement: - the SC-002 non-blocking guarantee; - spec Clarification precedence for stale telemetry; - the eager-persistence guarantee (cross-process data loss); - the testability of US5 and US1-preset. QA's telemetry finding and my staleness finding are the same defect in the merge rule from two sides, so a single corrected rule resolves both. I narrowed QA #2 and the QA #1 remedy so they fix the contract gaps without prescribing implementation detail.
  - [BLOCKING] **(Held, my Round 1) US2 AC1 can't pass under the inference table.** With the scenario's fixture, Phase 2 is `idle` because there is no filled `constitution.md`. Phase 6 is `idle` while Phases 7–9 have moved on, and Phases 6, 8, 10 and 11 have no expected values. Fix: add a filled `constitution.md` to the fixture and say whether `checklists/requirements.md` exists. Then list the expected status of all 13 milestones so QA can assert it exactly.
  - [BLOCKING] **(Held, now combined with QA #4) The staleness rule is wrong in both directions.**
  - [BLOCKING] **(Adopted from TL #1) A lost update is data loss.** Presets and telemetry are lost when several `sdlc_mcp` processes run a read-modify-write on the same `state.json` at once. This goes against the "persists eagerly" guarantee in FR/research. Fix as TL proposed: a cross-process lock file, re-read the file under the lock, and a two-process test.
  - [BLOCKING] **(Adopted from QA #1) The cold start breaks SC-002 as written.** `spec.md:174` says the initial state renders "within 1 second … without blocking on remote PR queries". A cold-cache `gh` call with a 6s timeout breaks that.
  - [BLOCKING] **(Combined from TL #2 and QA #3) The launcher and sync deliverable for US5 isn't specified, so it can't be tested.** The spec never mentions `${PLUGIN_ROOT}`/`${PLUGIN_DATA}`. That substitution is an unproven assumption the plan depends on.
  - [BLOCKING] **(Adopted from QA #2, scoped down) `show_sdlc_launcher(preset_name=…)` has no wire field that carries the resolved preset, and `app_*` error signaling is undefined.** The preset part of US1 can't be tested.
- **TL Position** (Technical Lead, `VERDICT: DISAGREED`): The architecture is sound and close to minimal. The peers found real correctness defects that I had missed: the US2 AC1 contradiction, staleness during the approval gate, `gh` blocking on a cold cache, and telemetry bleed-through. I accept each one with the narrowest fix. I keep my two Round 1 blockers. The cross-process lock is a data-loss risk, and the plan, which is what gets built, drops the lock that research decided on. The launcher contract must be specified so the installed server actually starts. I narrowed QA's contract objection to the three items needed for a testable wire contract. Until these are written into the plan, I cannot agree.
  - [BLOCKING] **The store has no cross-process lock (I keep this from Round 1).** I checked: `research.md:50` decides on "intra-process `threading.RLock` and cross-process file lock fallback", but `plan.md:23,165` keeps only `threading.RLock`. Implementers build from the plan, so the lock would be dropped. Several stdio server processes (IDE, CLI, multiple chats) share `${PLUGIN_DATA}/state.json`, and their read-modify-writes will lose updates. **Fix:**
  - [BLOCKING] **The plugin launcher contract is undefined (kept from Round 1, now merged with QA's packaging objection).** The plan does not say:
  - [BLOCKING] **US2 AC1 contradicts the inference table (FA's objection, accepted).** I confirmed that `data-model.md:166` requires a filled `constitution.md` before Phase 2 shows completed. **Fix:** see FA's compromise item 1.
  - [BLOCKING] **Staleness mislabels the Phase 5.5 approval pause (FA's objection, accepted).** `data-model.md:74,180` includes `waiting_approval` in the stale rule. **Fix:** see FA's compromise item 2.
  - [BLOCKING] **A cold `gh` cache blocks the snapshot (QA's objection, modified).** **Fix:**
  - [BLOCKING] **Telemetry bleed-through and the stale overlay (QA's objection, accepted).** I confirmed the issue at `data-model.md:179-183`. **Fix:**
  - [BLOCKING] **Wire-contract gaps (QA's objection, narrowed).** **Fix:**
- **QA Position** (QA Lead, `VERDICT: DISAGREED`): From a QA, contract stability, backwards-compatibility, and test-matrix perspective, I hold `DISAGREED` in Round 2. The core isolation from `orchestrator/` and Node-free Python CI strategy remain sound, and cross-rebuttal surfaced strong alignment across all three reviewers: I adopt TL's cross-process store locking defect as blocking, merge TL's plugin launcher contract with my backwards-compatible `mcp_config.json` merge and Linux CI testability requirement, adopt FA's US2 AC1 inference-fixture fix as blocking, and integrate FA's `waiting_approval` staleness exception into my telemetry merge fix. Resolving these six concrete contract, concurrency, non-blocking, packaging, and testability defects before implementation will eliminate the highest-risk runtime and CI regressions cleanly.
  - [BLOCKING] **Cross-process lost updates on shared `${PLUGIN_DATA}/state.json` (elevated from Round 1 via TL).** `threading.RLock` only synchronizes within a single Python process, whereas multiple Antigravity sessions/windows run separate stdio `sdlc_mcp` processes against the same state file, allowing concurrent read-modify-write mutations to silently drop presets, telemetry, or launches. **Fix:** Guard every store mutation with a cross-process sidecar lock (`state.json.lock` via `msvcrt.locking` on Windows / `fcntl.flock` on POSIX, or atomic lockfile with timeout), re-read `state.json` from disk inside the lock before applying changes, and add a two-process concurrency test in `test_sdlc_mcp_store.py`.
  - [BLOCKING] **Synchronous cold-start and cache-expiry `gh` calls break the `< 1s` non-blocking snapshot contract (`SC-002`, `FR-012`, `FR-013`).** Running `gh` synchronously with a `6s` timeout behind a `20s` TTL cache stalls `open_sdlc_cockpit({})` and post-expiry snapshots for `6s`–`12s` whenever offline, slow, or rate-limited. **Fix:** Make `open_sdlc_cockpit` and `app_get_snapshot(refresh_pr=False)` return immediately from local filesystem/git plus cached PR state (or a non-blocking pending/unavailable placeholder on cold cache), offload `git`/`gh` subprocesses off the async event loop, trigger PR refresh via a single-flight background worker (or async follow-up `refresh_pr=True`), and add a stalled-`gh` mock test asserting `< 1s` return time.
  - [BLOCKING] **Incomplete and inconsistent wire contracts between `contracts/mcp-tools-contract.md` and `data-model.md`.** `CockpitSnapshot` has no field to carry the preset resolved by `show_sdlc_launcher(preset_name=...)`; response and error schemas for `app_select_repo`, `app_save_preset`, `app_delete_preset`, `app_build_command`, and `app_record_launch` are missing from `data-model.md`; preset rename collisions (updating `preset_id` to another preset's case-insensitive `name`) are undefined; and `RunStatus` transitions from `report_sdlc_phase` are unstated. **Fix:** Define explicit Pydantic response and error schemas (including `preset_name_conflict`) for all `app_*` tools in both docs, add `initial_preset_id: str | None` to `CockpitSnapshot`, and specify deterministic `RunStatus` transition rules so `types.ts` and `test_sdlc_mcp_server.py` have stable contracts.
  - [BLOCKING] **Under-specified plugin launcher contract, backwards-compatible `mcp_config.json` merge, and Linux CI testability (`scripts/link-global-skills.ps1`).** The plan omits how `mcp_config.json` invokes Python, provides `mcp>=2.3.0`/`pydantic`, mirrors `sdlc_mcp/`, or handles unsubstituted `${PLUGIN_ROOT}`/`${PLUGIN_DATA}` tokens; does not guarantee non-destructive JSON merging into `$PluginRoot/mcp_config.json` or `-PluginSkillsDir` backwards compatibility; and relies on a Windows `robocopy` script that cannot execute on `ubuntu-latest` CI. **Fix:** Specify the exact `mcp_config.json` `command`/`args`, dependency provisioning (`uv run --with` or plugin venv), `sdlc_mcp/` mirroring, and literal-`${` fallback in `store.py`; extract non-destructive `"e2e-sdlc"` merge/generation into a cross-platform Python helper preserving sibling MCP entries, `-PluginSkillsDir`, and `config/*.json`; and run `test_link_global_skills_mcp.py` unconditionally on Linux and Windows CI (gating only `robocopy` E2E to Windows).
  - [BLOCKING] **Telemetry merge bleed-through, stale-overlay masking, and Phase 5.5 `waiting_approval` mislabeling.** Matching `run.feature_dir == ""` against any `active_feature_dir` lets an abandoned Phase 0/1 run bleed onto a different feature; overlaying stale-run `completed`/`failed`/`skipped` records masks fresher local filesystem completions; and converting `waiting_approval` to `stale` after 30 minutes mislabels legitimate human approval pauses at Phase 5.5. **Fix:** Restrict `feature_dir == ""` matching to Phases `0..2`/no-feature states, prevent stale runs from overriding fresher deterministic filesystem completions, and exclude `waiting_approval` from the 30-minute `stale` status conversion (keeping old `waiting_approval` runs dismissible via `app_clear_stale_telemetry` and superseded once Phase 6/7 artifacts appear on disk); cover all three cases in `test_sdlc_mcp_inference.py`.
  - [BLOCKING] **Untestable US2 AC1 fixture contradiction against `data-model.md` inference rules.** US2 AC1 expects Phases `0..5.5` completed without a filled `.specify/memory/constitution.md` in its starting state (so Phase 2 evaluates to `idle` under `data-model.md:166`) and leaves Phases `6`, `8`, `10`, and `11` unspecified. **Fix:** Update US2 AC1's starting fixture to include a filled `constitution.md` (and state whether `checklists/requirements.md` exists) and enumerate expected statuses for all 13 milestones so `test_sdlc_mcp_inference.py` can assert the full milestone matrix deterministically.

### 3. Recommended Compromise
**No majority.** Synthesized mitigation plan: apply every member's minimal compromise below, then re-run the council.
- **FA:** Amend `plan.md`, `data-model.md` and `contracts/mcp-tools-contract.md` with six changes: 1. **US2 AC1 fixture.** Add a filled `constitution.md` and state whether `requirements.md` exists. List the expected status of all 13 milestones. 2. **Merge rule.** - A run is stale iff its status is `running` and it has had no heartbeat for more than 1800s. `waiting_approval` is never stale; at most it shows an age hint. - For a stale run, only `current_phase` displays `"stale"`. Every other phase falls back to filesystem inference. - Runs with `feature_dir == ""` match only while not stale, and only for Phases 0–2. - Tests: a 31-minute `waiting_approval` run, a stale run that must not mask a completed artifact, and a `""` run that must not bleed into another feature. 3. **Store lock.** Add a cross-process lock file around every read-modify-write, re-read under the lock, and add a two-process lost-update test. 4. **Cold-start PR state.** Entrypoints never call `gh` synchronously on a cold cache; they return `pr.state="pending"` with a follow-up `refresh_pr=True`. Add a stalled-`gh` test that asserts the snapshot returns in under 1s. 5. **Plugin Launcher Contract.** Specify command/args, dependency provisioning, the `sdlc_mcp/` copy, the fallback for unsubstituted variables, and a non-destructive single-entry `mcp_config.json` merge. Test it on all platforms and gate only `robocopy` to Windows. 6. **Contracts.** Add `initial_preset_id` to `CockpitSnapshot`, state each `app_*` return model, use one uniform `error_code` envelope, and define `preset_name_conflict`. NON-BLOCKING items can be handled during implementation.
- **TL:** Amend `plan.md`, `data-model.md` and `contracts/mcp-tools-contract.md` with these seven targeted changes and nothing more: 1. Add a cross-process `state.json.lock`, re-read the file under the lock, and add a two-process test. 2. Add a Plugin Launcher Contract: command/args, dependency provisioning, source copy, a fallback when `${PLUGIN_*}` is not substituted, and a merge-only `mcp_config.json` written by a Linux-testable Python helper. 3. Give US2 AC1 a filled constitution fixture and the expected status of all 13 milestones. 4. Exclude `waiting_approval` from staleness and add a 31-minute test. 5. Never call `gh` synchronously on a cold cache: return a `pending` PR state, refresh it through `refresh_pr=True`, and add a stalled-`gh` test. 6. Restrict `feature_dir==""` matching, and never let stale telemetry override phases the filesystem shows as completed. 7. Add `initial_preset_id`, `preset_name_conflict` and one uniform `app_*` error envelope.
- **QA:** Update `plan.md`, `spec.md`, `data-model.md`, and `contracts/mcp-tools-contract.md` prior to implementation with six targeted amendments: (1) add cross-process file locking (`state.json.lock` via `msvcrt.locking`/`fcntl.flock`) + disk re-read inside the lock and a two-process lost-update test in `test_sdlc_mcp_store.py`; (2) make `open_sdlc_cockpit` and `app_get_snapshot(refresh_pr=False)` return immediately from local state + cached/pending PR data with off-event-loop single-flight background PR refresh and a stalled-`gh` `< 1s` test; (3) publish explicit response/error schemas for all `app_*` tools (including `preset_name_conflict`), add `initial_preset_id` to `CockpitSnapshot`, and define `RunStatus` transitions from `report_sdlc_phase`; (4) define the complete Plugin Launcher Contract (`command`/`args`, dependency provisioning, `sdlc_mcp/` mirroring, literal-`${` fallback in `store.py`, non-destructive `"e2e-sdlc"` merge into `mcp_config.json`, preserved `-PluginSkillsDir`/`config/*.json`, and a cross-platform Python helper tested on `ubuntu-latest` CI); (5) constrain `feature_dir == ""` matching to Phases `0..2`/no-feature states, prevent stale telemetry from masking newer deterministic completions, and exclude `waiting_approval` from 30-minute staleness while keeping it dismissible and superseded by Phase 6/7 artifacts; and (6) update US2 AC1's fixture with a filled `constitution.md` and expected statuses for all 13 milestones. Once those six items are reflected in the plan artifacts, I will agree.

### 4. Required Action
Select one of the following commands:
- `orchestrator council --plan "specs/001-e2e-sdlc-mcp-app/plan.md" --continue 2` (Run 2 additional deliberation rounds)
- `orchestrator council --plan "specs/001-e2e-sdlc-mcp-app/plan.md" --proceed provision-story` (Accept compromise and invoke provision-story)

---

## ✅ Council Compromise Adopted (Operator Approved)

On `2026-12-05`, the operator explicitly approved adopting all 7 unanimous Architect Council compromise amendments across `spec.md`, `data-model.md`, `contracts/mcp-tools-contract.md`, `research.md`, and `plan.md` and proceeding directly to Phase 5.5 Visual Prototyping (`--swarm`):

1. **Cross-Process Store Locking**: `JsonStateStore` acquires intra-process `threading.RLock` + cross-process sidecar lock (`state.json.lock` via `msvcrt.locking` on Windows / `fcntl.flock` on POSIX), re-reads `state.json` from disk inside the lock before mutating, writes `.bak` + temp + `fsync` + retry `os.replace`, and is verified with a two-process concurrency test in `test_sdlc_mcp_store.py`.
2. **Non-Blocking Cold/Expired PR State**: Entrypoints and `app_get_snapshot(refresh_pr=False)` return immediately (`< 1s`) with cached PR data or `pr.state="pending"`; UI polling issues `refresh_pr=True` executed off the event loop (`anyio.to_thread.run_sync`), verified with a stalled-`gh` `< 1s` test in `test_sdlc_mcp_git_gh.py`.
3. **Plugin Launcher Contract**: `scripts/link-global-skills.ps1` mirrors `sdlc_mcp/` and calls cross-platform `sdlc_mcp/plugin_sync.py` to non-destructively merge `"e2e_sdlc"` (`uv run --no-project --with mcp>=2.3.0 --with pydantic>=2.6.0 python -m sdlc_mcp --data-dir ${PLUGIN_DATA}`, `PYTHONPATH=${PLUGIN_ROOT}`) into `$PluginRoot/mcp_config.json`, preserving `-PluginSkillsDir`, sibling servers, and `config/*.json`, with literal-`${` fallback in `store.py` and Linux/Windows CI tests (`test_link_global_skills_mcp.py`).
4. **Uniform Wire Contracts**: Added `initial_preset_id` to `CockpitSnapshot`, explicit `app_*` response schemas, `preset_name_conflict`, uniform `{ok, error_code, error_message}` envelope, and deterministic `RunStatus` transitions from `report_sdlc_phase`.
5. **Telemetry Merge & `waiting_approval` Exemption**: `waiting_approval` never turns `stale` (remains dismissible and superseded by Phase 6/7 disk artifacts); stale runs flag only `current_phase` without masking completed filesystem phases; `feature_dir == ""` matches only while non-stale and overlays only Phases `0..2`.
6. **US2 AC1 Fixture Parity**: Added filled `constitution.md` and `checklists/requirements.md` to US2 AC1 and enumerated expected statuses for all 13 milestones (`0..8` `completed`, `9` `in_progress` `3/5`, `10..11` `idle`).
7. **Consistency & CI Packaging Hygiene**: Standardized on `13 milestones`, unified `< 64 KiB` snapshot budget (with command/prompt truncation), moved `mcp>=2.3.0` to `[mcp]` optional extra (+ `[dev]`), excluded `mcp-apps/**/node_modules` & `dist` from `sdist`, added 4 golden escaping vectors, and added wheel + CSP/size tests for `sdlc_mcp/assets/app.html`.
