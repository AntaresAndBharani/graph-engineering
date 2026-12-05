"""Cross-process atomic JSON state persistence for ``sdlc_mcp``."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TypeVar

from pydantic import ValidationError

from sdlc_mcp.models import (
    ErrorCode,
    LauncherConfig,
    LauncherPreset,
    LaunchRecord,
    LaunchTarget,
    MAX_NOTE_CHARS,
    MAX_PRESETS,
    MAX_PRESET_NAME_CHARS,
    MAX_PROMPT_FILE_CHARS,
    MAX_PROMPT_TEXT_CHARS,
    MAX_RECENT_LAUNCHES,
    MAX_RECENT_REPOS,
    MAX_RUNS,
    PhaseId,
    PhaseRecord,
    PhaseStatus,
    RepoEntry,
    RunStatus,
    StoreState,
    TelemetryRun,
    utc_now,
)

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

_T = TypeVar("_T")
_SLUG_RE = re.compile(r"[^a-z0-9]+")
_TRANSIENT_WINERRORS = frozenset({5, 32})


def default_data_dir() -> Path:
    """Return the default persistent storage directory under the user's config root."""
    return Path.home() / ".config" / "swarm-dev-core" / "e2e-sdlc"


def resolve_data_dir(data_dir: str | Path | None = None) -> Path:
    """Resolve the persistent store directory, falling back when unset or literal ``${...}``."""
    if data_dir is None:
        raw = os.environ.get("SDLC_MCP_DATA_DIR", "")
    else:
        raw = str(data_dir)
    stripped = raw.strip()
    if not stripped or "${" in stripped:
        return default_data_dir().resolve()
    return Path(stripped).expanduser().resolve()


def sanitize_prompt_text(text: str) -> str:
    """Remove disallowed control characters (preserving newlines/tabs) and cap length."""
    cleaned = "".join(
        ch for ch in text if (ord(ch) >= 32 and ord(ch) != 127) or ch in ("\n", "\r", "\t")
    )
    return cleaned[:MAX_PROMPT_TEXT_CHARS]


def sanitize_prompt_file(path_text: str) -> str:
    """Remove control characters from a prompt file path and cap length."""
    cleaned = "".join(ch for ch in path_text if ord(ch) >= 32 and ord(ch) != 127)
    return cleaned.strip()[:MAX_PROMPT_FILE_CHARS]


def normalize_persisted_config(config: LauncherConfig) -> LauncherConfig:
    """Normalize flags and sanitize/bound prompt fields for durable preset storage."""
    boost = False if config.mode == "no_optionals" else config.boost
    council = False if config.mode == "no_optionals" else config.council
    return config.model_copy(
        update={
            "boost": boost,
            "council": council,
            "prompt_text": sanitize_prompt_text(config.prompt_text),
            "prompt_file": sanitize_prompt_file(config.prompt_file),
        }
    )


def slugify_preset_id(name: str, existing_ids: set[str]) -> str:
    """Generate a unique slug identifier matching ``^[a-z0-9-]{1,64}$``."""
    base = _SLUG_RE.sub("-", name.lower()).strip("-") or "preset"
    base = base[:64].strip("-") or "preset"
    if base not in existing_ids:
        return base
    counter = 2
    while True:
        suffix = f"-{counter}"
        candidate = f"{base[: 64 - len(suffix)].rstrip('-') or 'preset'}{suffix}"
        if candidate not in existing_ids:
            return candidate
        counter += 1


def _derive_run_status(phase: PhaseId, status: PhaseStatus) -> RunStatus:
    if status == "failed":
        return "failed"
    if status == "waiting_approval":
        return "waiting_approval"
    if phase == "11" and status == "completed":
        return "completed"
    return "running"


def _is_retryable_replace_error(exc: OSError) -> bool:
    if isinstance(exc, PermissionError):
        return True
    return getattr(exc, "winerror", None) in _TRANSIENT_WINERRORS


def _replace_with_retries(src: Path, dst: Path, *, max_retries: int = 5) -> None:
    """Atomically replace ``dst`` with ``src``, retrying transient Windows sharing/access locks."""
    for attempt in range(max_retries + 1):
        try:
            os.replace(src, dst)
            return
        except OSError as exc:
            if not _is_retryable_replace_error(exc) or attempt >= max_retries:
                raise
            time.sleep(0.02 * (attempt + 1))


def _write_backup_file(path: Path, payload: bytes) -> None:
    """Persist backup bytes to ``state.json.bak`` and flush to disk."""
    with open(path, "wb") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())


class JsonStateStore:
    """Thread-safe and cross-process locked JSON persistence store for ``state.json``."""

    def __init__(self, data_dir: str | Path | None = None, *, lock_timeout_seconds: float = 10.0) -> None:
        self.data_dir = resolve_data_dir(data_dir)
        self.state_path = self.data_dir / "state.json"
        self.backup_path = self.data_dir / "state.json.bak"
        self.lock_path = self.data_dir / "state.json.lock"
        self._lock_timeout = lock_timeout_seconds
        self._thread_lock = threading.RLock()
        self._lock_depth = 0
        self._lock_fd: int | None = None

    @contextmanager
    def _locked(self) -> Iterator[None]:
        """Acquire intra-process RLock and cross-process ``state.json.lock`` reentrantly."""
        with self._thread_lock:
            if self._lock_depth == 0:
                self.data_dir.mkdir(parents=True, exist_ok=True)
                self._lock_fd = self._acquire_file_lock()
            self._lock_depth += 1
            try:
                yield
            finally:
                self._lock_depth -= 1
                if self._lock_depth == 0 and self._lock_fd is not None:
                    self._release_file_lock(self._lock_fd)
                    self._lock_fd = None

    def _acquire_file_lock(self) -> int:
        flags = os.O_CREAT | os.O_RDWR
        fd = os.open(self.lock_path, flags, 0o600)
        deadline = time.monotonic() + self._lock_timeout
        try:
            while True:
                try:
                    if sys.platform == "win32":
                        os.lseek(fd, 0, os.SEEK_SET)
                        if os.fstat(fd).st_size == 0:
                            os.write(fd, b"\0")
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    else:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return fd
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(
                            f"Timed out waiting for cross-process lock: {self.lock_path}"
                        ) from exc
                    time.sleep(0.01)
        except BaseException:
            os.close(fd)
            raise

    def _release_file_lock(self, fd: int) -> None:
        try:
            if sys.platform == "win32":
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _try_parse_file(self, path: Path) -> StoreState | None:
        if not path.is_file():
            return None
        try:
            raw_text = path.read_text(encoding="utf-8")
            raw_data = json.loads(raw_text)
            state = StoreState.model_validate(raw_data)
            return self._enforce_caps(state)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValidationError):
            return None

    def _enforce_caps(self, state: StoreState) -> StoreState:
        recent_repos = sorted(state.recent_repos, key=lambda r: r.last_opened_at, reverse=True)[:MAX_RECENT_REPOS]
        presets = [
            preset.model_copy(
                update={
                    "name": preset.name.strip()[:MAX_PRESET_NAME_CHARS],
                    "config": normalize_persisted_config(preset.config),
                }
            )
            for preset in state.presets[:MAX_PRESETS]
        ]
        runs = sorted(state.runs, key=lambda r: r.heartbeat_at, reverse=True)[:MAX_RUNS]
        recent_launches = sorted(
            state.recent_launches, key=lambda item: item.launched_at, reverse=True
        )[:MAX_RECENT_LAUNCHES]
        return state.model_copy(
            update={
                "recent_repos": recent_repos,
                "presets": presets,
                "runs": runs,
                "recent_launches": recent_launches,
            }
        )

    def _read_state_unlocked(self) -> StoreState:
        primary = self._try_parse_file(self.state_path)
        if primary is not None:
            return primary
        backup = self._try_parse_file(self.backup_path)
        if backup is not None:
            return backup
        return StoreState()

    def _write_state_unlocked(self, state: StoreState) -> StoreState:
        capped = self._enforce_caps(state)
        payload = capped.model_dump_json(indent=2).encode("utf-8")

        # Preserve last known-good state in .bak before replacing state.json.
        if self._try_parse_file(self.state_path) is not None:
            try:
                _write_backup_file(self.backup_path, self.state_path.read_bytes())
            except OSError:
                pass

        tmp_fd, tmp_name = tempfile.mkstemp(prefix="state.", suffix=".tmp", dir=self.data_dir)
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(tmp_fd, "wb") as tmp_file:
                tmp_file.write(payload)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            _replace_with_retries(tmp_path, self.state_path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

        # Refresh .bak with the committed state so even a single write has recovery coverage.
        try:
            _write_backup_file(self.backup_path, payload)
        except OSError:
            pass
        return capped

    def load(self) -> StoreState:
        """Read and validate the latest persisted state from disk under lock."""
        with self._locked():
            return self._read_state_unlocked()

    def mutate(self, fn: Callable[[StoreState], tuple[StoreState, _T]]) -> _T:
        """Execute a read-modify-write cycle atomically under cross-process lock."""
        with self._locked():
            current = self._read_state_unlocked()
            updated, result = fn(current)
            self._write_state_unlocked(updated)
            return result

    def select_repo(self, canonical_repo_path: str) -> StoreState:
        """Persist ``active_repo`` and promote it in MRU ``recent_repos`` (max 10)."""
        now = utc_now()
        repo_name = Path(canonical_repo_path).name or canonical_repo_path

        def _update(state: StoreState) -> tuple[StoreState, StoreState]:
            filtered = [entry for entry in state.recent_repos if entry.path != canonical_repo_path]
            new_entry = RepoEntry(path=canonical_repo_path, name=repo_name, last_opened_at=now)
            updated = state.model_copy(
                update={
                    "active_repo": canonical_repo_path,
                    "recent_repos": [new_entry, *filtered][:MAX_RECENT_REPOS],
                }
            )
            return updated, updated

        return self.mutate(_update)

    def save_preset(
        self,
        name: str,
        config: LauncherConfig,
        *,
        preset_id: str | None = None,
    ) -> tuple[bool, ErrorCode | None, str | None, LauncherPreset | None, list[LauncherPreset]]:
        """Create or update a named ``LauncherPreset`` atomically under lock."""
        clean_name = name.strip()
        if not clean_name:
            current = self.load()
            return False, "preset_name_empty", "Preset name cannot be empty.", None, list(current.presets)
        if len(clean_name) > MAX_PRESET_NAME_CHARS:
            current = self.load()
            return (
                False,
                "invalid_config",
                f"Preset name exceeds {MAX_PRESET_NAME_CHARS} characters.",
                None,
                list(current.presets),
            )

        normalized_config = normalize_persisted_config(config)
        clean_id = preset_id.strip() if preset_id else None
        lower_name = clean_name.casefold()
        now = utc_now()

        with self._locked():
            state = self._read_state_unlocked()
            presets = list(state.presets)
            existing_by_name = next((p for p in presets if p.name.casefold() == lower_name), None)

            if clean_id:
                existing_by_id_idx = next((idx for idx, p in enumerate(presets) if p.id == clean_id), None)
                if existing_by_name is not None and existing_by_name.id != clean_id:
                    return (
                        False,
                        "preset_name_conflict",
                        f"A preset named '{existing_by_name.name}' already exists.",
                        None,
                        presets,
                    )
                if existing_by_id_idx is not None:
                    existing = presets[existing_by_id_idx]
                    updated_preset = existing.model_copy(
                        update={
                            "name": clean_name,
                            "config": normalized_config,
                            "updated_at": now,
                        }
                    )
                    presets[existing_by_id_idx] = updated_preset
                    committed = self._write_state_unlocked(state.model_copy(update={"presets": presets}))
                    return True, None, None, updated_preset, list(committed.presets)

                # Creating with explicit ID when not yet present
                if len(presets) >= MAX_PRESETS:
                    return (
                        False,
                        "max_presets_reached",
                        f"Maximum of {MAX_PRESETS} saved presets reached.",
                        None,
                        presets,
                    )
                existing_ids = {p.id for p in presets}
                new_id = clean_id if re.fullmatch(r"[a-z0-9-]{1,64}", clean_id) and clean_id not in existing_ids else slugify_preset_id(clean_name, existing_ids)
                created = LauncherPreset(
                    id=new_id,
                    name=clean_name,
                    config=normalized_config,
                    created_at=now,
                    updated_at=now,
                )
                presets.append(created)
                committed = self._write_state_unlocked(state.model_copy(update={"presets": presets}))
                return True, None, None, created, list(committed.presets)

            # No preset_id given: update case-insensitive name match in place or append new
            if existing_by_name is not None:
                idx = next(i for i, p in enumerate(presets) if p.id == existing_by_name.id)
                updated_preset = existing_by_name.model_copy(
                    update={
                        "name": clean_name,
                        "config": normalized_config,
                        "updated_at": now,
                    }
                )
                presets[idx] = updated_preset
                committed = self._write_state_unlocked(state.model_copy(update={"presets": presets}))
                return True, None, None, updated_preset, list(committed.presets)

            if len(presets) >= MAX_PRESETS:
                return (
                    False,
                    "max_presets_reached",
                    f"Maximum of {MAX_PRESETS} saved presets reached.",
                    None,
                    presets,
                )

            new_id = slugify_preset_id(clean_name, {p.id for p in presets})
            created = LauncherPreset(
                id=new_id,
                name=clean_name,
                config=normalized_config,
                created_at=now,
                updated_at=now,
            )
            presets.append(created)
            committed = self._write_state_unlocked(state.model_copy(update={"presets": presets}))
            return True, None, None, created, list(committed.presets)

    def delete_preset(self, preset_id: str) -> tuple[bool, str, list[LauncherPreset]]:
        """Remove a preset by ID atomically under lock."""
        clean_id = preset_id.strip()
        with self._locked():
            state = self._read_state_unlocked()
            remaining = [p for p in state.presets if p.id != clean_id]
            deleted = len(remaining) != len(state.presets)
            if not deleted:
                return False, clean_id, list(state.presets)
            committed = self._write_state_unlocked(state.model_copy(update={"presets": remaining}))
            return True, clean_id, list(committed.presets)

    def record_launch(
        self,
        repo_path: str,
        command: str,
        target: LaunchTarget,
    ) -> tuple[LaunchRecord, list[LaunchRecord]]:
        """Append a launch event to ``recent_launches`` (capped at 25)."""
        now = utc_now()
        record = LaunchRecord(
            id=f"launch-{uuid.uuid4().hex[:12]}",
            repo_path=repo_path,
            command=command,
            target=target,
            launched_at=now,
        )

        def _update(state: StoreState) -> tuple[StoreState, list[LaunchRecord]]:
            launches = [record, *state.recent_launches][:MAX_RECENT_LAUNCHES]
            updated = state.model_copy(update={"recent_launches": launches})
            return updated, launches

        launches = self.mutate(_update)
        return record, launches

    def upsert_phase_report(
        self,
        *,
        repo_path: str,
        phase: PhaseId,
        status: PhaseStatus,
        run_id: str | None = None,
        feature_dir: str = "",
        flags: list[str] | None = None,
        note: str = "",
    ) -> TelemetryRun:
        """Create or update a ``TelemetryRun`` with live phase telemetry under lock."""
        now = utc_now()
        clean_note = note[:MAX_NOTE_CHARS]

        with self._locked():
            state = self._read_state_unlocked()
            runs = list(state.runs)
            target_idx: int | None = None

            if run_id:
                target_idx = next((i for i, r in enumerate(runs) if r.run_id == run_id), None)
            else:
                starting_new_run = phase == "0" and status == "in_progress"
                if not starting_new_run:
                    active_statuses = {"running", "waiting_approval"}
                    target_idx = next(
                        (
                            i
                            for i, r in enumerate(runs)
                            if not r.dismissed
                            and r.repo_path == repo_path
                            and r.status in active_statuses
                            and (r.feature_dir == feature_dir or (r.feature_dir == "" and feature_dir != ""))
                        ),
                        None,
                    )

            derived_status = _derive_run_status(phase, status)
            phase_record = PhaseRecord(status=status, note=clean_note, updated_at=now)

            if target_idx is not None:
                existing = runs.pop(target_idx)
                records = dict(existing.phase_records)
                records[phase] = phase_record
                updated_run = existing.model_copy(
                    update={
                        "feature_dir": feature_dir if feature_dir else existing.feature_dir,
                        "flags": list(flags) if flags is not None else list(existing.flags),
                        "current_phase": phase,
                        "status": derived_status,
                        "heartbeat_at": now,
                        "dismissed": False,
                        "phase_records": records,
                    }
                )
            else:
                resolved_run_id = run_id or f"run-{now.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"
                updated_run = TelemetryRun(
                    run_id=resolved_run_id,
                    repo_path=repo_path,
                    feature_dir=feature_dir,
                    flags=list(flags) if flags is not None else [],
                    current_phase=phase,
                    status=derived_status,
                    started_at=now,
                    heartbeat_at=now,
                    dismissed=False,
                    phase_records={phase: phase_record},
                )

            runs = [updated_run, *runs][:MAX_RUNS]
            self._write_state_unlocked(state.model_copy(update={"runs": runs}))
            return updated_run

    def clear_telemetry(self, *, repo_path: str | None = None, run_id: str | None = None) -> int:
        """Mark matching non-dismissed telemetry runs as ``dismissed=True``."""
        with self._locked():
            state = self._read_state_unlocked()
            cleared = 0
            updated_runs: list[TelemetryRun] = []
            for run in state.runs:
                if run.dismissed:
                    updated_runs.append(run)
                    continue
                matches_run = run_id is not None and run.run_id == run_id
                matches_repo = repo_path is None or run.repo_path == repo_path
                should_dismiss = matches_run if run_id is not None else matches_repo
                if should_dismiss and (run_id is None or repo_path is None or run.repo_path == repo_path):
                    cleared += 1
                    updated_runs.append(run.model_copy(update={"dismissed": True}))
                else:
                    updated_runs.append(run)

            if cleared > 0:
                self._write_state_unlocked(state.model_copy(update={"runs": updated_runs}))
            return cleared
