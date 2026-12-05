"""Golden-vector command formatting, flag normalization, and path safety tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sdlc_mcp.command_builder import build_command
from sdlc_mcp.models import LauncherConfig

_VECTORS_PATH = (
    Path(__file__).resolve().parent.parent
    / "specs"
    / "001-e2e-sdlc-mcp-app"
    / "contracts"
    / "command-vectors.json"
)


def _load_vectors() -> list[dict]:
    data = json.loads(_VECTORS_PATH.read_text(encoding="utf-8"))
    return data["vectors"]


@pytest.mark.parametrize("vector", _load_vectors(), ids=lambda v: v["name"])
def test_command_builder_matches_golden_vectors_byte_for_byte(vector: dict) -> None:
    cfg = LauncherConfig.model_validate(vector["config"])
    expected_norm = LauncherConfig.model_validate(vector["expected_normalized"])

    result = build_command(cfg)
    assert result.ok is True
    assert result.error_code is None
    assert result.normalized_config == expected_norm
    assert result.command == vector["expected_command"]


def test_no_optionals_clears_boost_and_council_with_warning() -> None:
    cfg = LauncherConfig(
        mode="no_optionals",
        swarm=True,
        council=True,
        boost=True,
        auto_approve=True,
        watch_ci=True,
        prompt_text="Ship safely",
    )
    result = build_command(cfg)
    assert result.ok is True
    assert result.normalized_config.boost is False
    assert result.normalized_config.council is False
    assert result.normalized_config.swarm is True
    assert "--boost" not in result.command
    assert "--council" not in result.command
    assert any("--no-optionals" in w for w in result.warnings)


def test_auto_approve_with_no_visuals_emits_redundancy_warning() -> None:
    cfg = LauncherConfig(
        mode="full",
        auto_approve=True,
        no_visuals=True,
        prompt_text="Backend only",
    )
    result = build_command(cfg)
    assert result.ok is True
    assert any("--auto-approve" in w and "--no-visuals" in w for w in result.warnings)


def test_empty_prompt_emits_warning_and_omits_prompt_flag() -> None:
    result = build_command(LauncherConfig(mode="full", prompt_mode="inline", prompt_text="   "))
    assert result.ok is True
    assert result.command == "/e2e-sdlc --full"
    assert any("--prompt is empty" in w for w in result.warnings)


@pytest.mark.parametrize(
    "bad_file",
    [
        "specs/bad\x00file.md",
        "specs/line\nbreak.md",
        "specs/tab\tchar.md",
        "specs/esc\x1bseq.md",
        "a" * 513,
    ],
)
def test_prompt_file_rejects_nul_control_bytes_and_excess_length(bad_file: str, tmp_path: Path) -> None:
    cfg = LauncherConfig(prompt_mode="file", prompt_file=bad_file)
    result = build_command(cfg, repo_path=tmp_path)
    assert result.ok is False
    assert result.error_code == "invalid_config"
    assert result.prompt_file_exists is None


def test_prompt_text_rejects_nul_and_non_whitespace_control_bytes() -> None:
    cfg = LauncherConfig(prompt_mode="inline", prompt_text="bad\x00prompt")
    result = build_command(cfg)
    assert result.ok is False
    assert result.error_code == "invalid_config"


def test_prompt_file_containment_guards_relative_traversal_and_external_paths(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    inside_file = repo / "docs" / "spec.md"
    inside_file.write_text("# Spec", encoding="utf-8")

    outside_file = tmp_path / "secret.md"
    outside_file.write_text("TOP SECRET", encoding="utf-8")

    # Inside repo relative (exists)
    ok_res = build_command(
        LauncherConfig(prompt_mode="file", prompt_file="docs/spec.md"),
        repo_path=repo,
        spec_kit_initialized=True,
    )
    assert ok_res.ok is True
    assert ok_res.prompt_file_exists is True
    assert ok_res.spec_kit_initialized is True
    assert ok_res.warnings == []

    # Inside repo relative (missing)
    missing_res = build_command(
        LauncherConfig(prompt_mode="file", prompt_file="docs/missing.md"),
        repo_path=repo,
    )
    assert missing_res.ok is True
    assert missing_res.prompt_file_exists is False
    assert any("not found inside repository" in w for w in missing_res.warnings)

    # Inside repo absolute (exists)
    abs_inside = build_command(
        LauncherConfig(prompt_mode="file", prompt_file=str(inside_file)),
        repo_path=repo,
    )
    assert abs_inside.ok is True
    assert abs_inside.prompt_file_exists is True

    # Relative traversal pointing to an existing external file MUST NOT probe disk
    traversal_res = build_command(
        LauncherConfig(prompt_mode="file", prompt_file="../secret.md"),
        repo_path=repo,
    )
    assert traversal_res.ok is True
    assert traversal_res.prompt_file_exists is None
    assert any("outside active repository" in w for w in traversal_res.warnings)

    # External absolute path pointing to existing file MUST NOT probe disk
    external_res = build_command(
        LauncherConfig(prompt_mode="file", prompt_file=str(outside_file)),
        repo_path=repo,
    )
    assert external_res.ok is True
    assert external_res.prompt_file_exists is None
    assert any("outside active repository" in w for w in external_res.warnings)
