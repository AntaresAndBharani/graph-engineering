# Quickstart & Validation Guide: `e2e-sdlc` MCP App

**Feature**: `001-e2e-sdlc-mcp-app` | **Date**: 2026-12-05

---

## Prerequisites

- Python `>=3.11` with `graph-engineering` virtual environment (`.venv`)
- Node.js `>=20` and `npm` (only needed when editing/rebuilding frontend UI source)
- Git (`git`) on `PATH`; GitHub CLI (`gh`) optional for PR/CI status

---

## 1. Build Frontend UI Single-File Bundle (UI Authors)

```powershell
cd mcp-apps\e2e-sdlc-ui
npm install
npm test
npm run build
```

Expected outcome:
- Vitest UI logic & component tests pass.
- Vite + `vite-plugin-singlefile` produces self-contained `sdlc_mcp/assets/app.html` (`< 500 KiB`, zero external CDN `<script>`/`<link>` tags).

---

## 2. Install & Run Python Tests & Build Parity

```powershell
# From graph-engineering root
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\pytest.exe -v --tb=short
.\.venv\Scripts\python.exe -m build
```

Expected outcome:
- All existing `tests/` plus new `sdlc_mcp` unit/contract tests pass 100%.
- `python -m build` produces clean wheel & sdist including `sdlc_mcp/assets/app.html`.

---

## 3. Sync into Global `swarm-dev-core` Plugin

```powershell
powershell -File .\scripts\link-global-skills.ps1
```

Expected outcome:
- Mirrors `skills/e2e-sdlc` (including updated optional live-telemetry hooks) and other shared skills into `$HOME\.gemini\config\plugins\swarm-dev-core\skills\`.
- Writes `$HOME\.gemini\config\plugins\swarm-dev-core\mcp_config.json` and launcher script using `${PLUGIN_ROOT}` and `${PLUGIN_DATA}` without modifying existing `config/architect-council-review.json` or `config/developer.json`.

---

## 4. Fast UI Development Iteration (Optional)

Set `SDLC_MCP_APP_HTML` in your plugin/env configuration to point directly to `mcp-apps/e2e-sdlc-ui/dist/index.html`, then rebuild UI (`npm run build`) and reopen the view in Antigravity—no Python reinstall required.

To ask a running Antigravity instance to restart just the plugin MCP server after Python edits:
```bash
curl -sf -H "Content-Type: application/json" \
  -H "x-codeium-csrf-token: ${ANTIGRAVITY_CSRF_TOKEN}" \
  -d '{"serverName": "swarm-dev-core_e2e_sdlc"}' \
  "http://${ANTIGRAVITY_LS_ADDRESS:-localhost:5387}/exa.language_server_pb.LanguageServerService/RefreshMcpServers"
```

---

## 5. End-to-End Verification Scenarios

1. **Empty Entrypoint Smoke Test**: Call `open_sdlc_cockpit({})` -> returns valid `CockpitSnapshot` with `view_hint="cockpit"`, 13 milestone slots (`0`..`11` including `5.5`), and non-empty summary `content`.
2. **Flag Conflict Normalization**: Call `app_build_command` with `mode="no_optionals", boost=True, council=True` -> returns `normalized_config.boost == False`, `normalized_config.council == False`, and command string omitting `--boost` / `--council`.
3. **Hybrid Inference + Telemetry**: Call `report_sdlc_phase` for `phase="5", status="in_progress", note="Council review"` -> subsequent `app_get_snapshot` reports Phase `5` as `in_progress` with `source="telemetry"` and preserves deterministic artifact/task metrics.
4. **Offline / Missing `gh` Degradation**: Simulate missing `gh` binary -> `pr.state == "unavailable"`, local phase inference and preset persistence still succeed in `< 1s`.
