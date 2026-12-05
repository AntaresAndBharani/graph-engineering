"""MCPServer/Apps contract, tool metadata, payload budget, and packaged bundle tests."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from sdlc_mcp.git_gh import GitGhInspector
from sdlc_mcp.models import CockpitSnapshot, LauncherConfig, MAX_PRESETS, MAX_RECENT_LAUNCHES, MAX_RECENT_REPOS, MAX_SNAPSHOT_BYTES
from sdlc_mcp.server import APP_HTML_ENV_VAR, PACKAGED_APP_HTML_PATH, UI_RESOURCE_URI, create_server
from sdlc_mcp.service import SdlcManagerService
from sdlc_mcp.store import JsonStateStore


def test_sdlc_mcp_init_does_not_eagerly_import_mcp() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    env = dict(os.environ)
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{repo_root}{os.pathsep}{existing_pp}" if existing_pp else str(repo_root)

    proc = subprocess.run(
        [sys.executable, "-c", "import sys, sdlc_mcp; assert 'mcp' not in sys.modules"],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 0, proc.stderr


@pytest.mark.asyncio
async def test_mcp_server_registers_all_11_tools_visibilities_and_ui_resource(tmp_path: Path) -> None:
    server = create_server(data_dir=tmp_path / "data")
    tools = await server.list_tools()
    by_name = {tool.name: tool for tool in tools}

    expected_names = {
        "open_sdlc_cockpit",
        "show_sdlc_launcher",
        "show_sdlc_status",
        "report_sdlc_phase",
        "app_get_snapshot",
        "app_select_repo",
        "app_save_preset",
        "app_delete_preset",
        "app_build_command",
        "app_record_launch",
        "app_clear_stale_telemetry",
    }
    assert set(by_name.keys()) == expected_names

    cockpit_meta = by_name["open_sdlc_cockpit"].meta
    assert cockpit_meta is not None
    assert cockpit_meta["ui"]["resourceUri"] == UI_RESOURCE_URI
    assert cockpit_meta["ui"]["visibility"] == ["model", "app"]
    assert cockpit_meta["com.google.antigravity/ui"] == {
        "entrypoints": [
            {"type": "aux_pane", "title": "e2e-sdlc"},
            {"type": "global", "title": "e2e-sdlc"},
        ]
    }

    for inline_tool in ("show_sdlc_launcher", "show_sdlc_status"):
        meta = by_name[inline_tool].meta
        assert meta is not None
        assert meta["ui"]["resourceUri"] == UI_RESOURCE_URI
        assert meta["ui"]["visibility"] == ["model", "app"]

    report_meta = by_name["report_sdlc_phase"].meta
    assert report_meta is not None
    assert report_meta["ui"] == {"visibility": ["model"]}

    for app_tool in (
        "app_get_snapshot",
        "app_select_repo",
        "app_save_preset",
        "app_delete_preset",
        "app_build_command",
        "app_record_launch",
        "app_clear_stale_telemetry",
    ):
        meta = by_name[app_tool].meta
        assert meta is not None
        assert meta["ui"] == {"visibility": ["app"]}

    resources = await server.list_resources()
    assert len(resources) == 1
    res = resources[0]
    assert str(res.uri) == UI_RESOURCE_URI
    assert res.mime_type == "text/html;profile=mcp-app"
    assert res.meta == {"ui": {"prefersBorder": False}}


@pytest.mark.asyncio
async def test_ui_resource_respects_sdlc_mcp_app_html_override_dynamically(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    html_a = tmp_path / "a.html"
    html_b = tmp_path / "b.html"
    html_a.write_text("<html><body>Version A</body></html>", encoding="utf-8")
    html_b.write_text("<html><body>Version B</body></html>", encoding="utf-8")

    server = create_server(data_dir=tmp_path / "data")

    monkeypatch.setenv(APP_HTML_ENV_VAR, str(html_a))
    contents_a = list(await server.read_resource(UI_RESOURCE_URI))
    assert contents_a[0].content == "<html><body>Version A</body></html>"
    assert contents_a[0].mime_type == "text/html;profile=mcp-app"

    monkeypatch.setenv(APP_HTML_ENV_VAR, str(html_b))
    contents_b = list(await server.read_resource(UI_RESOURCE_URI))
    assert contents_b[0].content == "<html><body>Version B</body></html>"


@pytest.mark.asyncio
async def test_empty_entrypoints_preset_resolution_and_non_blocking_stalled_gh(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo = tmp_path / "demo-repo"
    (repo / ".specify").mkdir(parents=True)

    def fake_run(args: list[str], **_kwargs) -> subprocess.CompletedProcess[str]:
        if args[0] == "gh":
            time.sleep(5)
            return subprocess.CompletedProcess(args, 0, stdout="{}", stderr="")
        if args[:3] == ["git", "rev-parse", "--is-inside-work-tree"]:
            return subprocess.CompletedProcess(args, 0, stdout="true\n", stderr="")
        if args[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            return subprocess.CompletedProcess(args, 0, stdout="feat/001-demo\n", stderr="")
        if args[:2] == ["git", "status"]:
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="")

    monkeypatch.setattr("sdlc_mcp.git_gh.subprocess.run", fake_run)
    monkeypatch.chdir(tmp_path)  # plain directory without .specify or .git

    server = create_server(data_dir=tmp_path / "data")

    # Empty {} onboarding call succeeds without raising
    onboarding_res = await server.call_tool("open_sdlc_cockpit", {})
    assert not onboarding_res.is_error
    assert "[Rendered UI]" not in onboarding_res.content[0].text
    snap_onboard = CockpitSnapshot.model_validate(onboarding_res.structured_content)
    assert snap_onboard.view_hint == "cockpit"
    assert snap_onboard.repo_valid is False
    assert len(snap_onboard.phases) == 13

    # Select valid repo & save preset
    sel_res = await server.call_tool("app_select_repo", {"repo_path": str(repo)})
    assert sel_res.structured_content["ok"] is True

    save_res = await server.call_tool(
        "app_save_preset",
        {
            "name": "Full Quality Gate",
            "config": {"mode": "full", "swarm": True, "council": True, "boost": True},
        },
    )
    assert save_res.structured_content["ok"] is True
    saved_id = save_res.structured_content["preset"]["id"]

    # Entrypoint call with persisted repo & stalled gh mock MUST return < 1.0s with pr.state="pending"
    t0 = time.monotonic()
    cockpit_res = await server.call_tool("open_sdlc_cockpit", {})
    elapsed = time.monotonic() - t0
    assert elapsed < 1.0
    assert "[Rendered UI]" not in cockpit_res.content[0].text
    snap = CockpitSnapshot.model_validate(cockpit_res.structured_content)
    assert snap.repo_valid is True
    assert snap.pr.state == "pending"

    # show_sdlc_launcher resolves preset_name case-insensitively and sets initial_preset_id
    launcher_res = await server.call_tool(
        "show_sdlc_launcher",
        {"preset_name": "full quality gate", "compact": False},
    )
    launcher_snap = CockpitSnapshot.model_validate(launcher_res.structured_content)
    assert launcher_snap.view_hint == "launcher"
    assert launcher_snap.initial_preset_id == saved_id

    # show_sdlc_status returns inline-status view_hint
    status_res = await server.call_tool("show_sdlc_status", {})
    status_snap = CockpitSnapshot.model_validate(status_res.structured_content)
    assert status_snap.view_hint == "inline-status"
    assert "[Rendered UI]" not in status_res.content[0].text

    # app_delete_preset cleans up preset cleanly via MCP call
    del_res = await server.call_tool("app_delete_preset", {"preset_id": saved_id})
    assert del_res.structured_content["ok"] is True
    assert del_res.structured_content["deleted"] is True
    assert del_res.structured_content["presets"] == []


@pytest.mark.asyncio
async def test_app_get_snapshot_refresh_pr_hydrates_off_event_loop(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    (repo / ".specify").mkdir(parents=True)

    def fake_run(args: list[str], **_kwargs) -> subprocess.CompletedProcess[str]:
        if args[0] == "gh":
            return subprocess.CompletedProcess(
                args,
                0,
                stdout=json.dumps(
                    {
                        "number": 101,
                        "title": "feat: cockpit",
                        "url": "https://github.com/example/repo/pull/101",
                        "state": "OPEN",
                        "statusCheckRollup": [{"name": "ci", "conclusion": "SUCCESS", "status": "COMPLETED"}],
                    }
                ),
                stderr="",
            )
        if args[:3] == ["git", "rev-parse", "--is-inside-work-tree"]:
            return subprocess.CompletedProcess(args, 0, stdout="true\n", stderr="")
        if args[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            return subprocess.CompletedProcess(args, 0, stdout="feat/001-demo\n", stderr="")
        if args[:2] == ["git", "status"]:
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="")

    monkeypatch.setattr("sdlc_mcp.git_gh.subprocess.run", fake_run)

    server = create_server(data_dir=tmp_path / "data")
    await server.call_tool("app_select_repo", {"repo_path": str(repo)})

    fast_res = await server.call_tool("app_get_snapshot", {"refresh_pr": False})
    fast_snap = CockpitSnapshot.model_validate(fast_res.structured_content)
    assert fast_snap.pr.state == "pending"

    hydrated_res = await server.call_tool("app_get_snapshot", {"refresh_pr": True})
    hydrated_snap = CockpitSnapshot.model_validate(hydrated_res.structured_content)
    assert hydrated_snap.pr.state == "open"
    assert hydrated_snap.pr.number == 101
    assert hydrated_snap.pr.ci_rollup == "passing"


@pytest.mark.asyncio
async def test_report_sdlc_phase_run_status_transitions_and_clear_telemetry(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".specify").mkdir(parents=True)
    server = create_server(data_dir=tmp_path / "data")
    await server.call_tool("app_select_repo", {"repo_path": str(repo)})

    # Phase 0 -> running
    r0 = await server.call_tool(
        "report_sdlc_phase",
        {"repo_path": str(repo), "phase": "0", "status": "in_progress", "flags": ["--full"]},
    )
    run_id = r0.structured_content["run_id"]
    assert r0.structured_content["ok"] is True
    assert r0.structured_content["run_status"] == "running"

    # Phase 5.5 waiting_approval -> waiting_approval
    r_wait = await server.call_tool(
        "report_sdlc_phase",
        {
            "repo_path": str(repo),
            "phase": "5.5",
            "status": "waiting_approval",
            "run_id": run_id,
            "feature_dir": "specs/001-demo",
            "note": "Awaiting design sign-off",
        },
    )
    assert r_wait.structured_content["run_status"] == "waiting_approval"

    # Phase 11 completed -> completed
    r_done = await server.call_tool(
        "report_sdlc_phase",
        {
            "repo_path": str(repo),
            "phase": "11",
            "status": "completed",
            "run_id": run_id,
            "feature_dir": "specs/001-demo",
        },
    )
    assert r_done.structured_content["run_status"] == "completed"

    # Failed phase -> failed
    r_fail = await server.call_tool(
        "report_sdlc_phase",
        {
            "repo_path": str(repo),
            "phase": "9",
            "status": "failed",
            "run_id": run_id,
            "note": "Unit test failed",
        },
    )
    assert r_fail.structured_content["run_status"] == "failed"

    # Clear telemetry dismisses the run
    cleared = await server.call_tool("app_clear_stale_telemetry", {"repo_path": str(repo), "run_id": run_id})
    assert cleared.structured_content["ok"] is True
    assert cleared.structured_content["cleared_count"] == 1
    assert cleared.structured_content["snapshot"]["telemetry"] is None


@pytest.mark.asyncio
async def test_uniform_error_envelopes_never_raise_mcp_is_error_for_domain_errors(tmp_path: Path) -> None:
    valid_repo = tmp_path / "valid-repo"
    (valid_repo / ".specify").mkdir(parents=True)
    server = create_server(data_dir=tmp_path / "data")

    assert (await server.call_tool("app_select_repo", {"repo_path": str(valid_repo)})).structured_content["ok"] is True

    # Invalid repo preserves previous active_repo and returns invalid_repo_path without isError
    bad_repo_res = await server.call_tool("app_select_repo", {"repo_path": str(tmp_path / "nonexistent")})
    assert not bad_repo_res.is_error
    assert bad_repo_res.structured_content["ok"] is False
    assert bad_repo_res.structured_content["error_code"] == "invalid_repo_path"
    assert bad_repo_res.structured_content["snapshot"]["repo_valid"] is False
    assert bad_repo_res.structured_content["snapshot"]["active_repo"] == str(valid_repo.resolve())

    # Empty preset name
    empty_preset = await server.call_tool(
        "app_save_preset",
        {"name": "   ", "config": LauncherConfig().model_dump()},
    )
    assert not empty_preset.is_error
    assert empty_preset.structured_content["ok"] is False
    assert empty_preset.structured_content["error_code"] == "preset_name_empty"

    # Invalid control byte in app_build_command
    bad_cmd = await server.call_tool(
        "app_build_command",
        {"config": {"prompt_mode": "file", "prompt_file": "bad\x00path.md"}},
    )
    assert not bad_cmd.is_error
    assert bad_cmd.structured_content["ok"] is False
    assert bad_cmd.structured_content["error_code"] == "invalid_config"

    # Invalid empty command in app_record_launch
    bad_launch = await server.call_tool(
        "app_record_launch",
        {"repo_path": str(valid_repo), "command": "   ", "target": "copied"},
    )
    assert not bad_launch.is_error
    assert bad_launch.structured_content["ok"] is False
    assert bad_launch.structured_content["error_code"] == "invalid_config"


@pytest.mark.asyncio
async def test_worst_case_snapshot_stays_strictly_under_64_kib_budget(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def fake_run(args: list[str], **_kwargs) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="")

    monkeypatch.setattr("sdlc_mcp.git_gh.subprocess.run", fake_run)

    store = JsonStateStore(tmp_path / "data")
    repo = tmp_path / "repo"
    (repo / ".specify").mkdir(parents=True)
    for idx in range(MAX_RECENT_REPOS):
        d = tmp_path / f"recent-{idx}"
        d.mkdir()
        store.select_repo(str(d.resolve()))
    store.select_repo(str(repo.resolve()))

    # 25 presets with multi-byte UTF-8 prompts > 1500 chars + 25 huge launch commands
    heavy_prompt = "🚀 " * 1000
    for idx in range(MAX_PRESETS):
        store.save_preset(f"Preset {idx}", LauncherConfig(prompt_text=heavy_prompt))
    for idx in range(MAX_RECENT_LAUNCHES):
        store.record_launch(str(repo.resolve()), f"/e2e-sdlc --full --prompt {'Z' * 3000} {idx}", "current")

    svc = SdlcManagerService(store=store, git_gh=GitGhInspector())
    snapshot = await svc.get_snapshot(refresh_pr=False)
    serialized = snapshot.model_dump_json().encode("utf-8")

    assert len(serialized) < MAX_SNAPSHOT_BYTES
    assert len(snapshot.recent_launches) == 5
    for launch in snapshot.recent_launches:
        assert len(launch.command) <= 400


def test_packaged_app_html_csp_and_size(tmp_path: Path) -> None:
    """Verify bundled sdlc_mcp/assets/app.html satisfies CSP, size, and wheel packaging."""
    assert PACKAGED_APP_HTML_PATH.is_file(), f"Missing bundled UI HTML: {PACKAGED_APP_HTML_PATH}"
    raw_bytes = PACKAGED_APP_HTML_PATH.read_bytes()
    assert 0 < len(raw_bytes) < 500 * 1024, f"Expected < 500 KiB, got {len(raw_bytes)} bytes"

    html = raw_bytes.decode("utf-8")
    assert not re.search(r"<script[^>]+src=['\"]https?://", html, re.IGNORECASE)
    assert not re.search(r"<link[^>]+href=['\"]https?://", html, re.IGNORECASE)
    assert "localStorage" not in html
    assert "indexedDB" not in html.lower()

    # Verify Hatchling wheel build packages sdlc_mcp/assets/app.html
    repo_root = Path(__file__).resolve().parent.parent
    wheel_out = tmp_path / "dist"
    proc = subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(wheel_out), str(repo_root)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"Wheel build failed:\n{proc.stdout}\n{proc.stderr}"
    wheels = list(wheel_out.glob("*.whl"))
    assert len(wheels) == 1
    with zipfile.ZipFile(wheels[0]) as zf:
        names = set(zf.namelist())
    assert "sdlc_mcp/assets/app.html" in names
