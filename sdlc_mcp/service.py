"""Async service layer coordinating store persistence, inference, and off-loop git/gh."""

from __future__ import annotations

import re
from pathlib import Path

import anyio

from sdlc_mcp.command_builder import build_command as build_cli_command
from sdlc_mcp.git_gh import GitGhInspector
from sdlc_mcp.inference import (
    build_artifacts,
    build_empty_phases,
    build_spec_kit_status,
    infer_phases,
    parse_tasks_progress,
    resolve_default_repo,
)
from sdlc_mcp.models import (
    ClearTelemetryResult,
    CockpitSnapshot,
    CommandBuildResult,
    DeletePresetResult,
    GitSummary,
    LauncherConfig,
    LaunchTarget,
    MAX_PROMPT_FILE_CHARS,
    PhaseId,
    PhaseStatus,
    PrSummary,
    RecordLaunchResult,
    ReportPhaseResult,
    SavePresetResult,
    SelectRepoResult,
    SpecKitStatus,
    StoreState,
    TasksProgress,
    ViewHint,
    enforce_snapshot_budget,
    truncate_launch_preview,
    utc_now,
)
from sdlc_mcp.store import JsonStateStore, resolve_data_dir

_RUN_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")


def _has_control_chars(text: str, *, allow_whitespace_controls: bool) -> bool:
    for ch in text:
        code = ord(ch)
        if code == 127:
            return True
        if code < 32:
            if allow_whitespace_controls and ch in ("\n", "\r", "\t"):
                continue
            return True
    return False


def validate_repo_directory(repo_path: str) -> tuple[Path | None, str | None]:
    """Validate and resolve a user-supplied repository directory path safely."""
    raw = repo_path.strip()
    if not raw:
        return None, "Repository path cannot be empty."
    if _has_control_chars(raw, allow_whitespace_controls=False):
        return None, "Repository path contains invalid control characters."
    candidate = Path(raw).expanduser()
    if ".." in candidate.parts:
        return None, "Repository path must not contain '..' traversal segments."
    try:
        resolved = candidate.resolve()
    except OSError as exc:
        return None, f"Invalid repository path: {exc}"
    if not resolved.exists() or not resolved.is_dir():
        return None, f"Repository directory does not exist: {raw}"
    return resolved, None


class SdlcManagerService:
    """Business logic orchestrator backing MCP entrypoint, model, and app-only tools."""

    def __init__(
        self,
        store: JsonStateStore | None = None,
        git_gh: GitGhInspector | None = None,
    ) -> None:
        self._store = store or JsonStateStore(resolve_data_dir())
        self._git_gh = git_gh or GitGhInspector()

    @property
    def store(self) -> JsonStateStore:
        return self._store

    def _build_onboarding_snapshot(
        self,
        state: StoreState,
        *,
        view_hint: ViewHint,
        initial_preset_id: str | None,
        repo_error: str | None,
        active_repo: str | None,
    ) -> CockpitSnapshot:
        snapshot = CockpitSnapshot(
            generated_at=utc_now(),
            view_hint=view_hint,
            initial_preset_id=initial_preset_id,
            active_repo=active_repo,
            repo_valid=False,
            repo_error=repo_error,
            spec_kit=SpecKitStatus(initialized=False),
            phases=build_empty_phases(),
            tasks_progress=TasksProgress(),
            artifacts=[],
            git=GitSummary(is_git_repo=False),
            pr=PrSummary(state="none"),
            telemetry=None,
            recent_repos=list(state.recent_repos),
            presets=list(state.presets),
            recent_launches=[truncate_launch_preview(item) for item in state.recent_launches[:5]],
        )
        return enforce_snapshot_budget(snapshot)

    def _resolve_initial_preset_id(self, state: StoreState, preset_name: str | None) -> str | None:
        if not preset_name or not preset_name.strip():
            return None
        target = preset_name.strip().casefold()
        for preset in state.presets:
            if preset.name.casefold() == target:
                return preset.id
        return None

    def _inspect_repo_sync(
        self,
        resolved_repo: Path,
        state: StoreState,
        *,
        feature_dir: str | None,
        view_hint: ViewHint,
        initial_preset_id: str | None,
        refresh_pr: bool,
    ) -> CockpitSnapshot:
        git_summary, pr_summary = self._git_gh.inspect(resolved_repo, refresh_pr=refresh_pr)
        spec_kit = build_spec_kit_status(resolved_repo, git_summary, override_feature_dir=feature_dir)
        active_feature_dir = spec_kit.active_feature_dir
        tasks_progress = (
            parse_tasks_progress(resolved_repo / active_feature_dir / "tasks.md")
            if active_feature_dir
            else TasksProgress()
        )
        artifacts = build_artifacts(resolved_repo, active_feature_dir)
        phases, telemetry = infer_phases(
            resolved_repo,
            active_feature_dir,
            tasks_progress,
            pr_summary,
            runs=state.runs,
        )
        snapshot = CockpitSnapshot(
            generated_at=utc_now(),
            view_hint=view_hint,
            initial_preset_id=initial_preset_id,
            active_repo=str(resolved_repo),
            repo_valid=True,
            repo_error=None,
            spec_kit=spec_kit,
            phases=phases,
            tasks_progress=tasks_progress,
            artifacts=artifacts,
            git=git_summary,
            pr=pr_summary,
            telemetry=telemetry,
            recent_repos=list(state.recent_repos),
            presets=list(state.presets),
            recent_launches=list(state.recent_launches),
        )
        return enforce_snapshot_budget(snapshot)

    async def get_snapshot(
        self,
        *,
        repo_path: str | None = None,
        feature_dir: str | None = None,
        view_hint: ViewHint = "cockpit",
        preset_name: str | None = None,
        refresh_pr: bool = False,
    ) -> CockpitSnapshot:
        """Assemble a bounded ``CockpitSnapshot`` offloading git/gh subprocesses off the event loop."""
        state = await anyio.to_thread.run_sync(self._store.load)
        initial_preset_id = self._resolve_initial_preset_id(state, preset_name)

        if repo_path is not None:
            resolved_repo, repo_err = validate_repo_directory(repo_path)
            if resolved_repo is None:
                return self._build_onboarding_snapshot(
                    state,
                    view_hint=view_hint,
                    initial_preset_id=initial_preset_id,
                    repo_error=repo_err,
                    active_repo=state.active_repo,
                )
        else:
            resolved_repo, repo_err = resolve_default_repo(state.active_repo)
            if resolved_repo is None:
                return self._build_onboarding_snapshot(
                    state,
                    view_hint=view_hint,
                    initial_preset_id=initial_preset_id,
                    repo_error=repo_err,
                    active_repo=None,
                )

        return await anyio.to_thread.run_sync(
            lambda: self._inspect_repo_sync(
                resolved_repo,
                state,
                feature_dir=feature_dir,
                view_hint=view_hint,
                initial_preset_id=initial_preset_id,
                refresh_pr=refresh_pr,
            )
        )

    async def select_repo(self, repo_path: str, *, feature_dir: str | None = None) -> SelectRepoResult:
        """Validate and persist a new active repository without corrupting prior state on failure."""
        resolved_repo, repo_err = validate_repo_directory(repo_path)
        if resolved_repo is None:
            state = await anyio.to_thread.run_sync(self._store.load)
            err_snapshot = self._build_onboarding_snapshot(
                state,
                view_hint="cockpit",
                initial_preset_id=None,
                repo_error=repo_err,
                active_repo=state.active_repo,
            )
            return SelectRepoResult(
                ok=False,
                error_code="invalid_repo_path",
                error_message=repo_err,
                snapshot=err_snapshot,
            )

        canonical = str(resolved_repo)
        state = await anyio.to_thread.run_sync(lambda: self._store.select_repo(canonical))
        snapshot = await anyio.to_thread.run_sync(
            lambda: self._inspect_repo_sync(
                resolved_repo,
                state,
                feature_dir=feature_dir,
                view_hint="cockpit",
                initial_preset_id=None,
                refresh_pr=False,
            )
        )
        return SelectRepoResult(ok=True, snapshot=snapshot)

    async def save_preset(
        self,
        name: str,
        config: LauncherConfig,
        *,
        preset_id: str | None = None,
    ) -> SavePresetResult:
        """Validate and persist a launcher preset under cross-process lock."""
        if _has_control_chars(config.prompt_text, allow_whitespace_controls=True):
            state = await anyio.to_thread.run_sync(self._store.load)
            return SavePresetResult(
                ok=False,
                error_code="invalid_config",
                error_message="Prompt text contains NUL or unsupported control characters.",
                presets=list(state.presets),
            )
        if _has_control_chars(config.prompt_file, allow_whitespace_controls=False):
            state = await anyio.to_thread.run_sync(self._store.load)
            return SavePresetResult(
                ok=False,
                error_code="invalid_config",
                error_message="Prompt file path contains NUL or control characters.",
                presets=list(state.presets),
            )
        if len(config.prompt_file.strip()) > MAX_PROMPT_FILE_CHARS:
            state = await anyio.to_thread.run_sync(self._store.load)
            return SavePresetResult(
                ok=False,
                error_code="invalid_config",
                error_message=f"Prompt file path exceeds {MAX_PROMPT_FILE_CHARS} characters.",
                presets=list(state.presets),
            )

        ok, err_code, err_msg, preset, presets = await anyio.to_thread.run_sync(
            lambda: self._store.save_preset(name, config, preset_id=preset_id)
        )
        return SavePresetResult(
            ok=ok,
            error_code=err_code,
            error_message=err_msg,
            preset=preset,
            presets=presets,
        )

    async def delete_preset(self, preset_id: str) -> DeletePresetResult:
        """Delete a launcher preset by ID."""
        deleted, deleted_id, presets = await anyio.to_thread.run_sync(
            lambda: self._store.delete_preset(preset_id)
        )
        return DeletePresetResult(
            ok=True,
            deleted=deleted,
            deleted_id=deleted_id,
            presets=presets,
        )

    async def build_command(
        self,
        config: LauncherConfig,
        *,
        repo_path: str | None = None,
    ) -> CommandBuildResult:
        """Normalize flags, validate prompt file containment, and format ``/e2e-sdlc`` command."""
        target_repo: Path | None = None
        if repo_path is not None:
            resolved, _ = validate_repo_directory(repo_path)
            target_repo = resolved
        else:
            state = await anyio.to_thread.run_sync(self._store.load)
            target_repo, _ = resolve_default_repo(state.active_repo)

        spec_kit_initialized = bool(target_repo is not None and (target_repo / ".specify").is_dir())
        return build_cli_command(
            config,
            repo_path=target_repo,
            spec_kit_initialized=spec_kit_initialized,
        )

    async def record_launch(
        self,
        repo_path: str | None,
        command: str,
        target: LaunchTarget,
    ) -> RecordLaunchResult:
        """Record a launched or copied ``/e2e-sdlc`` command in persistent history."""
        clean_command = command.strip()
        if not clean_command or _has_control_chars(clean_command, allow_whitespace_controls=False):
            state = await anyio.to_thread.run_sync(self._store.load)
            return RecordLaunchResult(
                ok=False,
                error_code="invalid_config",
                error_message="Launch command must be a non-empty single-line string without control characters.",
                launch=None,
                recent_launches=[truncate_launch_preview(item) for item in state.recent_launches[:5]],
            )

        effective_repo = ""
        if repo_path:
            resolved, _ = validate_repo_directory(repo_path)
            effective_repo = str(resolved) if resolved is not None else repo_path.strip()
        else:
            state = await anyio.to_thread.run_sync(self._store.load)
            effective_repo = state.active_repo or ""

        record, launches = await anyio.to_thread.run_sync(
            lambda: self._store.record_launch(effective_repo, clean_command, target)
        )
        return RecordLaunchResult(
            ok=True,
            launch=truncate_launch_preview(record),
            recent_launches=[truncate_launch_preview(item) for item in launches[:5]],
        )

    async def clear_stale_telemetry(
        self,
        *,
        repo_path: str | None = None,
        run_id: str | None = None,
    ) -> ClearTelemetryResult:
        """Dismiss matching telemetry runs and return the refreshed ``CockpitSnapshot``."""
        target_repo_str: str | None = None
        if repo_path is not None:
            resolved, _ = validate_repo_directory(repo_path)
            if resolved is not None:
                target_repo_str = str(resolved)
        elif run_id is None:
            state = await anyio.to_thread.run_sync(self._store.load)
            target_repo_str = state.active_repo

        cleared = await anyio.to_thread.run_sync(
            lambda: self._store.clear_telemetry(repo_path=target_repo_str, run_id=run_id)
        )
        snapshot = await self.get_snapshot(repo_path=repo_path, refresh_pr=False)
        return ClearTelemetryResult(ok=True, cleared_count=cleared, snapshot=snapshot)

    async def report_phase(
        self,
        *,
        repo_path: str,
        phase: PhaseId,
        status: PhaseStatus,
        run_id: str | None = None,
        feature_dir: str | None = None,
        flags: list[str] | None = None,
        note: str = "",
    ) -> ReportPhaseResult:
        """Validate and persist live phase telemetry reported by an executing agent."""
        resolved_repo, repo_err = validate_repo_directory(repo_path)
        if resolved_repo is None:
            return ReportPhaseResult(
                ok=False,
                error_code="invalid_repo_path",
                error_message=repo_err,
                heartbeat_at=utc_now(),
            )

        clean_run_id: str | None = None
        if run_id is not None and run_id.strip():
            clean_run_id = run_id.strip()
            if not _RUN_ID_RE.fullmatch(clean_run_id):
                return ReportPhaseResult(
                    ok=False,
                    error_code="invalid_config",
                    error_message="run_id must be 1..80 characters of [A-Za-z0-9._:-].",
                    repo_path=str(resolved_repo),
                    heartbeat_at=utc_now(),
                )

        clean_feature_dir = ""
        if feature_dir is not None and feature_dir.strip():
            raw_feat = feature_dir.strip().replace("\\", "/")
            if _has_control_chars(raw_feat, allow_whitespace_controls=False):
                return ReportPhaseResult(
                    ok=False,
                    error_code="invalid_config",
                    error_message="feature_dir contains invalid control characters.",
                    repo_path=str(resolved_repo),
                    heartbeat_at=utc_now(),
                )
            feat_candidate = Path(raw_feat)
            if ".." in feat_candidate.parts:
                return ReportPhaseResult(
                    ok=False,
                    error_code="invalid_config",
                    error_message="feature_dir must not contain '..' traversal segments.",
                    repo_path=str(resolved_repo),
                    heartbeat_at=utc_now(),
                )
            if feat_candidate.is_absolute():
                try:
                    resolved_feat = feat_candidate.resolve()
                except OSError:
                    return ReportPhaseResult(
                        ok=False,
                        error_code="invalid_config",
                        error_message="Invalid absolute feature_dir path.",
                        repo_path=str(resolved_repo),
                        heartbeat_at=utc_now(),
                    )
                if not resolved_feat.is_relative_to(resolved_repo):
                    return ReportPhaseResult(
                        ok=False,
                        error_code="invalid_config",
                        error_message="feature_dir must stay inside repo_path.",
                        repo_path=str(resolved_repo),
                        heartbeat_at=utc_now(),
                    )
                clean_feature_dir = resolved_feat.relative_to(resolved_repo).as_posix()
            else:
                clean_feature_dir = raw_feat.strip("/")

        clean_flags = [f.strip() for f in flags if f and f.strip()] if flags is not None else None
        canonical_repo = str(resolved_repo)
        run = await anyio.to_thread.run_sync(
            lambda: self._store.upsert_phase_report(
                repo_path=canonical_repo,
                phase=phase,
                status=status,
                run_id=clean_run_id,
                feature_dir=clean_feature_dir,
                flags=clean_flags,
                note=note,
            )
        )
        return ReportPhaseResult(
            ok=True,
            run_id=run.run_id,
            run_status=run.status,
            repo_path=canonical_repo,
            feature_dir=run.feature_dir,
            phase=phase,
            status=status,
            heartbeat_at=run.heartbeat_at,
        )
