"""Tests for Spec-Kit phase inference, 4-tier feature resolution, and telemetry merging."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from sdlc_mcp.inference import (
    build_artifacts,
    infer_phases,
    parse_tasks_progress,
    resolve_default_repo,
    resolve_feature_dir,
)
from sdlc_mcp.models import PhaseRecord, PrSummary, TasksProgress, TelemetryRun, utc_now


def _write_filled_constitution(repo: Path) -> None:
    mem = repo / ".specify" / "memory"
    mem.mkdir(parents=True, exist_ok=True)
    (mem / "constitution.md").write_text(
        "# Project Constitution\n\n## Core Principles\n\n### I. Deterministic Tests\nAll tests pass.\n",
        encoding="utf-8",
    )


def test_resolve_default_repo_excludes_plugin_runtime_directories(tmp_path: Path) -> None:
    plugin_dir = tmp_path / ".gemini" / "config" / "plugins" / "swarm-dev-core"
    (plugin_dir / ".specify").mkdir(parents=True)
    (plugin_dir / ".git").mkdir()

    # Plugin runtime cwd must never be auto-detected even if .specify or .git exists there
    resolved, err = resolve_default_repo(None, cwd=plugin_dir)
    assert resolved is None
    assert err is None

    # Normal repo cwd with .specify or .git is detected
    normal_repo = tmp_path / "my-project"
    (normal_repo / ".specify").mkdir(parents=True)
    resolved_normal, _ = resolve_default_repo(None, cwd=normal_repo)
    assert resolved_normal == normal_repo.resolve()

    # Non-repo cwd yields onboarding state
    plain_dir = tmp_path / "plain"
    plain_dir.mkdir()
    assert resolve_default_repo(None, cwd=plain_dir) == (None, None)


def test_four_tier_feature_dir_fallback_chain(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / ".specify").mkdir(parents=True)
    (repo / "specs" / "001-alpha").mkdir(parents=True)
    (repo / "specs" / "002-beta").mkdir(parents=True)
    (repo / "specs" / "010-ten").mkdir(parents=True)

    # Tier 1: valid feature.json wins
    (repo / ".specify" / "feature.json").write_text(
        json.dumps({"feature_directory": "specs/001-alpha"}),
        encoding="utf-8",
    )
    rel, src, avail = resolve_feature_dir(repo, "feat/002-beta")
    assert rel == "specs/001-alpha"
    assert src == "feature_json"
    assert avail == ["specs/001-alpha", "specs/002-beta", "specs/010-ten"]

    # Tier 2: corrupt feature.json falls back to active git branch feat/002-beta
    (repo / ".specify" / "feature.json").write_text("{broken json", encoding="utf-8")
    rel, src, _ = resolve_feature_dir(repo, "feat/002-beta")
    assert rel == "specs/002-beta"
    assert src == "branch"

    # Dangling feature.json also falls back to Tier 3 (highest-numbered specs/<NNN-*>)
    (repo / ".specify" / "feature.json").write_text(
        json.dumps({"feature_directory": "specs/999-missing"}),
        encoding="utf-8",
    )
    rel, src, _ = resolve_feature_dir(repo, "main")
    assert rel == "specs/010-ten"
    assert src == "latest_dir"

    # Tier 4: empty specs/ -> none
    empty_repo = tmp_path / "empty-repo"
    (empty_repo / ".specify").mkdir(parents=True)
    rel, src, avail = resolve_feature_dir(empty_repo, "main")
    assert rel is None
    assert src == "none"
    assert avail == []


def test_parse_tasks_progress_ignores_fenced_blocks_and_guards_zero_total(tmp_path: Path) -> None:
    missing = tmp_path / "missing-tasks.md"
    assert parse_tasks_progress(missing) == TasksProgress(total=0, completed=0, percent=0)

    tasks_md = tmp_path / "tasks.md"
    tasks_md.write_text(
        "\n".join(
            [
                "# Tasks",
                "- [x] T001 First done",
                "- [X] T002 Second done uppercase",
                "```markdown",
                "- [ ] T999 Example inside backtick fence should be ignored",
                "- [x] T998 Also ignored",
                "```",
                "~~~",
                "- [ ] T997 Ignored tilde fence",
                "~~~",
                "- [ ] T003 Third pending",
                "- [ ] T004 Fourth pending",
            ]
        ),
        encoding="utf-8",
    )
    progress = parse_tasks_progress(tasks_md)
    assert progress == TasksProgress(total=4, completed=2, percent=50)

    empty_tasks = tmp_path / "empty-tasks.md"
    empty_tasks.write_text("# No checkboxes yet\n```md\n- [ ] sample\n```\n", encoding="utf-8")
    assert parse_tasks_progress(empty_tasks) == TasksProgress(total=0, completed=0, percent=0)


def test_us2_ac1_deterministic_13_milestone_inference_and_artifacts(tmp_path: Path) -> None:
    """Verify exact US2 AC1 matrix: 0..8 completed, 9 in_progress (3/5 60%), 10..11 idle."""
    repo = tmp_path / "demo-repo"
    _write_filled_constitution(repo)
    feature = repo / "specs" / "001-demo"
    (feature / "checklists").mkdir(parents=True)
    (feature / "visuals").mkdir(parents=True)
    (repo / ".specify" / "feature.json").write_text(
        json.dumps({"feature_directory": "specs/001-demo"}),
        encoding="utf-8",
    )
    (feature / "spec.md").write_text("# Feature Spec\nSome spec.", encoding="utf-8")
    (feature / "checklists" / "requirements.md").write_text("- [x] Validated", encoding="utf-8")
    (feature / "plan.md").write_text("# Technical Plan\nArch details.", encoding="utf-8")
    (feature / "visuals" / "architecture.html").write_text("<html></html>", encoding="utf-8")
    (feature / "tasks.md").write_text(
        "\n".join(
            [
                "- [x] T001 One",
                "- [x] T002 Two",
                "- [X] T003 Three",
                "- [ ] T004 Four",
                "- [ ] T005 Five",
            ]
        ),
        encoding="utf-8",
    )

    progress = parse_tasks_progress(feature / "tasks.md")
    assert progress == TasksProgress(total=5, completed=3, percent=60)

    phases, telemetry = infer_phases(repo, "specs/001-demo", progress, PrSummary(state="none"))
    assert telemetry is None
    assert len(phases) == 13

    by_id = {p.id: p for p in phases}
    for pid in ("0", "1", "2", "3", "4", "5", "5.5", "6", "7", "8"):
        assert by_id[pid].status == "completed", f"Expected phase {pid} completed, got {by_id[pid]}"
    assert by_id["9"].status == "in_progress"
    assert "3/5" in by_id["9"].detail
    assert "60%" in by_id["9"].detail
    assert by_id["10"].status == "idle"
    assert by_id["11"].status == "idle"

    artifacts = build_artifacts(repo, "specs/001-demo")
    existing_keys = {a.key for a in artifacts if a.exists}
    assert {"constitution", "spec", "checklists", "plan", "architecture_html", "tasks"} <= existing_keys
    for ref in artifacts:
        if ref.exists:
            assert ref.file_uri is not None and ref.file_uri.startswith("file:///")


def test_constitution_template_markers_keep_phase2_idle_and_empty_repo_rule(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    mem = repo / ".specify" / "memory"
    mem.mkdir(parents=True)
    (mem / "constitution.md").write_text("# [PROJECT_NAME] Constitution\n[PRINCIPLE_1_NAME]\n", encoding="utf-8")

    phases, _ = infer_phases(repo, None, TasksProgress(), PrSummary(state="none"))
    by_id = {p.id: p for p in phases}
    assert by_id["0"].status == "completed"
    assert by_id["2"].status == "idle"
    for pid in ("1", "3", "4", "5", "5.5", "6", "7", "8", "9", "10", "11"):
        assert by_id[pid].status == "idle"

    # Filled constitution with no features keeps Phase 2 completed, 1 & 3..11 idle
    _write_filled_constitution(repo)
    phases2, _ = infer_phases(repo, None, TasksProgress(), PrSummary(state="none"))
    by_id2 = {p.id: p for p in phases2}
    assert by_id2["0"].status == "completed"
    assert by_id2["2"].status == "completed"
    for pid in ("1", "3", "4", "5", "5.5", "6", "7", "8", "9", "10", "11"):
        assert by_id2[pid].status == "idle"


def test_telemetry_waiting_approval_never_stale_at_31m_and_superseded_by_phase6_or_7(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _write_filled_constitution(repo)
    feature = repo / "specs" / "001-demo"
    (feature / "checklists").mkdir(parents=True)
    (feature / "visuals").mkdir(parents=True)
    (feature / "spec.md").write_text("# Spec", encoding="utf-8")
    (feature / "checklists" / "requirements.md").write_text("- [x] ok", encoding="utf-8")
    (feature / "plan.md").write_text("# Plan", encoding="utf-8")
    (feature / "visuals" / "architecture.html").write_text("<html></html>", encoding="utf-8")

    now = utc_now()
    old_pause = now - timedelta(minutes=31)
    run = TelemetryRun(
        run_id="run-pause",
        repo_path=str(repo.resolve()),
        feature_dir="specs/001-demo",
        flags=["--full"],
        current_phase="5.5",
        status="waiting_approval",
        started_at=old_pause - timedelta(minutes=5),
        heartbeat_at=old_pause,
        phase_records={
            "5.5": PhaseRecord(status="waiting_approval", note="Awaiting human visual approval", updated_at=old_pause)
        },
    )

    phases, telemetry = infer_phases(
        repo,
        "specs/001-demo",
        TasksProgress(),
        PrSummary(state="none"),
        runs=[run],
        now_utc=now,
    )
    assert telemetry is not None
    assert telemetry.status == "waiting_approval"
    assert telemetry.stale is False
    assert telemetry.heartbeat_age_minutes >= 31
    by_id = {p.id: p for p in phases}
    assert by_id["5.5"].status == "waiting_approval"
    assert by_id["5.5"].source == "telemetry"

    # Once Phase 7 tasks.md exists on disk, waiting_approval at Phase 5.5 is superseded!
    (feature / "tasks.md").write_text("- [ ] T001 Start", encoding="utf-8")
    progress = parse_tasks_progress(feature / "tasks.md")
    phases_after, telemetry_after = infer_phases(
        repo,
        "specs/001-demo",
        progress,
        PrSummary(state="none"),
        runs=[run],
        now_utc=now,
    )
    assert telemetry_after is None
    by_id_after = {p.id: p for p in phases_after}
    assert by_id_after["5.5"].status == "completed"
    assert by_id_after["5.5"].source == "inferred"
    assert by_id_after["7"].status == "completed"


def test_stale_run_flags_only_current_phase_and_never_masks_completed_disk_artifacts(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _write_filled_constitution(repo)
    feature = repo / "specs" / "001-demo"
    feature.mkdir(parents=True)
    (feature / "spec.md").write_text("# Spec", encoding="utf-8")
    (feature / "plan.md").write_text("# Plan", encoding="utf-8")  # Phase 5 completed on disk!

    now = utc_now()
    stale_time = now - timedelta(minutes=35)
    stale_run = TelemetryRun(
        run_id="run-crashed",
        repo_path=str(repo.resolve()),
        feature_dir="specs/001-demo",
        flags=["--full"],
        current_phase="6",
        status="running",
        started_at=stale_time - timedelta(minutes=10),
        heartbeat_at=stale_time,
        phase_records={
            "3": PhaseRecord(status="in_progress", note="Old spec note", updated_at=stale_time),
            "5": PhaseRecord(status="in_progress", note="Drafting plan", updated_at=stale_time),
            "6": PhaseRecord(status="in_progress", note="Generating checklist", updated_at=stale_time),
        },
    )

    phases, telemetry = infer_phases(
        repo,
        "specs/001-demo",
        TasksProgress(),
        PrSummary(state="none"),
        runs=[stale_run],
        now_utc=now,
    )
    assert telemetry is not None
    assert telemetry.stale is True
    by_id = {p.id: p for p in phases}
    # Phase 3 & 5 are completed on disk -> NOT masked by stale run!
    assert by_id["3"].status == "completed"
    assert by_id["3"].source == "inferred"
    assert by_id["5"].status == "completed"
    assert by_id["5"].source == "inferred"
    # Only current_phase (6) is marked stale because it is not completed on disk
    assert by_id["6"].status == "stale"
    assert by_id["6"].source == "telemetry"

    # If current_phase WAS already completed on disk (e.g. Phase 5 completed after crash), disk wins
    stale_on_5 = stale_run.model_copy(update={"current_phase": "5"})
    phases_disk_wins, telemetry_disk_wins = infer_phases(
        repo,
        "specs/001-demo",
        TasksProgress(),
        PrSummary(state="none"),
        runs=[stale_on_5],
        now_utc=now,
    )
    assert telemetry_disk_wins is not None and telemetry_disk_wins.stale is True
    assert {p.id: p for p in phases_disk_wins}["5"].status == "completed"


def test_empty_feature_dir_telemetry_scopes_strictly_to_phases_0_to_2_while_non_stale(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _write_filled_constitution(repo)
    feature = repo / "specs" / "002-next"
    feature.mkdir(parents=True)
    (feature / "spec.md").write_text("# Next", encoding="utf-8")

    now = utc_now()
    fresh_time = now - timedelta(minutes=2)
    early_run = TelemetryRun(
        run_id="run-early",
        repo_path=str(repo.resolve()),
        feature_dir="",
        flags=["--full"],
        current_phase="1",
        status="running",
        started_at=fresh_time,
        heartbeat_at=fresh_time,
        phase_records={
            "1": PhaseRecord(status="in_progress", note="Interviewing user", updated_at=fresh_time),
            "3": PhaseRecord(status="failed", note="Should never bleed into Phase 3", updated_at=fresh_time),
        },
    )

    phases, telemetry = infer_phases(
        repo,
        "specs/002-next",
        TasksProgress(),
        PrSummary(state="none"),
        runs=[early_run],
        now_utc=now,
    )
    assert telemetry is not None
    by_id = {p.id: p for p in phases}
    assert by_id["1"].status == "in_progress"
    assert by_id["1"].source == "telemetry"
    assert by_id["3"].status == "completed"
    assert by_id["3"].source == "inferred"

    # Once > 1800s stale, feature_dir == "" stops matching altogether
    expired_run = early_run.model_copy(update={"heartbeat_at": now - timedelta(minutes=35)})
    phases_exp, telemetry_exp = infer_phases(
        repo,
        "specs/002-next",
        TasksProgress(),
        PrSummary(state="none"),
        runs=[expired_run],
        now_utc=now,
    )
    assert telemetry_exp is None
    assert {p.id: p for p in phases_exp}["1"].status == "completed"


def test_optional_flags_skip_gates_and_watch_ci_controls_phase_11(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _write_filled_constitution(repo)
    feature = repo / "specs" / "001-demo"
    feature.mkdir(parents=True)
    (feature / "spec.md").write_text("# Spec", encoding="utf-8")
    (feature / "plan.md").write_text("# Plan", encoding="utf-8")
    (feature / "tasks.md").write_text("- [x] T001 Done", encoding="utf-8")

    now = utc_now()
    run = TelemetryRun(
        run_id="run-flags",
        repo_path=str(repo.resolve()),
        feature_dir="specs/001-demo",
        flags=["--no-optionals", "--no-visuals", "--watch-ci"],
        current_phase="11",
        status="running",
        started_at=now,
        heartbeat_at=now,
    )

    phases, _ = infer_phases(
        repo,
        "specs/001-demo",
        TasksProgress(total=1, completed=1, percent=100),
        PrSummary(state="open", number=42, ci_rollup="pending"),
        runs=[run],
        now_utc=now,
    )
    by_id = {p.id: p for p in phases}
    for skipped in ("4", "5.5", "6", "8", "10"):
        assert by_id[skipped].status == "skipped"
    assert by_id["11"].status == "in_progress"

    phases_pass, _ = infer_phases(
        repo,
        "specs/001-demo",
        TasksProgress(total=1, completed=1, percent=100),
        PrSummary(state="open", number=42, ci_rollup="passing"),
        runs=[run],
        now_utc=now,
    )
    assert {p.id: p for p in phases_pass}["11"].status == "completed"
