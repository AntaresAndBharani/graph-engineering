# Graph Engineering Constitution

## Core Principles

### I. Global Skills Single Source of Truth

Shared SDLC skills (`agy-architect-review`, `architect-council-review`, `claude-architect-review`, `e2e-sdlc`, `provision-story`, `quick-fix`, `user-story-refining`) MUST reside exclusively in `skills/` within this repository and MUST be exposed globally through real mirrored directories under `$HOME\.gemini\config\plugins\swarm-dev-core\skills` via `scripts/link-global-skills.ps1`. Shared SDLC skills MUST NEVER be copied into `.agents/skills/` or duplicated into external target project repositories; only repository-local Spec-Kit workflow skills (`speckit-*`) belong in `.agents/skills/`.

*Rationale*: Maintaining one authoritative source in `skills/` prevents silent skill drift, duplicate discovery inside `graph-engineering`, and broken helper script paths.

### II. Environment & Machine Isolation

Repository files MUST NOT contain hardcoded user home paths, machine-specific drive paths, developer usernames, secrets, or personal tokens. Plugin runtime wiring and persistent storage MUST resolve through Antigravity variables (`${PLUGIN_ROOT}`, `${PLUGIN_DATA}`) or runtime environment overrides, and global operator configs under `swarm-dev-core/config/` MUST NOT be overwritten during skill synchronization.

*Rationale*: Portable configuration enables reproducible execution across developer workstations and CI runners without credential or path leakage.

### III. Test & CI Parity

Every code, skill, or packaging change MUST preserve 100% passing checks across Python 3.11 and 3.12 (`pytest -v --tb=short`) and clean wheel/sdist builds (`python -m build`) as enforced by `.github/workflows/ci.yml`. Self-contained UI assets packaged inside Python modules MUST be committed or deterministically reproducible so Python-only CI environments build and test cleanly without requiring live network downloads at runtime.

*Rationale*: CI parity guarantees that `graph-orchestrator` and bundled MCP servers remain installable and verifiable in automated pipelines.

### IV. MCP Apps Security, CSP & State Resilience

All Antigravity MCP Apps MUST conform to SEP-1865 and Antigravity's MCP Apps host contract: serve one self-contained HTML bundle (`text/html;profile=mcp-app`) under 10 MiB; enforce `default-src 'none'` compliance without unapproved external CDNs or network `fetch`; persist durable state eagerly and atomically server-side under `${PLUGIN_DATA}` rather than relying on ephemeral iframe `localStorage` or `IndexedDB`; keep `CallToolResult` payloads well below 1 MiB; bound concurrent `callServerTool` calls (`<= 4` in flight); support empty `{}` arguments on entrypoint tools; and gate conversation/host actions (`sendMessage`, `updateModelContext`, `toggle-aux-pane`) on `app.getHostCapabilities()`.

*Rationale*: Isolated iframe origins and absent teardown notifications make server-side atomic persistence, strict CSP compliance, and capability checks mandatory for reliability and security.

### V. Non-Blocking Subprocess & Graceful Degradation

External CLI invocations (`git`, `gh`, `agy`, `claude`) MUST execute without shell interpolation (`shell=False`), with explicit working directories, bounded timeouts, `stdin=DEVNULL`, and Windows `CREATE_NO_WINDOW` flags. Expensive external lookups (`gh pr`) MUST use short TTL caching and degrade gracefully when offline, unauthenticated, or lacking a remote repository. Optional live telemetry hooks invoked by skills (such as `/e2e-sdlc`) MUST fail silently and non-blockingly if the MCP server is disabled or unreachable.

*Rationale*: Local orchestration tools run in heterogeneous developer environments where external CLIs or network access may be unavailable at any moment.

## Technology & Packaging Constraints

- **Runtime & Packaging**: Python `>=3.11` managed via `pyproject.toml` (`hatchling`), exposing `orchestrator` and `sdlc_mcp` packages alongside optional React/TypeScript (`@modelcontextprotocol/ext-apps` + Vite `vite-plugin-singlefile`) frontend source compiled into `sdlc_mcp/assets/app.html`.
- **State Integrity**: Persistent JSON/SQLite stores MUST validate schemas via Pydantic v2, normalize and canonicalize user-supplied filesystem paths, and execute writes atomically (`temp file + fsync + replace`) with concurrency safety.
- **UI & Theme Adaptation**: Embedded UI bundles MUST subscribe to host theme variables (`applyDocumentTheme`, `applyHostStyleVariables`, `onhostcontextchanged`) and provide clean light/dark fallback styling without overriding host tokens.

## Development Workflow & Quality Gates

- Features follow the Spec-Kit lifecycle (`constitution` -> `specify` -> `clarify` -> `plan` -> `Phase 5.5 visuals` -> `checklist` -> `tasks` -> `analyze` -> `implement` -> `converge` -> `PR`), executing on dedicated `feat/<NNN-short-name>` branches off `main`.
- Pre-implementation visual architecture (`architecture.html`) and interactive UI mockups (`mockups.html` when `has_ui_changes == true`) MUST satisfy the CSP, token, and traceability checklist prior to task execution.
- Completed features MUST update `CHANGELOG.md` under `## [Unreleased]` and pass full local test and build verification prior to Pull Request creation.

## Governance

This Constitution supersedes ad-hoc conventions for all Spec-Kit features within `graph-engineering`. Amendments MUST be documented in `.specify/memory/constitution.md` with semantic versioning:
- **MAJOR**: Breaking removals or incompatible redefinitions of governance principles.
- **MINOR**: Addition of new principles, architectural constraints, or material expansions.
- **PATCH**: Clarifications, typo fixes, or non-semantic wording refinements.

All plans (`plan.md`), specifications (`spec.md`), and Pull Requests MUST verify compliance against these principles, explicitly documenting and justifying any unavoidable deviation.

**Version**: 1.0.0 | **Ratified**: 2026-12-05 | **Last Amended**: 2026-12-05
