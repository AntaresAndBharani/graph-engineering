"""Subprocess safety, 20s PR cache, and non-blocking timing tests for ``sdlc_mcp.git_gh``."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import pytest

from sdlc_mcp.git_gh import GH_TIMEOUT_SECONDS, GIT_TIMEOUT_SECONDS, GitGhInspector


def _cp(args: list[str], returncode: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=args, returncode=returncode, stdout=stdout, stderr=stderr)


def test_stalled_gh_does_not_block_cold_cache_snapshot_under_1s(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    recorded_calls: list[tuple[list[str], dict]] = []

    def fake_run(args: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
        recorded_calls.append((list(args), dict(kwargs)))
        if args[0] == "gh":
            time.sleep(5)
            return _cp(args, returncode=0, stdout="{}")
        if args[:3] == ["git", "rev-parse", "--is-inside-work-tree"]:
            return _cp(args, stdout="true\n")
        if args[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            return _cp(args, stdout="feat/001-demo\n")
        if args[:2] == ["git", "status"]:
            return _cp(args, stdout=" M README.md\n?? new.txt\n")
        if args[:2] == ["git", "rev-list"]:
            return _cp(args, stdout="1\t2\n")
        return _cp(args, returncode=1)

    monkeypatch.setattr("sdlc_mcp.git_gh.subprocess.run", fake_run)

    inspector = GitGhInspector()
    t0 = time.monotonic()
    git, pr = inspector.inspect(tmp_path, refresh_pr=False)
    elapsed = time.monotonic() - t0

    assert elapsed < 1.0
    assert git.is_git_repo is True
    assert git.branch == "feat/001-demo"
    assert git.dirty is True
    assert git.changed_files == 2
    assert git.ahead == 2
    assert git.behind == 1

    assert pr.state == "pending"
    assert pr.status_reason == "Refreshing PR status..."
    assert all(args[0] != "gh" for args, _ in recorded_calls)

    # Verify strict subprocess security flags on every git invocation
    for args, kw in recorded_calls:
        assert kw["shell"] is False
        assert kw["stdin"] is subprocess.DEVNULL
        assert kw["cwd"] == str(tmp_path)
        assert kw["timeout"] == GIT_TIMEOUT_SECONDS
        assert kw["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)


@pytest.mark.parametrize(
    ("rollup", "expected_ci", "expected_counts"),
    [
        (
            [
                {"name": "pytest-3.11", "conclusion": "SUCCESS", "status": "COMPLETED"},
                {"name": "pytest-3.12", "conclusion": "NEUTRAL", "status": "COMPLETED"},
            ],
            "passing",
            (2, 2, 0, 0),
        ),
        (
            [
                {"name": "pytest-3.11", "conclusion": "SUCCESS", "status": "COMPLETED"},
                {"name": "pytest-3.12", "conclusion": None, "status": "IN_PROGRESS"},
            ],
            "pending",
            (2, 1, 0, 1),
        ),
        (
            [
                {"name": "pytest-3.11", "conclusion": "SUCCESS", "status": "COMPLETED"},
                {"name": "lint", "conclusion": "FAILURE", "status": "COMPLETED"},
            ],
            "failing",
            (2, 1, 1, 0),
        ),
        ([], "none", (0, 0, 0, 0)),
    ],
)
def test_refresh_pr_rollups_and_20s_ttl_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    rollup: list[dict],
    expected_ci: str,
    expected_counts: tuple[int, int, int, int],
) -> None:
    clock = {"now": 100.0}
    gh_calls = {"count": 0}
    gh_kwargs: list[dict] = []

    def fake_run(args: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
        if args[0] == "gh":
            gh_calls["count"] += 1
            gh_kwargs.append(dict(kwargs))
            payload = {
                "number": 77,
                "title": "feat: add interactive cockpit",
                "url": "https://github.com/example/repo/pull/77",
                "state": "OPEN",
                "statusCheckRollup": rollup,
            }
            return _cp(args, stdout=json.dumps(payload))
        if args[:3] == ["git", "rev-parse", "--is-inside-work-tree"]:
            return _cp(args, stdout="true\n")
        if args[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            return _cp(args, stdout="feat/001-demo\n")
        if args[:2] == ["git", "status"]:
            return _cp(args, stdout="")
        return _cp(args, returncode=1)

    monkeypatch.setattr("sdlc_mcp.git_gh.subprocess.run", fake_run)

    inspector = GitGhInspector(cache_ttl_seconds=20.0, monotonic_fn=lambda: clock["now"])

    # Cold cache + refresh_pr=False -> immediate pending without gh call
    _, cold_pr = inspector.inspect(tmp_path, refresh_pr=False)
    assert cold_pr.state == "pending"
    assert gh_calls["count"] == 0

    # Refresh PR -> invokes gh once with strict flags
    _, pr = inspector.inspect(tmp_path, refresh_pr=True)
    assert gh_calls["count"] == 1
    assert gh_kwargs[0]["timeout"] == GH_TIMEOUT_SECONDS
    assert gh_kwargs[0]["shell"] is False
    assert gh_kwargs[0]["stdin"] is subprocess.DEVNULL
    assert pr.state == "open"
    assert pr.number == 77
    assert pr.ci_rollup == expected_ci
    assert (pr.checks_total, pr.checks_passed, pr.checks_failed, pr.checks_pending) == expected_counts

    # Within 20s TTL -> both refresh_pr=False and refresh_pr=True serve from cache
    clock["now"] = 115.0
    _, cached_pr = inspector.inspect(tmp_path, refresh_pr=True)
    assert cached_pr.number == 77
    assert gh_calls["count"] == 1

    # Past 20s TTL -> refresh_pr=False returns pending immediately, refresh_pr=True re-queries
    clock["now"] = 125.0
    _, expired_fast = inspector.inspect(tmp_path, refresh_pr=False)
    assert expired_fast.state == "pending"
    assert gh_calls["count"] == 1

    inspector.inspect(tmp_path, refresh_pr=True)
    assert gh_calls["count"] == 2


@pytest.mark.parametrize(
    ("exc_or_stderr", "expected_state", "expected_reason_substr"),
    [
        (FileNotFoundError("gh"), "unavailable", "not installed"),
        (subprocess.TimeoutExpired(cmd=["gh"], timeout=6.0), "unavailable", "timed out"),
        ("no pull requests found for branch \"feat/x\"", "none", "No pull request"),
        ("You are not logged into any GitHub hosts. Run gh auth login", "unavailable", "not authenticated"),
        ("error connecting to api.github.com: offline", "unavailable", "offline"),
    ],
)
def test_gh_degrades_gracefully_across_missing_timeout_auth_and_offline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    exc_or_stderr: object,
    expected_state: str,
    expected_reason_substr: str,
) -> None:
    def fake_run(args: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
        if args[0] == "gh":
            if isinstance(exc_or_stderr, BaseException):
                raise exc_or_stderr
            return _cp(args, returncode=1, stderr=str(exc_or_stderr))
        if args[:3] == ["git", "rev-parse", "--is-inside-work-tree"]:
            return _cp(args, stdout="true\n")
        if args[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            return _cp(args, stdout="feat/x\n")
        if args[:2] == ["git", "status"]:
            return _cp(args, stdout="")
        return _cp(args, returncode=1)

    monkeypatch.setattr("sdlc_mcp.git_gh.subprocess.run", fake_run)

    inspector = GitGhInspector()
    git, pr = inspector.inspect(tmp_path, refresh_pr=True)
    assert git.is_git_repo is True
    assert pr.state == expected_state
    assert pr.status_reason is not None
    assert expected_reason_substr.lower() in pr.status_reason.lower()
