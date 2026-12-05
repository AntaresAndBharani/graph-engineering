# Phase 0 Research: Interactive e2e-sdlc Process Manager MCP App

**Feature**: `001-e2e-sdlc-mcp-app` | **Date**: 2026-12-05 | **Plan**: [plan.md](plan.md)

---

## 1. Python MCP Server SDK (`mcp>=2.3.0`) & Antigravity MCP Apps Wire Format

- **Decision**: Use `mcp` v2 (`>=2.3.0`) with `from mcp.server.mcpserver import MCPServer` and `from mcp.server.apps import Apps` alongside Pydantic v2 (`>=2.6.0`, already in `graph-engineering` dependencies).
- **Rationale**:
  - `mcp>=2.3.0` natively implements the MCP Apps extension (`io.modelcontextprotocol/ui`), enforcing `ui://` resource URI validation, `text/html;profile=mcp-app` MIME type, and `structured_content` / `output_schema` generation automatically from Pydantic `BaseModel` return types (or explicit `CallToolResult` when custom concise `content` text + structured JSON are needed).
  - For UI-bound tools (`open_sdlc_cockpit`, `show_sdlc_launcher`, `show_sdlc_status`), `@apps.tool(resource_uri="ui://e2e-sdlc/app.html", meta=...)` sets `_meta.ui.resourceUri` and merges Antigravity entrypoint metadata (`"com.google.antigravity/ui": {"entrypoints": [{"type": "aux_pane", ...}, {"type": "global", ...}]}`) without conflicting with `Apps` ownership of `_meta["ui"]`. Adding `meta={"ui/resourceUri": "ui://e2e-sdlc/app.html"}` only if needed on legacy surfaces is avoided because `Apps.tool` reserves `_meta["ui"]` and Antigravity prefers `_meta.ui.resourceUri`.
  - For app-only backend tools (`app_get_snapshot`, `app_select_repo`, `app_save_preset`, `app_delete_preset`, `app_build_command`, `app_record_launch`, `app_clear_stale_telemetry`), decorate with `@mcp.tool(meta={"ui": {"visibility": ["app"]}})` so they remain hidden from the LLM while callable from the iframe via `app.callServerTool()` and do not trigger iframe rendering on background polls.
  - Because `report_sdlc_phase` is invoked by the LLM agent (not the UI), decorate it with `@mcp.tool(meta={"ui": {"visibility": ["model"]}})` (or omit `visibility` if debugging from app). Defaulting to `["model"]` keeps the UI clean while enabling bidirectional telemetry updates.
- **Alternatives Considered**:
  - Pinning `mcp<2` (`FastMCP`): rejected because `FastMCP` was superseded in `mcp 2.x`, lacks built-in `Apps` extension negotiation (`io.modelcontextprotocol/ui`), and does not validate `ui://` resources at startup.
  - Node.js TypeScript MCP server (`@modelcontextprotocol/sdk`): rejected per user stack selection (`Python MCP Server + React & TypeScript UI`) and because `graph-engineering` is natively Python (`pyproject.toml` + `pytest` + `pydantic`).

---

## 2. Frontend UI Runtime & Single-File CSP Bundling

- **Decision**: Build the frontend under `mcp-apps/e2e-sdlc-ui/` using React 19 + TypeScript + `@modelcontextprotocol/ext-apps` (`2.0.4`, importing `useApp` and `useHostStyles` from `@modelcontextprotocol/ext-apps/react`, plus `App`, `applyDocumentTheme`, `applyHostStyleVariables`) bundled with Vite + `vite-plugin-singlefile` (`2.3.4`) into a single self-contained HTML artifact committed at `sdlc_mcp/assets/app.html`.
- **Rationale**:
  - Antigravity enforces default CSP `default-src 'none'` on `ui://` iframes, blocking external script/style/font/network tags. `vite-plugin-singlefile` inlines all JS, CSS, and SVG icons into one HTML file (`< 400 KiB`, well below the 10 MiB limit) requiring zero network access at runtime.
  - Pre-building and committing `sdlc_mcp/assets/app.html` satisfies Constitution Principle III (Test & CI Parity): Python CI (`pytest` + `python -m build`) requires zero Node toolchain in Python-only build containers, while `package.json` + Vitest verify frontend logic cleanly during UI development.
  - Supporting `SDLC_MCP_APP_HTML` environment variable override lets developers point the Python MCP server at a freshly built `dist/index.html` and reload the view immediately without reinstalling the plugin.
- **Alternatives Considered**:
  - Hand-written `window.parent.postMessage` JSON-RPC bridge: rejected per `mcp-app-development` skill guidelines because the official SDK handles `ui/initialize`, protocol versioning, `ping`, auto-resize, `onhostcontextchanged`, and `ontoolresult` reliably.
  - Building `app.html` dynamically at Python wheel build time: rejected because `hatchling` in `.github/workflows/ci.yml` runs in a pure Python environment without Node.js.

---

## 3. Antigravity Multi-Surface Capability Gating & Lifecycle

- **Decision**: Serve one shared single-file bundle (`ui://e2e-sdlc/app.html`) that adapts its layout and visible actions based on two signals:
  1. `structuredContent.view_hint` (`"cockpit"` | `"launcher"` | `"inline-launcher"` | `"inline-status"`) + container width (`global` wide vs `aux_pane` compact vs `inline` card).
  2. `app.getHostCapabilities()` runtime checks:
     - `caps?.message`: enables **Run in This Chat** (`app.sendMessage`) and **Run in Background** (`app.sendMessage` with `_meta: {"com.google.antigravity/message": {"target": "new"}}`). When absent (e.g., `global` left-sidebar page), hides chat-dispatch buttons and emphasizes **Copy Command** + informational notice.
     - `caps?.openLinks`: enables clicking the PR link (`app.openLink({url})`).
     - `com.google.antigravity/toggle-aux-pane`: invoked via `app.request({method: "com.google.antigravity/toggle-aux-pane", params: {tabType: "fileView", uri: artifact.file_uri}}, schema)` when clicking any Spec-Kit artifact; catches `-32601` or `result.isError === true` (e.g., on `global` surface) and surfaces a non-crashing copyable path fallback.
- **Rationale**: Antigravity omits `message` and `updateModelContext` on `global` views and does not send `ui/resource-teardown` before removing/reloading views. Therefore every state mutation (selecting repo, saving/deleting presets, recording launches, dismissing stale telemetry) persists eagerly via `app.callServerTool()` immediately upon user action.
- **Alternatives Considered**:
  - Separate `ui://` HTML files per surface (`cockpit.html`, `inline.html`, `global.html`): rejected because it multiplies bundle footprint 3x–4x, risks component drift, and breaks unified tab switching between Launcher and Cockpit inside the Side Pane.

---

## 4. Hybrid Phase Inference + Live Telemetry & Persistence

- **Decision**: Store durable state as atomic JSON (`${PLUGIN_DATA}/state.json`, fallback `~/.config/swarm-dev-core/e2e-sdlc/state.json` when `PLUGIN_DATA` is unset or literal `${PLUGIN_DATA}`) using Pydantic v2 validation + intra-process `threading.RLock` + cross-process sidecar file lock (`state.json.lock` via `msvcrt.locking` on Windows / `fcntl.flock` on POSIX) + disk re-read under lock + `state.json.bak` + `tempfile.NamedTemporaryFile(..., dir=parent)` + `os.fsync()` + retry-backed `os.replace()`.
- **Rationale**:
  - Multiple Antigravity windows/sessions spawn separate stdio `sdlc_mcp` processes against the same store; cross-process locking + disk re-read under lock prevents silent lost updates on presets, launches, and telemetry.
  - File-based atomic JSON requires zero schema migration scripts, works cleanly alongside `graph-orchestrator`'s unrelated `state.db`, and bounds payload size (`<= 10` recent repos, `<= 25` presets with `prompt_text <= 1500` chars, `<= 20` runs, `<= 25` launches).
  - Hybrid resolution merges deterministic filesystem signals (`specs/<NNN>/`, `.specify/`, `tasks.md` checkboxes `[x]`/`[ ]`, `git`, `gh`) with active non-dismissed telemetry (`waiting_approval` never converted to `stale`; `feature_dir == ""` scoped strictly to Phases `0..2`).
- **Alternatives Considered**:
  - Sharing `orchestrator/state.db` SQLite: rejected to preserve repository/control-plane isolation (`graph-orchestrator` daemon locks and `tests/test_db.py` should remain completely independent from the MCP plugin).

---

## 5. Subprocess Isolation (`git` / `gh`) & Portable Plugin Packaging

- **Decision**:
  - Run all `git` and `gh` invocations off the async event loop (`anyio.to_thread.run_sync`) via `subprocess.run(..., shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=...)` with `getattr(subprocess, "CREATE_NO_WINDOW", 0)` on Windows, 3-second timeout for local `git`, 6-second timeout for `gh pr view` / `gh pr checks`, and a 20-second in-memory TTL cache keyed by `(canonical_repo_path, branch)`. Entrypoints and `app_get_snapshot(refresh_pr=False)` **never** invoke `gh` synchronously on cold/expired cache—returning `pr.state="pending"` immediately (`< 1s`) while the UI follow-up poll issues `refresh_pr=True`.
  - Package inside `swarm-dev-core` via `scripts/link-global-skills.ps1` + cross-platform Python helper `sdlc_mcp/plugin_sync.py`: mirror `sdlc_mcp/` into `$PluginRoot/sdlc_mcp/`, preserve `-PluginSkillsDir` and existing `config/*.json`, and non-destructively merge ONLY the `"e2e_sdlc"` server entry into `$PluginRoot/mcp_config.json` launching via `"uv"` (`uv run --no-project --with mcp>=2.3.0 --with pydantic>=2.6.0 python -m sdlc_mcp --data-dir ${PLUGIN_DATA}`, `PYTHONPATH=${PLUGIN_ROOT}`). Also isolate `mcp>=2.3.0` under `[project.optional-dependencies]` (`mcp` + `dev`) in `pyproject.toml`.
- **Rationale**: Non-blocking PR cache misses keep initial render under 1 second (`SC-002`), `uv` + `${PLUGIN_ROOT}`/`${PLUGIN_DATA}` avoids environment-specific absolute paths while guaranteeing `mcp>=2.3.0` availability, and extracting config merging into `sdlc_mcp/plugin_sync.py` enables full CI testing on both Ubuntu and Windows.
- **Alternatives Considered**:
  - Calling `gh` synchronously on cold cache or every poll: rejected because a slow/offline `6s` `gh` call violates `SC-002` (`< 1s` initial render).
  - Hardcoding a venv path inside `mcp_config.json`: rejected by Constitution Principle II (`Environment & Machine Isolation`).
