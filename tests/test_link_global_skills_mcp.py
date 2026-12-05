from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

import pytest

from sdlc_mcp.plugin_sync import (
    SERVER_KEY,
    build_e2e_sdlc_server_entry,
    main,
    sync_mcp_config,
)

USER_HOME_PATH_RE = re.compile(r"(?i)(?:[a-z]:\\users\\|/users/|/home/)")


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def test_build_e2e_sdlc_server_entry_is_portable() -> None:
    entry = build_e2e_sdlc_server_entry()

    assert entry == {
        "command": "uv",
        "args": [
            "run",
            "--no-project",
            "--with",
            "mcp>=2.3.0",
            "--with",
            "pydantic>=2.6.0",
            "python",
            "-m",
            "sdlc_mcp",
            "--data-dir",
            "${PLUGIN_DATA}",
        ],
        "env": {
            "PYTHONPATH": "${PLUGIN_ROOT}",
        },
    }
    serialized = json.dumps(entry)
    assert "${PLUGIN_DATA}" in serialized
    assert "${PLUGIN_ROOT}" in serialized
    assert not USER_HOME_PATH_RE.search(serialized)


def test_sync_mcp_config_creates_new_file_utf8_no_bom(tmp_path: Path) -> None:
    cfg_path = tmp_path / "nested" / "plugin" / "mcp_config.json"

    result = sync_mcp_config(cfg_path)

    assert cfg_path.is_file()
    raw_bytes = cfg_path.read_bytes()
    assert not raw_bytes.startswith(b"\xef\xbb\xbf"), "mcp_config.json must not include UTF-8 BOM"
    raw_text = raw_bytes.decode("utf-8")
    assert raw_text.endswith("\n")
    assert not USER_HOME_PATH_RE.search(raw_text)

    parsed = json.loads(raw_text)
    assert parsed == result
    assert list(parsed["mcpServers"].keys()) == [SERVER_KEY]
    assert parsed["mcpServers"][SERVER_KEY] == build_e2e_sdlc_server_entry()


def test_sync_mcp_config_merges_non_destructively_and_is_idempotent(tmp_path: Path) -> None:
    cfg_path = tmp_path / "mcp_config.json"
    sibling_server = {
        "command": "agy-node",
        "args": ["dist/index.js", "--stdio"],
        "env": {"MODE": "prod"},
    }
    initial = {
        "$schema": "https://example.invalid/mcp-config.schema.json",
        "inputs": [{"id": "apiKey", "type": "promptString"}],
        "mcpServers": {
            "structural_biology": sibling_server,
            "e2e_sdlc": {"command": "stale-python", "args": ["-m", "old"]},
        },
    }
    cfg_path.write_text(json.dumps(initial, indent=2) + "\n", encoding="utf-8")

    first = sync_mcp_config(cfg_path)
    first_bytes = cfg_path.read_bytes()

    assert first["$schema"] == initial["$schema"]
    assert first["inputs"] == initial["inputs"]
    assert first["mcpServers"]["structural_biology"] == sibling_server
    assert first["mcpServers"][SERVER_KEY] == build_e2e_sdlc_server_entry()
    assert not USER_HOME_PATH_RE.search(first_bytes.decode("utf-8"))

    second = sync_mcp_config(cfg_path)
    second_bytes = cfg_path.read_bytes()
    assert second == first
    assert second_bytes == first_bytes


@pytest.mark.parametrize(
    "bad_payload",
    [
        '["not", "an", "object"]\n',
        '"just a string"\n',
        "{invalid json",
        '{"mcpServers": ["not-a-dict"]}\n',
    ],
)
def test_sync_mcp_config_rejects_malformed_json_without_clobbering(
    tmp_path: Path, bad_payload: str
) -> None:
    cfg_path = tmp_path / "mcp_config.json"
    cfg_path.write_text(bad_payload, encoding="utf-8")

    with pytest.raises(ValueError):
        sync_mcp_config(cfg_path)

    assert cfg_path.read_text(encoding="utf-8") == bad_payload


def test_plugin_sync_cli_runs_stdlib_only_without_mcp_or_pydantic(tmp_path: Path) -> None:
    plugin_sync_path = _repo_root() / "sdlc_mcp" / "plugin_sync.py"
    tree = ast.parse(plugin_sync_path.read_text(encoding="utf-8"))
    imported_roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])

    assert "mcp" not in imported_roots
    assert "pydantic" not in imported_roots

    cfg_path = tmp_path / "cli" / "mcp_config.json"
    proc = subprocess.run(
        [sys.executable, str(plugin_sync_path), "--mcp-config", str(cfg_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert SERVER_KEY in proc.stdout
    loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert loaded["mcpServers"][SERVER_KEY] == build_e2e_sdlc_server_entry()

    # Verify runtime execution also succeeds when mcp and pydantic cannot be imported.
    isolated_cfg = tmp_path / "isolated" / "mcp_config.json"
    probe_code = (
        "import runpy, sys; "
        "sys.modules['mcp'] = None; "
        "sys.modules['pydantic'] = None; "
        f"sys.argv = [{str(plugin_sync_path)!r}, '--mcp-config', {str(isolated_cfg)!r}]; "
        f"runpy.run_path({str(plugin_sync_path)!r}, run_name='__main__')"
    )
    isolated_proc = subprocess.run(
        [sys.executable, "-c", probe_code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert isolated_proc.returncode == 0, isolated_proc.stderr
    assert json.loads(isolated_cfg.read_text(encoding="utf-8"))["mcpServers"][SERVER_KEY] == (
        build_e2e_sdlc_server_entry()
    )

    assert main(["--mcp-config", str(tmp_path / "direct" / "mcp_config.json")]) == 0


def test_link_global_skills_script_static_contract_and_portability() -> None:
    root = _repo_root()
    ps1_text = (root / "scripts" / "link-global-skills.ps1").read_text(encoding="utf-8")
    py_text = (root / "sdlc_mcp" / "plugin_sync.py").read_text(encoding="utf-8")

    assert "[string]$PluginSkillsDir" in ps1_text
    assert r'.gemini\config\plugins\swarm-dev-core\skills' in ps1_text
    assert '"architect-council-review.json"' in ps1_text
    assert "existing config is never overwritten" in ps1_text
    assert "robocopy" in ps1_text and "sdlc_mcp" in ps1_text
    assert "$LASTEXITCODE -ge 8" in ps1_text
    assert "plugin_sync.py" in ps1_text
    assert "--mcp-config" in ps1_text and "mcp_config.json" in ps1_text

    assert not USER_HOME_PATH_RE.search(ps1_text), "link-global-skills.ps1 must not contain user paths"
    assert not USER_HOME_PATH_RE.search(py_text), "plugin_sync.py must not contain user paths"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell + robocopy E2E test")
def test_link_global_skills_ps1_e2e_preserves_configs_and_merges_mcp_config(tmp_path: Path) -> None:
    root = _repo_root()
    script_path = root / "scripts" / "link-global-skills.ps1"

    plugin_root = tmp_path / "swarm-dev-core"
    plugin_skills_dir = plugin_root / "skills"
    config_dir = plugin_root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)

    architect_cfg = config_dir / "architect-council-review.json"
    developer_cfg = config_dir / "developer.json"
    architect_bytes = b'{\n  "custom": true,\n  "roles": {"FA": {"model": "custom"}}\n}\n'
    developer_bytes = b'{\n  "custom": true,\n  "mode": "local"\n}\n'
    architect_cfg.write_bytes(architect_bytes)
    developer_cfg.write_bytes(developer_bytes)

    mcp_config_path = plugin_root / "mcp_config.json"
    sibling_entry = {
        "command": "agy-node",
        "args": ["servers/structural-biology.js"],
    }
    mcp_config_path.write_text(
        json.dumps(
            {
                "theme": "dark",
                "mcpServers": {
                    "structural_biology": sibling_entry,
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    for run_idx in range(2):
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                "-PluginSkillsDir",
                str(plugin_skills_dir),
            ],
            cwd=str(root),
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Run {run_idx + 1} failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        assert "synced   sdlc_mcp" in proc.stdout
        assert "synced   mcp_config" in proc.stdout

    # Existing operator configs must be preserved byte-for-byte.
    assert architect_cfg.read_bytes() == architect_bytes
    assert developer_cfg.read_bytes() == developer_bytes

    # Skills and sdlc_mcp must be mirrored as real directories (no junctions/symlinks).
    mirrored_skill_dir = plugin_skills_dir / "e2e-sdlc"
    mirrored_skill_md = mirrored_skill_dir / "SKILL.md"
    assert mirrored_skill_md.is_file()
    assert (plugin_skills_dir / "architect-council-review" / "SKILL.md").is_file()
    assert not mirrored_skill_dir.is_symlink()

    mirrored_sdlc_dir = plugin_root / "sdlc_mcp"
    assert (mirrored_sdlc_dir / "plugin_sync.py").is_file()
    assert not mirrored_sdlc_dir.is_symlink()
    assert not (mirrored_sdlc_dir / "__pycache__").exists()

    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    if reparse_flag:
        for real_dir in (mirrored_skill_dir, mirrored_sdlc_dir):
            attrs = os.stat(real_dir, follow_symlinks=False).st_file_attributes
            assert not (attrs & reparse_flag), f"{real_dir} must be a real directory, not a junction"

    # mcp_config.json must keep sibling entries and add portable e2e_sdlc entry.
    merged_text = mcp_config_path.read_text(encoding="utf-8")
    assert not USER_HOME_PATH_RE.search(merged_text)
    merged = json.loads(merged_text)
    assert merged["theme"] == "dark"
    assert merged["mcpServers"]["structural_biology"] == sibling_entry
    assert merged["mcpServers"][SERVER_KEY] == build_e2e_sdlc_server_entry()
