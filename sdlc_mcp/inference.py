"""Deterministic Spec-Kit phase inference and hybrid telemetry merge engine."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sdlc_mcp.models import (
    ArtifactRef,
    FeatureSource,
    GitSummary,
    MAX_ARTIFACTS,
    MAX_AVAILABLE_FEATURES,
    PHASE_IDS,
    PHASE_METADATA,
    PhaseDisplayStatus,
    PhaseId,
    PhaseSnapshot,
    PhaseSource,
    PrSummary,
    SpecKitStatus,
    STALE_HEARTBEAT_SECONDS,
    TasksProgress,
    TelemetryRun,
    TelemetrySummary,
    utc_now,
)

_FEATURE_DIR_RE = re.compile(r"^(\d+)-")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_CHECKBOX_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+\[([ xX])\]\s+")
_TEMPLATE_MARKER_RE = re.compile(r"\[[A-Z][A-Z0-9_]{2,}\](?!\()")
_CLARIFICATIONS_RE = re.compile(r"^##\s+Clarifications\b", re.MULTILINE)


def is_plugin_runtime_path(path: Path) -> bool:
    """Return ``True`` if ``path`` resides under ``.gemini/config/plugins``."""
    parts = [part.lower() for part in path.resolve().parts]
    for idx in range(len(parts) - 2):
        if parts[idx : idx + 3] == [".gemini", "config", "plugins"]:
            return True
    return False


def resolve_default_repo(
    active_repo: str | None,
    *,
    cwd: Path | None = None,
) -> tuple[Path | None, str | None]:
    """Resolve the default repository path without auto-detecting plugin runtime directories."""
    if active_repo:
        candidate = Path(active_repo)
        if candidate.is_dir():
            return candidate.resolve(), None

    current = (cwd or Path.cwd()).resolve()
    if is_plugin_runtime_path(current):
        return None, None

    if (current / ".specify").is_dir() or (current / ".git").exists():
        return current, None

    return None, None


def _feature_sort_key(dirname: str) -> tuple[int, int, str]:
    match = _FEATURE_DIR_RE.match(dirname)
    if match:
        return (1, int(match.group(1)), dirname)
    return (0, 0, dirname)


def _list_available_features(repo_root: Path) -> list[str]:
    specs_dir = repo_root / "specs"
    if not specs_dir.is_dir():
        return []
    dirs = [
        entry.name
        for entry in specs_dir.iterdir()
        if entry.is_dir() and not entry.name.startswith(".")
    ]
    dirs.sort(key=_feature_sort_key)
    return [f"specs/{name}" for name in dirs[:MAX_AVAILABLE_FEATURES]]


def _resolve_safe_feature_rel(repo_root: Path, raw_feature: str) -> str | None:
    cleaned = raw_feature.strip().replace("\\", "/")
    if not cleaned or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        return None
    candidate = Path(cleaned)
    if ".." in candidate.parts:
        return None
    try:
        resolved = candidate.resolve() if candidate.is_absolute() else (repo_root / candidate).resolve()
    except OSError:
        return None
    if not resolved.is_relative_to(repo_root) or not resolved.is_dir():
        return None
    try:
        rel = resolved.relative_to(repo_root).as_posix()
    except ValueError:
        return None
    return rel if rel and rel != "." else None


def resolve_feature_dir(
    repo_root: Path,
    git_branch: str | None,
    *,
    override_feature_dir: str | None = None,
) -> tuple[str | None, FeatureSource, list[str]]:
    """Resolve active feature directory using the 4-tier fallback chain."""
    available = _list_available_features(repo_root)

    # Read Tier 1 (feature.json) early to support accurate FeatureSource attribution on overrides too.
    fj_rel: str | None = None
    feature_json_path = repo_root / ".specify" / "feature.json"
    if feature_json_path.is_file():
        try:
            data = json.loads(feature_json_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                raw_val = data.get("feature_directory") or data.get("feature_dir")
                if isinstance(raw_val, str):
                    fj_rel = _resolve_safe_feature_rel(repo_root, raw_val)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            fj_rel = None

    # Tier 2 candidate from git branch (e.g., feat/<NNN-short-name> -> specs/<NNN-short-name>)
    branch_rel: str | None = None
    if git_branch:
        slug = git_branch.strip()
        if "/" in slug:
            prefix, rest = slug.split("/", 1)
            if prefix in {"feat", "fix", "feature"}:
                slug = rest
        candidate_branch_dir = _resolve_safe_feature_rel(repo_root, f"specs/{slug}")
        if candidate_branch_dir is not None:
            branch_rel = candidate_branch_dir

    if override_feature_dir is not None and override_feature_dir.strip():
        override_rel = _resolve_safe_feature_rel(repo_root, override_feature_dir)
        if override_rel is not None:
            if override_rel not in available and len(available) < MAX_AVAILABLE_FEATURES:
                available.append(override_rel)
            if override_rel == fj_rel:
                return override_rel, "feature_json", available
            if override_rel == branch_rel:
                return override_rel, "branch", available
            return override_rel, "latest_dir", available

    if fj_rel is not None:
        return fj_rel, "feature_json", available

    if branch_rel is not None:
        return branch_rel, "branch", available

    # Tier 3: highest-numbered specs/<NNN-*> directory
    specs_dir = repo_root / "specs"
    if specs_dir.is_dir():
        numbered = [
            entry.name
            for entry in specs_dir.iterdir()
            if entry.is_dir() and _FEATURE_DIR_RE.match(entry.name)
        ]
        if numbered:
            highest = max(numbered, key=_feature_sort_key)
            return f"specs/{highest}", "latest_dir", available

    return None, "none", available


def parse_tasks_progress(tasks_path: Path) -> TasksProgress:
    """Count markdown checkboxes outside fenced code blocks with a zero-division guard."""
    if not tasks_path.is_file():
        return TasksProgress(total=0, completed=0, percent=0)
    try:
        content = tasks_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return TasksProgress(total=0, completed=0, percent=0)

    total = 0
    completed = 0
    active_fence_char: str | None = None
    active_fence_len = 0

    for line in content.splitlines():
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            marker_char = marker[0]
            if active_fence_char is None:
                active_fence_char = marker_char
                active_fence_len = len(marker)
                continue
            if marker_char == active_fence_char and len(marker) >= active_fence_len:
                if not line[fence_match.end() :].strip():
                    active_fence_char = None
                    active_fence_len = 0
                continue

        if active_fence_char is not None:
            continue

        cb_match = _CHECKBOX_RE.match(line)
        if cb_match:
            total += 1
            if cb_match.group(1).lower() == "x":
                completed += 1

    if total == 0:
        percent = 0
    elif completed >= total:
        percent = 100
    else:
        percent = min(99, int(round((completed * 100) / total)))

    return TasksProgress(total=total, completed=completed, percent=percent)


def _artifact_ref(repo_root: Path, key: str, label: str, rel_path: str) -> ArtifactRef:
    abs_path = (repo_root / rel_path).resolve()
    if abs_path.is_file():
        try:
            stat = abs_path.stat()
            return ArtifactRef(
                key=key,
                label=label,
                relative_path=rel_path,
                exists=True,
                file_uri=abs_path.as_uri(),
                size_bytes=stat.st_size,
                modified_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
            )
        except OSError:
            pass
    return ArtifactRef(key=key, label=label, relative_path=rel_path, exists=False)


def build_artifacts(repo_root: Path, feature_rel: str | None) -> list[ArtifactRef]:
    """Build lightweight artifact metadata descriptors for the active feature."""
    artifacts: list[ArtifactRef] = [
        _artifact_ref(repo_root, "constitution", "Constitution", ".specify/memory/constitution.md"),
    ]
    if not feature_rel:
        return artifacts

    checklists_dir = repo_root / feature_rel / "checklists"
    primary_checklist_rel = f"{feature_rel}/checklists/requirements.md"
    extra_checklists: list[Path] = []
    if checklists_dir.is_dir():
        md_files = sorted(p for p in checklists_dir.iterdir() if p.is_file() and p.suffix.lower() == ".md")
        req_file = checklists_dir / "requirements.md"
        if not req_file.is_file() and md_files:
            primary_checklist_rel = f"{feature_rel}/checklists/{md_files[0].name}"
            extra_checklists = md_files[1:]
        else:
            extra_checklists = [p for p in md_files if p.name != "requirements.md"]

    artifacts.extend(
        [
            _artifact_ref(repo_root, "spec", "Feature Spec", f"{feature_rel}/spec.md"),
            _artifact_ref(repo_root, "checklists", "Checklists", primary_checklist_rel),
            _artifact_ref(repo_root, "research", "Research", f"{feature_rel}/research.md"),
            _artifact_ref(repo_root, "data_model", "Data Model", f"{feature_rel}/data-model.md"),
            _artifact_ref(repo_root, "plan", "Technical Plan", f"{feature_rel}/plan.md"),
            _artifact_ref(
                repo_root,
                "architecture_html",
                "Architecture Diagram",
                f"{feature_rel}/visuals/architecture.html",
            ),
            _artifact_ref(
                repo_root,
                "mockups_html",
                "UI Mockups",
                f"{feature_rel}/visuals/mockups.html",
            ),
            _artifact_ref(repo_root, "tasks", "Tasks Breakdown", f"{feature_rel}/tasks.md"),
            _artifact_ref(repo_root, "quickstart", "Quickstart", f"{feature_rel}/quickstart.md"),
        ]
    )

    for extra in extra_checklists:
        if len(artifacts) >= MAX_ARTIFACTS:
            break
        artifacts.append(
            _artifact_ref(
                repo_root,
                f"checklist_{extra.stem}",
                f"Checklist: {extra.stem}",
                f"{feature_rel}/checklists/{extra.name}",
            )
        )

    return artifacts[:MAX_ARTIFACTS]


def _read_nonempty_text(path: Path) -> str | None:
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return text if text.strip() else None


def _is_run_stale(run: TelemetryRun, now_utc: datetime) -> bool:
    if run.status != "running":
        return False
    return (now_utc - run.heartbeat_at).total_seconds() > STALE_HEARTBEAT_SECONDS


def select_matching_telemetry_run(
    runs: list[TelemetryRun],
    *,
    canonical_repo_path: str,
    active_feature_dir: str | None,
    now_utc: datetime,
) -> TelemetryRun | None:
    """Select the latest non-dismissed run matching repo and feature scoping rules."""
    ordered = sorted(runs, key=lambda r: r.heartbeat_at, reverse=True)
    for run in ordered:
        if run.dismissed or run.repo_path != canonical_repo_path:
            continue
        if run.feature_dir != "":
            if active_feature_dir is not None and run.feature_dir == active_feature_dir:
                return run
            continue
        # Early pre-spec run (feature_dir == "") matches ONLY while non-stale.
        if not _is_run_stale(run, now_utc):
            return run
    return None


def infer_phases(
    repo_root: Path,
    feature_rel: str | None,
    tasks_progress: TasksProgress,
    pr: PrSummary,
    *,
    runs: list[TelemetryRun] | None = None,
    now_utc: datetime | None = None,
) -> tuple[list[PhaseSnapshot], TelemetrySummary | None]:
    """Compute the 13-milestone phase matrix merging deterministic signals and live telemetry."""
    now = now_utc or utc_now()
    canonical_repo = str(repo_root.resolve())
    matched_run = select_matching_telemetry_run(
        runs or [],
        canonical_repo_path=canonical_repo,
        active_feature_dir=feature_rel,
        now_utc=now,
    )

    active_flags = set(matched_run.flags) if matched_run is not None else set()
    no_optionals = "--no-optionals" in active_flags
    no_visuals = "--no-visuals" in active_flags
    watch_ci = "--watch-ci" in active_flags

    specify_exists = (repo_root / ".specify").is_dir()
    constitution_text = _read_nonempty_text(repo_root / ".specify" / "memory" / "constitution.md")
    constitution_done = bool(constitution_text and not _TEMPLATE_MARKER_RE.search(constitution_text))

    feature_path = (repo_root / feature_rel) if feature_rel else None
    spec_text = _read_nonempty_text(feature_path / "spec.md") if feature_path else None
    spec_done = spec_text is not None
    plan_text = _read_nonempty_text(feature_path / "plan.md") if feature_path else None
    plan_done = plan_text is not None
    arch_exists = bool(feature_path and (feature_path / "visuals" / "architecture.html").is_file())

    checklists_dir = (feature_path / "checklists") if feature_path else None
    requirements_exists = bool(checklists_dir and (checklists_dir / "requirements.md").is_file())
    extra_checklist_exists = bool(
        checklists_dir
        and checklists_dir.is_dir()
        and any(
            p.is_file() and p.suffix.lower() == ".md" and p.name != "requirements.md"
            for p in checklists_dir.iterdir()
        )
    )
    tasks_exists = bool(feature_path and (feature_path / "tasks.md").is_file())

    phase6_done = extra_checklist_exists or (tasks_exists and requirements_exists)
    phase7_done = tasks_exists and tasks_progress.total >= 1
    phase8_done = tasks_progress.completed >= 1
    phase9_done = tasks_progress.total > 0 and tasks_progress.completed == tasks_progress.total

    # Check if Phase 10 telemetry recorded completion when Phase 9 is completed
    telemetry_phase10_done = bool(
        matched_run is not None
        and not _is_run_stale(matched_run, now)
        and matched_run.feature_dir != ""
        and "10" in matched_run.phase_records
        and matched_run.phase_records["10"].status == "completed"
    )

    baseline: dict[PhaseId, tuple[PhaseDisplayStatus, PhaseSource, str]] = {}

    baseline["0"] = ("completed", "inferred", ".specify/ initialized") if specify_exists else ("idle", "idle", "")
    baseline["1"] = ("completed", "inferred", "spec.md created") if spec_done else ("idle", "idle", "")
    baseline["2"] = (
        ("completed", "inferred", "constitution.md populated")
        if constitution_done
        else ("idle", "idle", "")
    )
    baseline["3"] = ("completed", "inferred", "spec.md ready") if spec_done else ("idle", "idle", "")

    if no_optionals:
        baseline["4"] = ("skipped", "inferred", "Skipped via --no-optionals")
    elif (spec_text and _CLARIFICATIONS_RE.search(spec_text)) or plan_done:
        baseline["4"] = ("completed", "inferred", "Clarifications settled")
    else:
        baseline["4"] = ("idle", "idle", "")

    baseline["5"] = ("completed", "inferred", "plan.md ready") if plan_done else ("idle", "idle", "")

    if no_visuals:
        baseline["5.5"] = ("skipped", "inferred", "Skipped via --no-visuals")
    elif arch_exists and (phase6_done or phase7_done):
        baseline["5.5"] = ("completed", "inferred", "Visuals approved & downstream started")
    elif arch_exists:
        baseline["5.5"] = ("waiting_approval", "inferred", "Awaiting Visual Gate sign-off")
    else:
        baseline["5.5"] = ("idle", "idle", "")

    if no_optionals:
        baseline["6"] = ("skipped", "inferred", "Skipped via --no-optionals")
    elif phase6_done:
        baseline["6"] = ("completed", "inferred", "Checklists complete")
    else:
        baseline["6"] = ("idle", "idle", "")

    baseline["7"] = (
        ("completed", "inferred", f"{tasks_progress.total} tasks defined")
        if phase7_done
        else ("idle", "idle", "")
    )

    if no_optionals:
        baseline["8"] = ("skipped", "inferred", "Skipped via --no-optionals")
    elif phase8_done:
        baseline["8"] = ("completed", "inferred", "Analysis cleared & execution started")
    else:
        baseline["8"] = ("idle", "idle", "")

    if phase9_done:
        baseline["9"] = (
            "completed",
            "inferred",
            f"{tasks_progress.completed}/{tasks_progress.total} tasks done (100%)",
        )
    elif tasks_progress.completed > 0:
        baseline["9"] = (
            "in_progress",
            "inferred",
            f"{tasks_progress.completed}/{tasks_progress.total} tasks done ({tasks_progress.percent}%)",
        )
    else:
        baseline["9"] = ("idle", "idle", "")

    if no_optionals:
        baseline["10"] = ("skipped", "inferred", "Skipped via --no-optionals")
    elif phase9_done and (pr.state in {"open", "merged"} or telemetry_phase10_done):
        baseline["10"] = ("completed", "inferred", "Converged before PR")
    else:
        baseline["10"] = ("idle", "idle", "")

    if pr.state == "merged":
        baseline["11"] = ("completed", "inferred", f"PR #{pr.number} merged" if pr.number else "PR merged")
    elif pr.state == "open":
        if not watch_ci:
            baseline["11"] = ("completed", "inferred", f"PR #{pr.number} open" if pr.number else "PR open")
        elif pr.ci_rollup == "passing":
            baseline["11"] = ("completed", "inferred", f"PR #{pr.number} CI passing" if pr.number else "CI passing")
        else:
            baseline["11"] = (
                "in_progress",
                "inferred",
                f"PR #{pr.number} CI {pr.ci_rollup}" if pr.number else f"CI {pr.ci_rollup}",
            )
    else:
        baseline["11"] = ("idle", "idle", "")

    # Supersession check: Phase 5.5 waiting_approval telemetry is superseded once Phase 6/7 artifacts exist.
    waiting_approval_superseded = (
        matched_run is not None
        and matched_run.status == "waiting_approval"
        and matched_run.current_phase == "5.5"
        and (phase6_done or phase7_done)
    )
    if waiting_approval_superseded:
        matched_run = None

    telemetry_summary: TelemetrySummary | None = None
    stale = False
    if matched_run is not None:
        age_seconds = max(0.0, (now - matched_run.heartbeat_at).total_seconds())
        stale = _is_run_stale(matched_run, now)
        telemetry_summary = TelemetrySummary(
            run_id=matched_run.run_id,
            status=matched_run.status,
            stale=stale,
            heartbeat_age_minutes=int(age_seconds // 60),
            flags=list(matched_run.flags),
            current_phase=matched_run.current_phase,
            heartbeat_at=matched_run.heartbeat_at,
        )

    scope_phases: set[PhaseId] = (
        {"0", "1", "2"} if (matched_run is not None and matched_run.feature_dir == "") else set(PHASE_IDS)
    )

    phases: list[PhaseSnapshot] = []
    for phase_id, label, optional_gate in PHASE_METADATA:
        base_status, base_source, base_detail = baseline[phase_id]
        status: PhaseDisplayStatus = base_status
        source: PhaseSource = base_source
        detail = base_detail
        updated_at: datetime | None = None

        if matched_run is not None and phase_id in scope_phases:
            rec = matched_run.phase_records.get(phase_id)
            if stale:
                # Only current_phase displays "stale" unless already completed on disk.
                if phase_id == matched_run.current_phase and base_status != "completed":
                    status = "stale"
                    source = "telemetry"
                    detail = rec.note if (rec and rec.note) else base_detail
                    updated_at = rec.updated_at if rec else matched_run.heartbeat_at
            elif rec is not None:
                if phase_id == "5.5" and rec.status == "waiting_approval" and (phase6_done or phase7_done):
                    pass
                else:
                    status = rec.status
                    source = "telemetry"
                    detail = rec.note if rec.note else base_detail
                    updated_at = rec.updated_at

        phases.append(
            PhaseSnapshot(
                id=phase_id,
                label=label,
                optional_gate=optional_gate,
                status=status,
                source=source,
                detail=detail,
                updated_at=updated_at,
            )
        )

    return phases, telemetry_summary


def build_empty_phases() -> list[PhaseSnapshot]:
    """Return 13 ``idle`` phases for onboarding when no valid repository is selected."""
    return [
        PhaseSnapshot(
            id=phase_id,
            label=label,
            optional_gate=optional_gate,
            status="idle",
            source="idle",
            detail="",
            updated_at=None,
        )
        for phase_id, label, optional_gate in PHASE_METADATA
    ]


def build_spec_kit_status(
    repo_root: Path,
    git_summary: GitSummary,
    *,
    override_feature_dir: str | None = None,
) -> SpecKitStatus:
    """Inspect ``.specify/`` initialization and resolve the active feature directory."""
    initialized = (repo_root / ".specify").is_dir()
    active_feature_dir, feature_source, available_features = resolve_feature_dir(
        repo_root,
        git_summary.branch,
        override_feature_dir=override_feature_dir,
    )
    return SpecKitStatus(
        initialized=initialized,
        active_feature_dir=active_feature_dir,
        feature_source=feature_source,
        available_features=available_features,
    )
