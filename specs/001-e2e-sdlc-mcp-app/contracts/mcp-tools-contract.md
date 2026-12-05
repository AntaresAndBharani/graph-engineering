# MCP Interface Contract: `e2e-sdlc` Process Manager

**Feature**: `001-e2e-sdlc-mcp-app` | **Version**: `1.0.0` | **Spec**: [spec.md](../spec.md)

---

## 1. UI Resource Registration

| Property | Value |
|---|---|
| **URI** | `ui://e2e-sdlc/app.html` |
| **MIME Type** | `text/html;profile=mcp-app` |
| **Meta** | `{"ui": {"prefersBorder": false}}` |
| **CSP Domains** | None requested (default strict `default-src 'none'`; zero external scripts/styles/network domains) |
| **Max Size** | `< 10 MiB` (target bundled size `< 500 KiB`) |
| **Resolution Order** | 1. `SDLC_MCP_APP_HTML` env var path (if set and readable file)<br>2. Packaged `sdlc_mcp/assets/app.html` |

---

## 2. Tool Inventory & Visibility Matrix

| Tool Name | Visibility | Entrypoints | Purpose |
|---|---|---|---|
| `open_sdlc_cockpit` | `["model", "app"]` | `aux_pane`, `global` | Open/update main Cockpit & Launcher pane (`view_hint="cockpit"`) |
| `show_sdlc_launcher` | `["model", "app"]` | — (inline/panel) | Render compact inline or full Launcher view (`view_hint="inline-launcher"\|"launcher"`) |
| `show_sdlc_status` | `["model", "app"]` | — (inline) | Render compact inline 13-milestone status card (`view_hint="inline-status"`) |
| `report_sdlc_phase` | `["model"]` | — | Agent pushes live phase transition & note into telemetry store |
| `app_get_snapshot` | `["app"]` | — | Fetch current `CockpitSnapshot` (used for polling / refresh) |
| `app_select_repo` | `["app"]` | — | Switch & persist active repository path (+ optional feature filter) |
| `app_save_preset` | `["app"]` | — | Create/update named `LauncherPreset` (cap 25) |
| `app_delete_preset` | `["app"]` | — | Remove named `LauncherPreset` |
| `app_build_command` | `["app"]` | — | Validate/normalize flags, check prompt file, render command string |
| `app_record_launch` | `["app"]` | — | Record dispatched or copied command in `recent_launches` |
| `app_clear_stale_telemetry` | `["app"]` | — | Dismiss stale/old telemetry run without modifying repo files |

---

## 3. Tool Metadata & Signatures

### 3.1 UI-Bound Entrypoint Tools

#### `open_sdlc_cockpit`
- **`_meta`**:
  ```json
  {
    "ui": {
      "resourceUri": "ui://e2e-sdlc/app.html"
    },
    "com.google.antigravity/ui": {
      "entrypoints": [
        { "type": "aux_pane", "title": "e2e-sdlc" },
        { "type": "global", "title": "e2e-sdlc" }
      ]
    }
  }
  ```
- **Inputs** *(all optional — entrypoint launches invoke with `{}`)*:
  - `repo_path: str | None = None` — If omitted, uses `active_repo` from store (or auto-detects `cwd` **only** when `cwd` contains `.specify/` or `.git/` and is not under `.gemini/config/plugins/`, else returns onboarding state).
  - `feature_dir: str | None = None` — Optional override feature directory (e.g., `specs/001-e2e-sdlc-mcp-app`).
- **Response**:
  - `content`: Concise 1–3 line human-readable status summary for the LLM / text-only clients (never `[Rendered UI]`).
  - `structuredContent`: `CockpitSnapshot` with `view_hint = "cockpit"` (`< 64 KiB` maximum budget).
  - **Non-Blocking Cold/Expired PR Guarantee**: Never invokes `gh` synchronously during cold start or expired cache; returns cached PR state if fresh (`<= 20s`) or `pr.state = "pending"` (`status_reason = "Refreshing PR status..."`) immediately in `< 1s` so the UI triggers an off-critical-path `app_get_snapshot(refresh_pr=True)` poll.

#### `show_sdlc_launcher`
- **`_meta`**: `{"ui": {"resourceUri": "ui://e2e-sdlc/app.html"}}`
- **Inputs** *(all optional)*:
  - `repo_path: str | None = None`
  - `preset_name: str | None = None` — Case-insensitive match against stored presets; populates `CockpitSnapshot.initial_preset_id` when found (`None` otherwise).
  - `compact: bool = True`
- **Response**:
  - `content`: Summary of repository readiness, resolved preset (if any), and available flags.
  - `structuredContent`: `CockpitSnapshot` with `view_hint = "inline-launcher"` if `compact` else `"launcher"`, carrying `initial_preset_id`. Returns `< 1s` without synchronous `gh` blocking.

#### `show_sdlc_status`
- **`_meta`**: `{"ui": {"resourceUri": "ui://e2e-sdlc/app.html"}}`
- **Inputs** *(all optional)*:
  - `repo_path: str | None = None`
  - `feature_dir: str | None = None`
- **Response**:
  - `content`: Summary of active feature, current phase, task completion (`X/Y`), and PR status.
  - `structuredContent`: `CockpitSnapshot` with `view_hint = "inline-status"`. Returns `< 1s` without synchronous `gh` blocking.

---

### 3.2 Agent Telemetry Tool

#### `report_sdlc_phase`
- **`_meta`**: `{"ui": {"visibility": ["model"]}}`
- **Inputs**:
  - `repo_path: str` — Target repository path (validated as existing directory).
  - `phase: Literal["0","1","2","3","4","5","5.5","6","7","8","9","10","11"]`
  - `status: Literal["idle","in_progress","waiting_approval","completed","failed","skipped"]`
  - `run_id: str | None = None` — If omitted on Phase 0, generates deterministic/unique ID; subsequent calls reuse or update latest matching active run for `(repo_path, feature_dir)`.
  - `feature_dir: str | None = None` — Relative feature folder (e.g., `specs/001-e2e-sdlc-mcp-app`).
  - `flags: list[str] | None = None` — Normalized list of active CLI flags (`--full`, `--swarm`, etc.).
  - `note: str = ""` — Short progress note (`<= 500` chars).
- **RunStatus Transition Rules**:
  - `status == "failed"` -> `run.status = "failed"`
  - `status == "waiting_approval"` -> `run.status = "waiting_approval"`
  - `phase == "11" and status == "completed"` -> `run.status = "completed"`
  - Otherwise -> `run.status = "running"`
- **Output (`ReportPhaseResult`)**:
  - `{ok, error_code, error_message, run_id, run_status, repo_path, feature_dir, phase, status, heartbeat_at}`.

---

### 3.3 App-Only Tools (`_meta: {"ui": {"visibility": ["app"]}}`)

All `app_*` tools return structured Pydantic models sharing the uniform `{ok, error_code, error_message}` envelope (domain errors return `ok=false` with explicit `error_code` rather than throwing MCP `isError=true`):

#### `app_get_snapshot`
- **Inputs**: `repo_path: str | None = None`, `feature_dir: str | None = None`, `view_hint: str = "cockpit"`, `refresh_pr: bool = False`.
- **Behavior**: Returns `CockpitSnapshot` (`< 64 KiB`). When `refresh_pr=False`, returns cached PR data if valid (`<= 20s` TTL) or `pr.state="pending"` immediately without calling `gh`. When `refresh_pr=True`, runs `git`/`gh` off the event loop via `anyio.to_thread.run_sync` with strict timeouts and updates the 20s cache. Never writes invalid `repo_path` into persisted `active_repo`.

#### `app_select_repo`
- **Inputs**: `repo_path: str`, `feature_dir: str | None = None`.
- **Output (`SelectRepoResult`)**: `{ok, error_code, error_message, snapshot: CockpitSnapshot}`.
- **Validation**: Rejects empty, non-existent, or non-directory paths with `ok=false`, `error_code="invalid_repo_path"`, `snapshot.repo_valid=false`, and `snapshot.repo_error` without overwriting the previous `active_repo`. When valid, acquires cross-process `state.json.lock`, re-reads state, updates `active_repo`, promotes in `recent_repos` (cap 10), and returns `ok=true`.

#### `app_save_preset`
- **Inputs**: `name: str`, `config: LauncherConfig`, `preset_id: str | None = None`.
- **Output (`SavePresetResult`)**: `{ok, error_code, error_message, preset: LauncherPreset | None, presets: list[LauncherPreset]}`.
- **Validation**: Trims `name` (empty returns `error_code="preset_name_empty"`), applies flag normalization (`no_optionals` clears `boost` & `council`), rejects rename onto another preset's case-insensitive name with `error_code="preset_name_conflict"`, rejects a 26th distinct preset with `error_code="max_presets_reached"`. Persists atomically under `state.json.lock`.

#### `app_delete_preset`
- **Inputs**: `preset_id: str`.
- **Output (`DeletePresetResult`)**: `{ok, error_code, error_message, deleted: bool, deleted_id: str, presets: list[LauncherPreset]}`.
- **Validation**: Removes matching preset atomically under `state.json.lock` (returns `ok=true, deleted=false` if already absent).

#### `app_build_command`
- **Inputs**: `config: LauncherConfig`, `repo_path: str | None = None`.
- **Output (`CommandBuildResult`)**:
  - `ok: bool`, `error_code: ErrorCode | None`, `error_message: str | None`
  - `command: str` — Canonical `/e2e-sdlc ...` command string with safely escaped inline `--prompt "..."` or quoted `--prompt <path>`.
  - `normalized_config: LauncherConfig` — After enforcing `--no-optionals` -> `!boost & !council`.
  - `warnings: list[str]` — E.g., `"--auto-approve has no effect when --no-visuals skips Phase 5.5."`, `"--prompt is empty (recommended to describe feature or point to a prompt file)."`, `"Prompt file outside active repository is not verified for existence."`.
  - `prompt_file_exists: bool | None` — Checked safely when `prompt_mode == "file"` and `repo_path` is valid: rejects NUL/control characters, requires relative paths to resolve strictly inside canonical `repo_path` (`is_relative_to`), and returns `None` (with warning) for unverified paths outside the workspace instead of probing arbitrary host files.
  - `spec_kit_initialized: bool`

#### `app_record_launch`
- **Inputs**: `repo_path: str | None`, `command: str`, `target: Literal["current", "new_background", "copied"]`.
- **Output (`RecordLaunchResult`)**: `{ok, error_code, error_message, launch: LaunchRecord | None, recent_launches: list[LaunchRecord]}`.
- **Behavior**: Appends `LaunchRecord` to `recent_launches` (capped at 25) under `state.json.lock`, persists atomically.

#### `app_clear_stale_telemetry`
- **Inputs**: `repo_path: str | None = None`, `run_id: str | None = None`.
- **Output (`ClearTelemetryResult`)**: `{ok, error_code, error_message, cleared_count: int, snapshot: CockpitSnapshot}`.
- **Behavior**: Marks matching active/paused/stale telemetry runs `dismissed = True` under `state.json.lock`, persists atomically, and returns updated `CockpitSnapshot`.

---

## 4. App-Side Host Calls Contract

1. **Capabilities Check**: Always read `app.getHostCapabilities()` on connect and before rendering interactive actions:
   - `sendMessage`: Available only when `caps?.message` is truthy **and** `.specify/` is initialized (`spec_kit.initialized == true`).
     - **Run in This Chat**: `await app.sendMessage({ role: "user", content: [{ type: "text", text: command }] })`
     - **Run in Background** *(gated separately from Run in This Chat)*: `await app.sendMessage({ role: "user", content: [{ type: "text", text: command }], _meta: { "com.google.antigravity/message": { target: "new" } } })`. If a host rejects the background `_meta` target, UI catches the rejection, disables/marks the background button unavailable for the session with a clear toast, and keeps **Run in This Chat** + **Copy Command** operational.
   - `openLinks`: Available when `caps?.openLinks` is truthy (`await app.openLink({ url: pr.url })`).
   - `toggle-aux-pane`: Invoked on artifact click via:
     ```ts
     const res = await app.request(
       {
         method: "com.google.antigravity/toggle-aux-pane",
         params: { tabType: "fileView", uri: artifact.file_uri },
       },
       z.object({ isError: z.boolean().optional() }).passthrough(),
     );
     ```
     Handles both RPC `-32601` (unsupported host) and `{ isError: true }` (global view has no side pane) by showing a clean toast with copyable file path.
2. **Polling Guard & Cold-Start PR Hydration**: UI maintains a single `inFlightRef` lock so at most **1** `app_get_snapshot` call is active at any time (`<= 4` limit). Whenever an initial snapshot arrives with `pr.state === "pending"`, the UI triggers one immediate off-critical-path `app_get_snapshot(refresh_pr=True)` call once idle; thereafter it polls every `3000ms` while `telemetry?.status === "running"` or `"waiting_approval"`, and backs off to manual refresh or `15000ms` when idle (respecting `document.visibilityState === "visible"`).

---

## 5. Golden Command Escaping & Normalization Vectors

Both backend `sdlc_mcp/command_builder.py` and frontend `mcp-apps/e2e-sdlc-ui/src/lib/command.ts` MUST produce byte-identical strings for these canonical test vectors (shared JSON fixture `specs/001-e2e-sdlc-mcp-app/contracts/command-vectors.json` or embedded unit assertions):

1. **Standard full flags + simple inline prompt**:
   - Input: `mode="full", swarm=true, council=true, boost=true, watch_ci=true, prompt_mode="inline", prompt_text="Build MCP App"`
   - Output: `/e2e-sdlc --full --swarm --council --boost --watch-ci --prompt "Build MCP App"`
2. **Mode conflict (`--no-optionals` strips `--boost` & `--council`)**:
   - Input: `mode="no_optionals", swarm=true, council=true, boost=true, auto_approve=true, prompt_mode="inline", prompt_text="Fast fix"`
   - Output: `/e2e-sdlc --no-optionals --swarm --auto-approve --prompt "Fast fix"`
3. **Inline prompt with double quotes, backticks, backslashes, and newlines**:
   - Input: `mode="full", prompt_mode="inline", prompt_text='Add "MCP"\nUse \`uv\` & C:\\repo'`
   - Rule: Collapse `\r\n`/`\n` -> single space, escape `\` -> `\\`, `"` -> `\"`, `` ` `` -> `` \` `` inside double quotes.
   - Output: `/e2e-sdlc --full --prompt "Add \"MCP\" Use \`uv\` & C:\\repo"`
4. **Prompt file path containing spaces**:
   - Input: `mode="full", no_visuals=true, prompt_mode="file", prompt_file="docs/my prompt spec.md"`
   - Output: `/e2e-sdlc --full --no-visuals --prompt "docs/my prompt spec.md"`
   *(paths without whitespace or quotes omit outer quotes: `--prompt docs/spec.md`)*.
