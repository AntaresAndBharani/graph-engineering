"""Non-blocking git working-tree and cached GitHub PR/CI status inspector."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from sdlc_mcp.models import CiRollup, GitSummary, PrState, PrSummary, utc_now

GIT_TIMEOUT_SECONDS = 3.0
GH_TIMEOUT_SECONDS = 6.0
DEFAULT_PR_CACHE_TTL_SECONDS = 20.0

_FAILED_STATES = frozenset(
    {"FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "STALE", "FAIL", "CANCEL"}
)
_PASSED_STATES = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED", "PASS", "SKIPPING"})
_PENDING_STATES = frozenset({"PENDING", "EXPECTED", "IN_PROGRESS", "QUEUED", "WAITING", "REQUESTED"})


@dataclass
class _CachedPrEntry:
    monotonic_ts: float
    summary: PrSummary


def _run_subprocess(args: list[str], cwd: Path, timeout: float) -> subprocess.CompletedProcess[str]:
    """Run an external CLI safely without shell interpolation or Windows console flashes."""
    return subprocess.run(
        args,
        cwd=str(cwd),
        shell=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _rollup_checks(items: list[dict[str, Any]]) -> tuple[CiRollup, int, int, int, int]:
    total = 0
    passed = 0
    failed = 0
    pending = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        total += 1
        bucket = str(item.get("bucket") or "").strip().upper()
        conclusion = str(item.get("conclusion") or "").strip().upper()
        state = str(item.get("state") or "").strip().upper()
        status = str(item.get("status") or "").strip().upper()

        token = bucket or conclusion or state or status
        if token in _FAILED_STATES:
            failed += 1
        elif token in _PASSED_STATES:
            passed += 1
        elif token in _PENDING_STATES or status in _PENDING_STATES or not token:
            pending += 1
        else:
            pending += 1

    if total == 0:
        return "none", 0, 0, 0, 0
    if failed > 0:
        return "failing", total, passed, failed, pending
    if pending > 0:
        return "pending", total, passed, failed, pending
    return "passing", total, passed, failed, pending


def _map_pr_state(raw_state: str) -> PrState:
    upper = raw_state.strip().upper()
    if upper == "OPEN":
        return "open"
    if upper == "MERGED":
        return "merged"
    if upper == "CLOSED":
        return "closed"
    return "none"


class GitGhInspector:
    """Thread-safe inspector for local ``git`` metadata and 20s-TTL cached ``gh`` PR status."""

    def __init__(
        self,
        *,
        cache_ttl_seconds: float = DEFAULT_PR_CACHE_TTL_SECONDS,
        monotonic_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cache_ttl = cache_ttl_seconds
        self._monotonic = monotonic_fn
        self._cache_lock = threading.Lock()
        self._pr_cache: dict[tuple[str, str], _CachedPrEntry] = {}

    def clear_cache(self) -> None:
        """Clear all cached PR entries."""
        with self._cache_lock:
            self._pr_cache.clear()

    def inspect_git(self, repo_path: Path) -> GitSummary:
        """Inspect local git repository status synchronously (3s timeout)."""
        try:
            probe = _run_subprocess(["git", "rev-parse", "--is-inside-work-tree"], repo_path, GIT_TIMEOUT_SECONDS)
        except FileNotFoundError:
            return GitSummary(is_git_repo=False, error="git CLI not installed")
        except subprocess.TimeoutExpired:
            return GitSummary(is_git_repo=False, error="git status timed out")
        except OSError as exc:
            return GitSummary(is_git_repo=False, error=str(exc))

        if probe.returncode != 0 or probe.stdout.strip().lower() != "true":
            return GitSummary(is_git_repo=False, error=None)

        branch: str | None = None
        try:
            br = _run_subprocess(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo_path, GIT_TIMEOUT_SECONDS)
            if br.returncode == 0:
                branch = br.stdout.strip() or None
                if branch == "HEAD":
                    short = _run_subprocess(["git", "rev-parse", "--short", "HEAD"], repo_path, GIT_TIMEOUT_SECONDS)
                    if short.returncode == 0 and short.stdout.strip():
                        branch = short.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            branch = None

        changed_files = 0
        dirty = False
        error: str | None = None
        try:
            st = _run_subprocess(["git", "status", "--porcelain"], repo_path, GIT_TIMEOUT_SECONDS)
            if st.returncode == 0:
                lines = [line for line in st.stdout.splitlines() if line.strip()]
                changed_files = len(lines)
                dirty = changed_files > 0
            else:
                error = st.stderr.strip() or "git status failed"
        except subprocess.TimeoutExpired:
            error = "git status timed out"
        except OSError as exc:
            error = str(exc)

        ahead = 0
        behind = 0
        try:
            ab = _run_subprocess(
                ["git", "rev-list", "--left-right", "--count", "@{u}...HEAD"],
                repo_path,
                GIT_TIMEOUT_SECONDS,
            )
            if ab.returncode == 0:
                parts = ab.stdout.strip().split()
                if len(parts) == 2:
                    behind = int(parts[0])
                    ahead = int(parts[1])
        except (OSError, subprocess.TimeoutExpired, ValueError):
            ahead = 0
            behind = 0

        return GitSummary(
            is_git_repo=True,
            branch=branch,
            dirty=dirty,
            changed_files=changed_files,
            ahead=ahead,
            behind=behind,
            error=error,
        )

    def inspect_pr(self, repo_path: Path, branch: str | None, *, refresh_pr: bool = False) -> PrSummary:
        """Return cached PR/CI summary, or ``pending`` on cold/expired cache unless ``refresh_pr=True``."""
        if not branch or branch == "HEAD":
            return PrSummary(state="none", ci_rollup="none", status_reason="No active feature branch")

        cache_key = (str(repo_path.resolve()), branch)
        now_mono = self._monotonic()
        with self._cache_lock:
            cached = self._pr_cache.get(cache_key)
            if cached is not None and (now_mono - cached.monotonic_ts) <= self._cache_ttl:
                return cached.summary

        if not refresh_pr:
            return PrSummary(
                state="pending",
                ci_rollup="none",
                status_reason="Refreshing PR status...",
            )

        summary = self._query_gh_pr(repo_path, branch)
        with self._cache_lock:
            self._pr_cache[cache_key] = _CachedPrEntry(monotonic_ts=self._monotonic(), summary=summary)
        return summary

    def _query_gh_pr(self, repo_path: Path, branch: str) -> PrSummary:
        now_utc = utc_now()
        try:
            proc = _run_subprocess(
                [
                    "gh",
                    "pr",
                    "view",
                    branch,
                    "--json",
                    "number,title,url,state,statusCheckRollup",
                ],
                repo_path,
                GH_TIMEOUT_SECONDS,
            )
        except FileNotFoundError:
            return PrSummary(
                state="unavailable",
                ci_rollup="unavailable",
                cached_at=now_utc,
                status_reason="gh CLI not installed",
            )
        except subprocess.TimeoutExpired:
            return PrSummary(
                state="unavailable",
                ci_rollup="unavailable",
                cached_at=now_utc,
                status_reason="gh CLI timed out",
            )
        except OSError as exc:
            return PrSummary(
                state="unavailable",
                ci_rollup="unavailable",
                cached_at=now_utc,
                status_reason=str(exc),
            )

        if proc.returncode != 0:
            err = proc.stderr.strip()
            lowered = err.lower()
            if "no pull requests found" in lowered or "could not resolve to a pullrequest" in lowered:
                return PrSummary(
                    state="none",
                    ci_rollup="none",
                    cached_at=now_utc,
                    status_reason="No pull request for branch",
                )
            if "not logged" in lowered or "auth" in lowered or "gh_token" in lowered:
                return PrSummary(
                    state="unavailable",
                    ci_rollup="unavailable",
                    cached_at=now_utc,
                    status_reason="gh CLI not authenticated",
                )
            return PrSummary(
                state="unavailable",
                ci_rollup="unavailable",
                cached_at=now_utc,
                status_reason=err or "gh CLI unavailable",
            )

        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError:
            return PrSummary(
                state="unavailable",
                ci_rollup="unavailable",
                cached_at=now_utc,
                status_reason="Invalid JSON returned by gh CLI",
            )

        if not isinstance(payload, dict):
            return PrSummary(
                state="none",
                ci_rollup="none",
                cached_at=now_utc,
                status_reason="No pull request for branch",
            )

        pr_state = _map_pr_state(str(payload.get("state") or ""))
        rollup_raw = payload.get("statusCheckRollup")
        if rollup_raw is None:
            rollup_raw = payload.get("checks")
        checks_list = rollup_raw if isinstance(rollup_raw, list) else []
        ci_rollup, total, passed, failed, pending = _rollup_checks(checks_list)

        number_val = payload.get("number")
        number = int(number_val) if isinstance(number_val, int) else None
        title = str(payload["title"]) if payload.get("title") is not None else None
        url = str(payload["url"]) if payload.get("url") is not None else None

        return PrSummary(
            state=pr_state,
            number=number,
            title=title,
            url=url,
            ci_rollup=ci_rollup,
            checks_total=total,
            checks_passed=passed,
            checks_failed=failed,
            checks_pending=pending,
            cached_at=now_utc,
            status_reason=None,
        )

    def inspect(self, repo_path: Path, *, refresh_pr: bool = False) -> tuple[GitSummary, PrSummary]:
        """Inspect local git state and PR summary together."""
        git = self.inspect_git(repo_path)
        if not git.is_git_repo:
            return git, PrSummary(state="none", ci_rollup="none", status_reason=git.error)
        pr = self.inspect_pr(repo_path, git.branch, refresh_pr=refresh_pr)
        return git, pr
