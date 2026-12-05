---
name: e2e-sdlc
description: >-
  End-to-end autonomous Spec-Kit SDLC orchestrator triggered by `/e2e-sdlc`.
  Interviews the user on functional requirements (`/grill-me` style), executes
  the Spec-Kit lifecycle (`constitution` -> `specify` -> `clarify` -> `plan`),
  generates interactive HTML UI mockups and interactive HTML solution
  architecture diagrams (`generative_ui`) for a single upfront Visual Approval
  Gate before coding, then completes `checklist` -> `tasks` -> `analyze` ->
  `implement` -> `converge` and opens a Pull Request. Supports `--full`
  (default), `--no-optionals`, opt-in `--swarm` (native multi-agent swarm),
  opt-in `--council` (`/architect-council-review`), opt-in `--boost`
  (4-lens adversarial audit), `--auto-approve`, `--no-visuals`, `--watch-ci`,
  and `--prompt <text | file>`.
---

# End-to-End Spec-Kit SDLC (`/e2e-sdlc`)

Orchestrates the complete requirement-to-PR lifecycle in a Spec-Kit initialized repository, combining upfront codebase-aware requirement discovery (`/grill-me`), Spec-Kit specification & architecture planning (`speckit-*`), self-contained interactive HTML visual mockups & architecture diagrams (`generative_ui`), opt-in multi-agent swarm & council review, and verified PR delivery.

> **Global skill — never copy it into a project.** Its single source of truth is
> `graph-engineering/skills/e2e-sdlc/`, exposed globally through
> `$HOME\.gemini\config\plugins\swarm-dev-core\skills\e2e-sdlc` (run `graph-engineering/scripts/link-global-skills.ps1` to sync).

---

## Command Syntax & Arguments

```text
/e2e-sdlc [--full | --no-optionals] [--swarm] [--council] [--boost] [--auto-approve] [--no-visuals] [--watch-ci] [--prompt <text-or-file-path>]
```

### Argument Parsing Rules

1. **Mode Selection (`--full` vs `--no-optionals`)**:
   - **`--full`** *(Default when neither flag is specified)*: Runs the complete pipeline including all optional quality and convergence gates:
     `Grill-Me` → `speckit-constitution` → `speckit-specify` → `speckit-clarify` → `speckit-plan` *(+ optional `--boost` / `--council`)* → `Phase 5.5 Visual Prototyping & Approval` *(unless `--no-visuals`)* → `speckit-checklist` → `speckit-tasks` → `speckit-analyze` → `speckit-implement` → `speckit-converge` (auto-looping `speckit-implement` if gaps exist) → `PR Creation`.
   - **`--no-optionals`**: Runs only the core delivery steps:
     `Grill-Me` → `speckit-constitution` → `speckit-specify` → `speckit-plan` → `Phase 5.5 Visual Prototyping & Approval` *(unless `--no-visuals`)* → `speckit-tasks` → `speckit-implement` → `PR Creation`.
     `--no-optionals` skips `speckit-clarify`, `speckit-checklist`, `speckit-analyze`, `speckit-converge`, `--council`, and `--boost`.
   - **Never run** `speckit-taskstoissues` (deprecated) in either mode.

2. **Swarm & Review Flags (Opt-In)**:
   - **`--swarm`** *(Opt-in native `/swarm`)*: Explicitly authorizes and activates the built-in native swarm (`native_swarm` / `swarm` tool + shared message board) for:
     - **Phase 5.5 Design Swarm**: `@ux-mockup-designer` *(when UI changes exist)*, `@solution-architect`, and `@qa-guardian` collaborating in parallel on `mockups.html` and `architecture.html`.
     - **Phase 9 Implementation Swarm**: parallel author workers using `workspace:"share"` (only when `tasks.md` splits into 2+ independent modules/layers) plus `@verifier`.
     - Without `--swarm`, NEVER invoke `swarm` unprompted; use lightweight parallel subagents (`invoke_subagent` / `run_workflow` per `swarm-orchestration`) or direct single-agent execution to conserve quota.
   - **`--council`** *(Opt-in `/architect-council-review`)*: Runs the tri-role parallel Architect Council (`FA` + `TL` + `QA`) on `specs/<NNN-short-name>/plan.md` at the end of Phase 5 before Phase 5.5 *(ignored in `--no-optionals`)*.
   - **`--boost`** *(Opt-in 360° Adversarial Audit)*: Runs the 4-lens deep analysis and `sequential-thinking` MCP state simulation from `user-story-refining` during Phase 5 *(ignored in `--no-optionals`)*.

3. **Visual & Approval Gate Flags**:
   - **Default (neither `--auto-approve` nor `--no-visuals`)**: Generates self-contained interactive HTML visuals in Phase 5.5 (`architecture.html` always; `mockups.html` when `has_ui_changes == true`) and pauses **once** at the Visual Approval Gate before generating tasks and coding.
   - **`--auto-approve`**: Still generates and saves the Phase 5.5 HTML visual artifacts (unless `--no-visuals` is set), logs their links, and proceeds immediately to Phase 6 without pausing for human sign-off.
   - **`--no-visuals`**: Skips Phase 5.5 completely (no HTML visual generation and no visual approval pause).

4. **Prompt Resolution (`--prompt <text-or-file-path>`)**:
   - Extract the argument passed after `--prompt` (or any remaining prompt text if `--prompt` is omitted).
   - If the value resolves to an existing file on disk (relative to the repository root or absolute path), read that file's full content as the requirement prompt.
   - Otherwise, treat the inline text (together with any images/media attached to the user's message) as the requirement prompt.
   - If no prompt text, file, or image is provided, ask the user what feature they want to build using `ask_question`.

5. **CI Watch Flag (`--watch-ci`)**:
   - **Default (omitted)**: Your work finishes immediately after opening the Pull Request and reporting its URL.
   - **`--watch-ci` present**: After opening the Pull Request, monitor remote GitHub Actions checks (`gh pr checks` / `gh run watch`) until 100% green before finishing.

---

## Core Autonomy & Interaction Rules (CRITICAL)

1. **Strictly Bounded Pause Points**:
   - You may pause for user input **ONLY** at:
     1. Genuine **functional or product requirement ambiguities** in Phase 1 (`Grill-Me`) or Phase 4 (`speckit-clarify`) via `ask_question` (one question at a time, recommended option listed first with `(Recommended)`).
     2. The single **Phase 5.5 Visual Design & Architecture Approval Gate** via `ask_question` (skipped when `--auto-approve` or `--no-visuals` is set).
     3. A `--council` deadlock (`exit 2`, stopping to report the Council Deadlock Escalation Report verbatim) or the Phase 0 `.specify/` missing pre-flight error.
   - Never ask the user *"Should I proceed to the next step?"*, *"Do you approve the spec/plan/tasks text?"*, *"Would you like me to apply remediation edits?"*, or *"Do you want to proceed despite unchecked checklists?"*.
   - Between non-gated phases, immediately start the next step in the pipeline.

2. **Codebase-First Discovery**:
   - If a question can be answered by exploring the repository (existing architecture, routes, models, UI components, design tokens, data sources, tests, or recent commits/specs), explore the codebase yourself instead of asking the user.

---

## Optional MCP Cockpit & Live Telemetry Integration

When the `e2e_sdlc` MCP server (`swarm-dev-core`) is enabled in the active session, `/e2e-sdlc` can stream live progress to the Pipeline Cockpit using two optional tools:

1. **Best-Effort Cockpit Launch (Phase 0)**:
   - At Phase 0 startup (once the target repository is known), if `open_sdlc_cockpit` is present in your active toolset, call `open_sdlc_cockpit(repo_path="<repo-root>")` once to open/refresh the live cockpit view.
2. **Phase Transition Telemetry (`report_sdlc_phase`)**:
   - If `report_sdlc_phase` is present in your active toolset, emit concise phase transitions (`repo_path`, `phase` in `"0".."11"` or `"5.5"`, `status` in `"in_progress" | "waiting_approval" | "completed" | "failed" | "skipped"`, optional `run_id`, `feature_dir`, normalized `flags`, and short `note` <= 500 chars):
     - **Phase 0**: `phase="0", status="in_progress"` (capture returned `run_id` for subsequent updates) -> `status="completed"`.
     - **Phases 1–10**: emit `status="in_progress"` on entry (including `feature_dir="specs/<NNN-short-name>"` starting in Phase 3) and `status="completed"` on completion (or `status="skipped"` when `--no-optionals` or `--no-visuals` skips an optional phase).
     - **Phase 5.5 Visual Approval Gate**: immediately before pausing on `ask_question`, call `report_sdlc_phase(..., phase="5.5", status="waiting_approval", note="Waiting for visual design approval")`; after approval, emit `phase="5.5", status="completed"`.
     - **Phase 11 Completion**: emit `report_sdlc_phase(..., phase="11", status="completed", note="PR created")` when the workflow finishes.
     - **Fatal Error / Halt**: if a fatal error stops execution (e.g., missing `.specify/` at Phase 0, `--council` deadlock exit `2`, or an unrecoverable build/test error), emit `report_sdlc_phase(..., phase="<current-phase>", status="failed", note="<concise error reason>")`.
3. **Silent Degradation (MANDATORY)**:
   - MCP cockpit and telemetry calls are **strictly optional**. If `open_sdlc_cockpit` or `report_sdlc_phase` is unavailable, disabled, unconfigured, times out, or returns an error:
     - **Silently ignore** the missing or failed tool call and proceed immediately with `/e2e-sdlc`.
     - **NEVER** block, stall, retry excessively (zero retries on failure), abort, or surface warnings/prompts to the user because MCP telemetry is unavailable.
     - **NEVER** alter the **Strictly Bounded Pause Points** or any CLI flag behavior (`--full`, `--no-optionals`, `--swarm`, `--council`, `--boost`, `--auto-approve`, `--no-visuals`, `--watch-ci`, `--prompt`).

---

## Execution Pipeline

### Phase 0: Pre-Flight Validation & Project Discovery

1. **Verify Spec-Kit Initialization**:
   - Check that the `.specify/` directory exists at the root of the active workspace/repository.
   - **STOP CONDITION**: If `.specify/` does **not** exist, halt immediately and display a clear error message:
     > ❌ **Spec-Kit is not initialized in this repository** (`.specify/` directory missing). Please initialize Spec-Kit first (e.g., `specify init --here --integration agy --script py`) and re-run `/e2e-sdlc`.
2. **Load Project & UI Context**:
   - Read `GEMINI.md`, `AGENTS.md`, `README.md`, and `.specify/memory/constitution.md` (if present) to understand the stack, architecture boundaries, and test/lint commands.
   - Check `git status` and recent commits/`specs/` directories to understand the latest changes referenced by the user.
   - Identify the repository's UI stack and design-system tokens (if any): Jetpack Compose/Material 3 theme files, web Tailwind/CSS tokens, Textual TUI widgets, or confirm whether the repo/area is backend/CLI/workflow-only.

---

### Phase 1: Requirement Discovery (`/grill-me`)

1. Analyze the resolved `--prompt` (and any attached images/screenshots/mockups) against the actual codebase.
2. Determine UI scope (`has_ui_changes`):
   - `true` if the feature creates or modifies user-facing screens, views, dialogs, TUI panels, interactive widgets, or visual layouts.
   - `false` if purely backend APIs, database/migrations, CLI commands without TUI screens, CI workflows, or infrastructure (if uncertain and UI might be implied, clarify via `ask_question`).
3. Walk through the functional design tree:
   - Resolve technical/architectural dependencies by inspecting existing code (services, APIs, state stores, UI screens).
   - For any underspecified **functional behavior, scope boundary, state transition, or UX flow** where multiple valid product interpretations exist, interview the user **one question at a time** via the `ask_question` tool (with `(Recommended)` on the first option).
4. As soon as all functional ambiguities are resolved, synthesize the consolidated requirement brief (including `has_ui_changes`) in memory and **immediately proceed to Phase 2 without asking for confirmation to continue**.

---

### Phase 2: Governance Alignment (`speckit-constitution`)

1. Read `.agents/skills/speckit-constitution/SKILL.md` (if present in the repo) and follow its template resolution flow:
   - Run `.specify/scripts/powershell/resolve-template.ps1 constitution-template -Json` from the repo root.
   - Load `.specify/memory/constitution.md` if it exists.
2. **Autonomous Override**:
   - If `.specify/memory/constitution.md` is an unfilled template or missing, populate it with concrete, declarative principles derived from `GEMINI.md`/`AGENTS.md`/`README.md` and the user's architectural constraints (e.g., data source boundaries, test parity, modularity).
   - If `.specify/memory/constitution.md` is already populated, preserve existing principles and only amend/bump `CONSTITUTION_VERSION` if the user's prompt introduces a new project-wide governance rule.
   - Ensure no unexplained `[ALL_CAPS_IDENTIFIER]` tokens or temporary HTML comment scratch reports remain in `.specify/memory/constitution.md`.
   - Do **not** stop at the `Next Actions` section—immediately proceed to Phase 3.

---

### Phase 3: Feature Specification (`speckit-specify`)

1. Read `.agents/skills/speckit-specify/SKILL.md` and execute the specification workflow using the consolidated requirement brief from Phase 1:
   - Generate a concise 2–4 word `<short-name>` and determine the next sequential feature directory `specs/<NNN-short-name>` (checking `.specify/init-options.json` and existing `specs/` subdirectories).
   - Create and switch to the feature branch `feat/<NNN-short-name>` (from `main` or current base branch if not already on the feature branch).
   - Persist `{"feature_directory": "specs/<NNN-short-name>"}` to `.specify/feature.json`.
   - Resolve `spec-template` and write the complete, unambiguous `specs/<NNN-short-name>/spec.md`.
   - Generate and validate `specs/<NNN-short-name>/checklists/requirements.md` until all items pass (`[x]`).
2. Immediately proceed to the next phase.

---

### Phase 4: Specification Clarification (`speckit-clarify`) — *[ONLY IN `--full` MODE]*

> **Skip this phase if `--no-optionals` was passed.**

1. Read `.agents/skills/speckit-clarify/SKILL.md` and run `.specify/scripts/powershell/check-prerequisites.ps1 -Json -PathsOnly`.
2. Perform the structured ambiguity and coverage taxonomy scan on `spec.md`.
3. **Autonomous Override**:
   - Because Phase 1 (`Grill-Me`) already interviewed the user on functional requirements, do **not** ask redundant questions or low-impact/technical questions.
   - If a critical functional edge case or failure mode was genuinely missed in Phase 1, ask it one at a time using `ask_question` and integrate the answer into `spec.md`.
   - Otherwise, report that all taxonomy categories are Clear, re-validate `checklists/requirements.md`, and immediately proceed to Phase 5.

---

### Phase 5: Technical Planning (`speckit-plan`)

1. Read `.agents/skills/speckit-plan/SKILL.md` and execute:
   - Run `.specify/scripts/powershell/setup-plan.ps1 -Json` from the repo root.
   - Generate **Phase 0**: `specs/<NNN-short-name>/research.md` (resolving all technical unknowns, UI tokens/component structure, and API/schema impact by researching the codebase).
   - Generate **Phase 1**:
     - `specs/<NNN-short-name>/data-model.md`
     - `specs/<NNN-short-name>/contracts/*` (if applicable)
     - `specs/<NNN-short-name>/quickstart.md`
     - Complete `specs/<NNN-short-name>/plan.md` with Technical Context and Constitution Check gates passing.
2. **Optional Boost Audit (`--boost`, skipped in `--no-optionals`)**:
   - When `--boost` is passed, execute the 4-lens deep evaluation from `user-story-refining` (`Architecture & Data Integrity`, `Adversarial QA & Resilience`, `Security & Governance`, `Product & INVEST`) and use the `sequentialthinking` MCP tool (when available) to simulate state transitions, cold starts, concurrency, and failure recovery.
   - Record concrete architectural safeguards and risk mitigations directly in `specs/<NNN-short-name>/plan.md` (`## Boost Adversarial Audit & State Simulation`).
3. **Optional Architect Council Gate (`--council`, skipped in `--no-optionals`)**:
   - When `--council` is passed, run the tri-role Architect Council against `specs/<NNN-short-name>/plan.md`:
     ```powershell
     python "$HOME\.gemini\config\plugins\swarm-dev-core\skills\architect-council-review\scripts\council_review.py" --plan "specs/<NNN-short-name>/plan.md"
     ```
     *(or `orchestrator council --plan "specs/<NNN-short-name>/plan.md"` when `orchestrator` is installed).*
   - Handle the JSON result per `architect-council-review`:
     - Exit `0` (`consensus` / `compromise_accepted`): fold agreed refinements and non-blocking notes into `plan.md` (and `spec.md` if requirements clarified), then proceed to Phase 5.5.
     - Exit `2` (`deadlocked`): display the Council Deadlock Escalation Report verbatim to the user and **stop** so the operator can choose `--continue N` or `--proceed`.
4. Immediately proceed to Phase 5.5 *(or Phase 6/7 if `--no-visuals` was passed)*.

---

### Phase 5.5: Visual Prototyping, HTML Architecture & Single Approval Gate (Option A)

> **Skip this phase ONLY if `--no-visuals` was passed.**

Generate visual, self-contained interactive HTML deliverables grounded in the verified `spec.md`, `plan.md`, `data-model.md`, and `contracts/` before any implementation tasks or code changes begin.

1. **Load Visual Generation Instructions**:
   - Read the built-in `generative_ui` skill (`SKILL.md`) for exact HTML artifact creation, CSP, and theming rules.
   - Read this skill's companion guide: [references/html-visual-templates.md](references/html-visual-templates.md).

2. **Deliverables to Produce**:
   - **Interactive Solution Architecture (`architecture.html` — Always)**:
     - Multi-view explorer inside one self-contained HTML file:
       1. *System & Component Topology (Before vs. After toggle)* using inline SVG (clickable nodes opening a detail panel with exact repo file paths, classes/symbols, APIs, storage, and linked `FR-###` IDs).
       2. *Interactive Data & Sequence Flow* (click step cards/buttons to highlight active nodes, arrows, and payload schemas).
       3. *Resilience, Failure Modes & Constitution Gates* (cold starts, error paths, state transitions, `--boost` / `--council` mitigations if run, and PASS/CHECK badges).
   - **Interactive UI/UX Mockups (`mockups.html` — When `has_ui_changes == true`)**:
     - Interactive screen/flow prototype styled to mirror the repository's real design system (e.g., Material 3 palette/typography for Android, Tailwind/CSS tokens for Web, panel structure for TUI).
     - Interactive Screen/Flow tabs (`US1..USN`), **State switcher** (`Populated`, `Empty`, `Loading`, `Error`), **Viewport toggle** (`Mobile` vs `Desktop`/`Tablet` when responsive), clickable interactive controls illustrating state transitions, and explicit `FR-###` / `US#` traceability labels.

3. **CSP & Antigravity Rendering Constraints (Mandatory)**:
   - Never reference blocked external CDNs (no Mermaid CDN, D3 CDN, Chart.js CDN, FontAwesome, Google Fonts). The **only** external script allowed by Antigravity CSP is:
     `https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js`
   - All diagrams and icons must use **inline SVG + vanilla inline JavaScript**.
   - Use Antigravity semantic theme CSS variables (`--background`, `--content`, `--card`, `--border`, `--card-border`, `--foreground`, `--muted-foreground`, `--primary`, `--primary-foreground`, `--accent`, `--success`, `--warning`, `--error`, `--chart-1..6`) so artifacts adapt to both dark and light themes.
   - **Never declare local color fallbacks on `:root`**. For standalone browser portability when saved in `specs/<NNN-short-name>/visuals/`, include only a lightweight inline JS fallback that sets tokens on `document.documentElement.style` only if `getComputedStyle(document.documentElement).getPropertyValue('--background').trim()` is empty.

4. **Orchestration Mode (`--swarm` Opt-In vs Default)**:
   - **When `--swarm` IS passed (Native `/swarm` Mode)**:
     - Read `native_swarm/SKILL.md` and follow every coordinator invariant.
     - Initialize the swarm (`swarm{action:"title", title:"Design visuals: <NNN-short-name>"}`).
     - Spawn only the needed non-overlapping workers on `workspace:"inherit"`:
       - `@solution-architect`: owns `specs/<NNN-short-name>/visuals/architecture.html` (inputs: `spec.md`, `plan.md`, `data-model.md`, `contracts/`, `constitution.md`, `html-visual-templates.md`).
       - `@ux-mockup-designer` *(only when `has_ui_changes == true`)*: owns `specs/<NNN-short-name>/visuals/mockups.html` (inputs: `spec.md`, `plan.md`, `research.md` UI tokens, `html-visual-templates.md`).
       - `@qa-guardian` *(verifier)*: read-only verifier; audits both generated HTML files against the **QA Visual Audit Checklist** in `references/html-visual-templates.md` (`FR-###`/`US#` coverage, state coverage, CSP/zero-`:root` compliance, accurate file paths, Constitution gates) and instructs authors to fix any gap before tagging `@coordinator [done]`.
       - Include `narrator` and `monitor` in the initial `swarm{action:"add"}` batch **only if** `swarm_narrator` / `swarm_monitor` appear in your skill list.
     - Wait cleanly via `swarm_wait` + `read_board` until `@qa-guardian` signs off. Keep the swarm open or pause cleanly during the approval gate so revision requests can be routed back to `@ux-mockup-designer` / `@solution-architect`.
   - **When `--swarm` is NOT passed (Default Lightweight Mode)**:
     - For features with `has_ui_changes == true`, generate `specs/<NNN-short-name>/visuals/mockups.html` and `specs/<NNN-short-name>/visuals/architecture.html` via parallel `invoke_subagent` / `run_workflow` workers (following `swarm-orchestration` / `run-workflow`) or directly when small, then verify against the **QA Visual Audit Checklist** in `references/html-visual-templates.md`.

5. **Dual Persistence & `plan.md` Integration**:
   - Commit-tracked repo paths (created by workers or coordinator):
     - `specs/<NNN-short-name>/visuals/architecture.html` *(always)*
     - `specs/<NNN-short-name>/visuals/mockups.html` *(when `has_ui_changes == true`)*
   - Live Antigravity UI artifacts (created by the coordinator/main agent via native `write_file` with `ArtifactMetadata(UserFacing=true, RequestFeedback=true)`):
     - `<Artifact Directory Path>/<NNN-short-name>-architecture.html`
     - `<Artifact Directory Path>/<NNN-short-name>-mockups.html` *(when `has_ui_changes == true`)*
     - Follow `generative_ui` placement guidance: deliver rich multi-tab explorers (`> 450px` tall) as standalone side-pane artifacts (referenced with clickable `file://` links, no `<agent-embed>`), using `<agent-embed>` inline only for compact widgets `<= 450px`.
   - Add or update `## Visual Artifacts` in `specs/<NNN-short-name>/plan.md` linking `visuals/architecture.html` and (if present) `visuals/mockups.html`.

6. **Single Visual Approval Gate**:
   - **If `--auto-approve` IS passed**: Report the saved visual artifact links concisely and **immediately proceed** to Phase 6 (`--full`) or Phase 7 (`--no-optionals`).
   - **If `--auto-approve` is NOT passed**:
     - Present clickable `file://` links to the UserFacing HTML artifacts (plus a brief summary of screens/states and architecture highlights), and pause using `ask_question`:
       - `(Recommended) Approve mockups & architecture — proceed to tasks and implementation`
       - `Request changes to mockups and/or architecture (iterate before coding)`
     - If the user requests modifications, apply all changes to the HTML visuals (`specs/<NNN-short-name>/visuals/*.html` and `<Artifact Directory Path>/*.html`) **and synchronize accepted design/requirement changes back into `specs/<NNN-short-name>/spec.md` and `specs/<NNN-short-name>/plan.md`**, re-verify the QA Visual Audit Checklist, and ask again until approved.

---

### Phase 6: Requirements Quality Checklist (`speckit-checklist`) — *[ONLY IN `--full` MODE]*

> **Skip this phase if `--no-optionals` was passed.**

1. Read `.agents/skills/speckit-checklist/SKILL.md` and run `.specify/scripts/powershell/check-prerequisites.ps1 -Json -Template checklist-template`.
2. **Autonomous Override (No Meta-Questions & Self-Verification)**:
   - Skip interactive meta-questions; use `Depth: Standard`, `Audience: Reviewer (PR)`, `Focus: Top 2 relevance clusters`.
   - Generate `specs/<NNN-short-name>/checklists/<domain>.md` (`CHK001..CHK0NN`), including visual-to-spec consistency items whenever `specs/<NNN-short-name>/visuals/` exists.
   - **Self-Review & Gate Clearance**: Audit `spec.md`, `plan.md`, and `visuals/` against every `CHK###` item, fix any gaps, and mark each verified item `[x]`.
3. Immediately proceed to Phase 7.

---

### Phase 7: Task Breakdown (`speckit-tasks`)

1. Read `.agents/skills/speckit-tasks/SKILL.md` and execute:
   - Run `.specify/scripts/powershell/setup-tasks.ps1 -Json` from the repo root.
   - Generate `specs/<NNN-short-name>/tasks.md` organized by phase (Setup → Foundational → User Stories `[US1]..[USN]` → Polish) using `- [ ] T001 [P?] [US?] Description with file path`.
   - Include unit/integration test tasks and, when `has_ui_changes == true`, explicit UI parity checks against `specs/<NNN-short-name>/visuals/mockups.html` (e.g., `compose-preview` / screenshot tests / `browser` Playwright verification).
   - If `--swarm` is active, group `[P]` independent tasks cleanly by non-overlapping file ownership for Phase 9 share-workspace execution.
2. Immediately proceed to the next phase.

---

### Phase 8: Cross-Artifact Analysis (`speckit-analyze`) — *[ONLY IN `--full` MODE]*

> **Skip this phase if `--no-optionals` was passed.**

1. Read `.agents/skills/speckit-analyze/SKILL.md` and run `.specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks`.
2. Perform consistency, duplication, ambiguity, constitution-alignment, and coverage-gap analysis across `spec.md`, `plan.md`, `tasks.md`, `visuals/` *(if generated)*, and `.specify/memory/constitution.md`.
3. **Autonomous Override**:
   - Output the compact Specification Analysis Report and apply any `CRITICAL` or `HIGH` remediation edits automatically (without asking *"Would you like me to apply edits?"*).
4. Immediately proceed to Phase 9.

---

### Phase 9: Implementation (`speckit-implement`)

1. Read `.agents/skills/speckit-implement/SKILL.md` and run `.specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireTasks -IncludeTasks`.
2. **Autonomous Override**:
   - If any checklist items in `specs/<NNN-short-name>/checklists/` remain unchecked, resolve and check them off or auto-proceed without pausing.
3. Execute all tasks in `specs/<NNN-short-name>/tasks.md`:
   - **With `--swarm` (when 2+ independent parallelizable modules/slices exist)**:
     - Reuse the active swarm board (after killing finished design workers or transitioning roles).
     - Spawn author workers with `workspace:"share"` owning disjoint directories/modules (never let two workers edit the same file), instruct each to commit its slice cleanly in its share workspace, merge/cherry-pick each verified slice into `feat/<NNN-short-name>`, and use `@verifier` to run tests, linters, and UI checks against `visuals/mockups.html`.
   - **Default (without `--swarm`)**:
     - Implement production code and tests sequentially or via focused subagents per `plan.md`, `data-model.md`, `contracts/`, and approved `visuals/`.
   - Mark completed tasks `- [X]` in `specs/<NNN-short-name>/tasks.md`.
   - When `has_ui_changes == true`, verify rendered UI against `specs/<NNN-short-name>/visuals/mockups.html` using available platform tools (`compose-preview` for Android Jetpack Compose, `browser` / `chrome-devtools` MCP for Web UIs, or widget snapshot tests).
   - Run the project's test suite and linters until 100% green.
4. Immediately proceed to the next phase.

---

### Phase 10: Convergence Verification (`speckit-converge`) — *[ONLY IN `--full` MODE]*

> **Skip this phase if `--no-optionals` was passed.**

1. Read `.agents/skills/speckit-converge/SKILL.md` and assess the implemented codebase against `spec.md`, `plan.md`, `visuals/` *(if present)*, `tasks.md`, and `.specify/memory/constitution.md`.
2. Output the Convergence Findings summary table.
3. **Autonomous Convergence Loop (Max 2 Iterations)**:
   - If actionable findings (`missing`, `partial`, `contradicts`) are detected and appended to `tasks.md`, automatically re-run Phase 9 to finish them and re-verify.
   - Once `converged`, immediately proceed to Phase 11.

---

### Phase 11: Final Verification, Changelog & Pull Request Creation

1. **Swarm Cleanup (When `--swarm` Was Active)**:
   - Ensure all changes from any `workspace:"share"` workers are landed on `feat/<NNN-short-name>` before calling `swarm{action:"kill"}`.
   - Post a single `[done] <summary>` message with no `@` mention on the board so `monitor` goes quiet, and kill temporary workers.
2. **Local Test & Lint Gate**:
   - Run the repository's full test suite and linters (as documented in `GEMINI.md` / `AGENTS.md` / `README.md` / CI workflows) and verify 100% passing results.
3. **Changelog Update**:
   - If `CHANGELOG.md` exists in the repository root, add a concise entry under `## [Unreleased]` (Keep a Changelog format) summarizing the newly implemented feature.
4. **Git Commit**:
   - Verify the active git branch is `feat/<NNN-short-name>`.
   - Stage all implementation files, tests, `CHANGELOG.md` (if present), `.specify/memory/constitution.md`, and all artifacts under `specs/<NNN-short-name>/` (including `specs/<NNN-short-name>/visuals/*.html` when generated; do **not** blind-stage gitignored or untracked scratch files).
   - Commit with a descriptive conventional commit message (e.g., `feat(<scope>): <concise summary>`).
5. **GitHub Authentication & Push**:
   - Check `git config --get remote.origin.url`.
   - If the remote belongs to `AntaresAndBharani` (or BasketIQ/configured token script), load the GitHub token before pushing or running `gh`:
     ```powershell
     . C:\Users\rogal\workspaces\Set-GhToken-Antares.ps1
     ```
   - Push the feature branch to origin:
     ```powershell
     git push -u origin feat/<NNN-short-name>
     ```
6. **Open Pull Request**:
   - Create the Pull Request against `main` (or the repository's default branch) using `gh pr create` (use `--body-file -` with a single-quoted here-string on PowerShell to avoid escape corruption):
     - **Title**: `feat(<scope>): <feature title>`
     - **Body**: Include a structured Mission Plan summary covering:
       - Feature Overview & Spec link (`specs/<NNN-short-name>/spec.md`)
       - Architecture & Plan Highlights (`specs/<NNN-short-name>/plan.md`)
       - Visual Artifacts (`specs/<NNN-short-name>/visuals/architecture.html`, `specs/<NNN-short-name>/visuals/mockups.html` when present)
       - Completed Tasks & Verification Summary (local test & lint results; `--council` / `--boost` summary if run)
7. **Completion Gate**:
   - **Default (when `--watch-ci` is NOT passed)**: Stop immediately after `gh pr create` succeeds and report the PR URL, branch name, spec directory, visual artifact links, and verification summary to the user.
   - **When `--watch-ci` IS passed**: Monitor the PR checks (`gh pr checks --watch`) until all remote CI checks pass 100% green, then report final completion to the user.
