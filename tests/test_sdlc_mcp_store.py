"""Unit and cross-process concurrency tests for ``sdlc_mcp.store``."""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from sdlc_mcp.models import (
    LauncherConfig,
    MAX_PRESETS,
    MAX_PROMPT_TEXT_CHARS,
    MAX_RECENT_LAUNCHES,
    MAX_RECENT_REPOS,
    MAX_RUNS,
)
from sdlc_mcp.store import JsonStateStore, resolve_data_dir


def test_resolve_data_dir_fallback_for_omitted_blank_and_literal_vars(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_home = tmp_path / "fake_home"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    monkeypatch.delenv("SDLC_MCP_DATA_DIR", raising=False)

    expected = (fake_home / ".config" / "swarm-dev-core" / "e2e-sdlc").resolve()
    assert resolve_data_dir(None) == expected
    assert resolve_data_dir("") == expected
    assert resolve_data_dir("   ") == expected
    assert resolve_data_dir("${PLUGIN_DATA}") == expected
    assert resolve_data_dir("prefix/${PLUGIN_DATA}/nested") == expected

    custom = tmp_path / "custom-data"
    assert resolve_data_dir(custom) == custom.resolve()


def test_preset_crud_collision_cap_and_sanitization(tmp_path: Path) -> None:
    store = JsonStateStore(tmp_path / "store")

    # Empty name fails cleanly
    ok, err_code, _, _, _ = store.save_preset("   ", LauncherConfig())
    assert not ok
    assert err_code == "preset_name_empty"

    # Save normalizes --no-optionals and caps/sanitizes prompt_text
    raw_prompt = ("hello\x00world " + "x" * 2000)
    ok, err_code, _, preset, presets = store.save_preset(
        "  Fast CI  ",
        LauncherConfig(
            mode="no_optionals",
            boost=True,
            council=True,
            swarm=True,
            prompt_text=raw_prompt,
        ),
    )
    assert ok
    assert err_code is None
    assert preset is not None
    assert preset.id == "fast-ci"
    assert preset.name == "Fast CI"
    assert preset.config.boost is False
    assert preset.config.council is False
    assert preset.config.swarm is True
    assert "\x00" not in preset.config.prompt_text
    assert len(preset.config.prompt_text) == MAX_PROMPT_TEXT_CHARS
    assert len(presets) == 1

    # Case-insensitive save without preset_id updates in place
    ok, _, _, updated, presets = store.save_preset(
        "fast ci",
        LauncherConfig(mode="full", boost=True),
    )
    assert ok
    assert updated is not None
    assert updated.id == preset.id
    assert updated.config.boost is True
    assert len(presets) == 1

    # Save second preset and verify rename conflict against first preset
    ok, _, _, second, _ = store.save_preset("Second Gate", LauncherConfig())
    assert ok and second is not None
    ok, err_code, _, conflict_preset, presets = store.save_preset(
        "FAST CI",
        LauncherConfig(),
        preset_id=second.id,
    )
    assert not ok
    assert err_code == "preset_name_conflict"
    assert conflict_preset is None
    assert len(presets) == 2

    # Fill up to 25 presets, then 26th rejects with max_presets_reached
    for idx in range(3, MAX_PRESETS + 1):
        ok, err_code, _, _, _ = store.save_preset(f"Preset {idx}", LauncherConfig())
        assert ok and err_code is None

    ok, err_code, _, _, presets = store.save_preset("Overflow Preset", LauncherConfig())
    assert not ok
    assert err_code == "max_presets_reached"
    assert len(presets) == MAX_PRESETS

    # Delete existing and non-existing preset
    deleted, deleted_id, presets = store.delete_preset("fast-ci")
    assert deleted is True
    assert deleted_id == "fast-ci"
    assert len(presets) == MAX_PRESETS - 1

    deleted_again, _, _ = store.delete_preset("fast-ci")
    assert deleted_again is False


def test_collection_caps_repos_runs_and_launches(tmp_path: Path) -> None:
    store = JsonStateStore(tmp_path / "store")

    for i in range(MAX_RECENT_REPOS + 4):
        repo_dir = tmp_path / f"repo-{i}"
        repo_dir.mkdir()
        store.select_repo(str(repo_dir.resolve()))

    for i in range(MAX_RUNS + 5):
        store.upsert_phase_report(
            repo_path=str((tmp_path / "repo-0").resolve()),
            phase="1",
            status="in_progress",
            run_id=f"run-{i}",
            note=f"note-{i}",
        )

    for i in range(MAX_RECENT_LAUNCHES + 6):
        store.record_launch(str((tmp_path / "repo-0").resolve()), f"/e2e-sdlc --full --prompt run-{i}", "current")

    loaded = store.load()
    assert len(loaded.recent_repos) == MAX_RECENT_REPOS
    assert loaded.recent_repos[0].name == f"repo-{MAX_RECENT_REPOS + 3}"
    assert len(loaded.runs) == MAX_RUNS
    assert len(loaded.recent_launches) == MAX_RECENT_LAUNCHES


def test_corruption_recovers_from_backup_and_handles_double_corruption(tmp_path: Path) -> None:
    store = JsonStateStore(tmp_path / "store")
    ok, _, _, preset, _ = store.save_preset("Survivable", LauncherConfig(swarm=True))
    assert ok and preset is not None
    assert store.backup_path.is_file()

    # Corrupt primary state.json -> recovers from state.json.bak
    store.state_path.write_text("{corrupt json", encoding="utf-8")
    recovered = store.load()
    assert len(recovered.presets) == 1
    assert recovered.presets[0].name == "Survivable"

    # Corrupt both primary and backup -> falls back to empty StoreState cleanly
    store.backup_path.write_text("not-json-either", encoding="utf-8")
    fresh = store.load()
    assert fresh.version == 1
    assert fresh.presets == []


def test_os_replace_retries_on_transient_winerror(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    store = JsonStateStore(tmp_path / "store")
    real_replace = os.replace
    attempts = {"count": 0}

    def flaky_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        attempts["count"] += 1
        if attempts["count"] <= 3:
            err = PermissionError(13, "Sharing violation")
            err.winerror = 32  # type: ignore[attr-defined]
            raise err
        real_replace(src, dst)

    monkeypatch.setattr("sdlc_mcp.store.os.replace", flaky_replace)
    monkeypatch.setattr("sdlc_mcp.store.time.sleep", lambda _s: None)

    ok, _, _, preset, _ = store.save_preset("Retry Preset", LauncherConfig(watch_ci=True))
    assert ok and preset is not None
    assert attempts["count"] == 4
    assert store.load().presets[0].name == "Retry Preset"


def test_cross_process_concurrent_mutations_preserve_all_updates(tmp_path: Path) -> None:
    """Spawn two real Python processes mutating the same state.json concurrently."""
    data_dir = tmp_path / "shared-store"
    repo_root = Path(__file__).resolve().parent.parent

    worker_script = textwrap.dedent(
        """
        import sys
        from sdlc_mcp.models import LauncherConfig
        from sdlc_mcp.store import JsonStateStore

        data_dir = sys.argv[1]
        prefix = sys.argv[2]
        count = int(sys.argv[3])
        store = JsonStateStore(data_dir)
        for idx in range(count):
            ok, err, msg, _, _ = store.save_preset(
                f"{prefix}-{idx}",
                LauncherConfig(swarm=True, prompt_text=f"{prefix} item {idx}"),
            )
            if not ok:
                raise RuntimeError(f"Failed save_preset: {err} {msg}")
        """
    )

    env = dict(os.environ)
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{repo_root}{os.pathsep}{existing_pp}" if existing_pp else str(repo_root)

    proc_a = subprocess.Popen(
        [sys.executable, "-c", worker_script, str(data_dir), "worker-a", "10"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    proc_b = subprocess.Popen(
        [sys.executable, "-c", worker_script, str(data_dir), "worker-b", "10"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    out_a, err_a = proc_a.communicate(timeout=30)
    out_b, err_b = proc_b.communicate(timeout=30)
    assert proc_a.returncode == 0, f"worker-a failed: {out_a}\n{err_a}"
    assert proc_b.returncode == 0, f"worker-b failed: {out_b}\n{err_b}"

    store = JsonStateStore(data_dir)
    assert store.lock_path.exists()
    names = {preset.name for preset in store.load().presets}
    expected = {f"worker-a-{i}" for i in range(10)} | {f"worker-b-{i}" for i in range(10)}
    assert names == expected
