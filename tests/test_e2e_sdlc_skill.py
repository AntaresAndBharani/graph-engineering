from __future__ import annotations

from pathlib import Path
import re


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def test_e2e_sdlc_skill_files_and_frontmatter_exist() -> None:
    root = _repo_root()
    skill_md = root / "skills" / "e2e-sdlc" / "SKILL.md"
    templates_md = root / "skills" / "e2e-sdlc" / "references" / "html-visual-templates.md"

    assert skill_md.is_file(), "skills/e2e-sdlc/SKILL.md must exist"
    assert templates_md.is_file(), "skills/e2e-sdlc/references/html-visual-templates.md must exist"

    content = skill_md.read_text(encoding="utf-8")
    assert content.startswith("---\n"), "SKILL.md must start with YAML frontmatter"
    assert re.search(r"^name:\s*e2e-sdlc\s*$", content, re.MULTILINE)
    assert "Global skill — never copy it into a project." in content


def test_e2e_sdlc_supports_agreed_flags_and_modes() -> None:
    skill_md = _repo_root() / "skills" / "e2e-sdlc" / "SKILL.md"
    content = skill_md.read_text(encoding="utf-8")

    for flag in (
        "--full",
        "--no-optionals",
        "--swarm",
        "--council",
        "--boost",
        "--auto-approve",
        "--no-visuals",
        "--watch-ci",
        "--prompt",
    ):
        assert flag in content, f"Missing expected CLI flag documentation: {flag}"


def test_e2e_sdlc_phase_5_5_visual_gate_and_opt_in_integrations() -> None:
    root = _repo_root()
    skill_content = (root / "skills" / "e2e-sdlc" / "SKILL.md").read_text(encoding="utf-8")
    tmpl_content = (root / "skills" / "e2e-sdlc" / "references" / "html-visual-templates.md").read_text(
        encoding="utf-8"
    )

    for required_token in (
        "Phase 5.5",
        "generative_ui",
        "mockups.html",
        "architecture.html",
        "specs/<NNN-short-name>/visuals/",
        "native_swarm",
        "architect-council-review",
        "council_review.py",
        "user-story-refining",
        "sequentialthinking",
        'workspace:"share"',
        "tailwindcss.min.js",
        ":root",
    ):
        assert required_token in skill_content, f"SKILL.md missing required token: {required_token}"

    for required_tmpl in (
        "https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js",
        ":root",
        "--background",
        "themechange",
        "Populated",
        "Empty",
        "Loading",
        "Error",
        "QA Visual Audit Checklist",
    ):
        assert required_tmpl in tmpl_content, f"html-visual-templates.md missing: {required_tmpl}"


def test_link_global_skills_and_agents_register_e2e_sdlc() -> None:
    root = _repo_root()
    sync_script = (root / "scripts" / "link-global-skills.ps1").read_text(encoding="utf-8")
    agents_md = (root / "AGENTS.md").read_text(encoding="utf-8")

    assert '"e2e-sdlc"' in sync_script
    assert ".gemini\\config\\skills\\$name" in sync_script
    assert "`e2e-sdlc`" in agents_md
    assert "/e2e-sdlc" in agents_md


def test_e2e_sdlc_documents_optional_mcp_telemetry_and_silent_degradation() -> None:
    skill_md = _repo_root() / "skills" / "e2e-sdlc" / "SKILL.md"
    content = skill_md.read_text(encoding="utf-8")

    for required_token in (
        "Optional MCP Cockpit & Live Telemetry Integration",
        "open_sdlc_cockpit",
        "report_sdlc_phase",
        'phase="5.5"',
        'status="waiting_approval"',
        'phase="11"',
        'status="completed"',
        'status="failed"',
        "Silent Degradation",
        "Strictly Bounded Pause Points",
    ):
        assert required_token in content, f"SKILL.md missing MCP telemetry requirement: {required_token}"

    lowered = content.lower()
    assert "unavailable" in lowered and "disabled" in lowered
    assert "never" in lowered and "block" in lowered and "fail" in lowered
