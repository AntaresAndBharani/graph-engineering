"""Deterministic `/e2e-sdlc` command builder, flag normalizer, and prompt path guard."""

from __future__ import annotations

import re
from pathlib import Path

from sdlc_mcp.models import (
    CommandBuildResult,
    LauncherConfig,
    MAX_PROMPT_FILE_CHARS,
)

_NEWLINES_RE = re.compile(r"\r\n|\r|\n")


def _has_disallowed_control_chars(text: str, *, allow_whitespace_controls: bool) -> bool:
    for ch in text:
        code = ord(ch)
        if code == 127:
            return True
        if code < 32:
            if allow_whitespace_controls and ch in ("\n", "\r", "\t"):
                continue
            return True
    return False


def _escape_double_quoted_value(text: str) -> str:
    collapsed = _NEWLINES_RE.sub(" ", text)
    escaped = collapsed.replace("\\", "\\\\")
    escaped = escaped.replace('"', '\\"')
    escaped = escaped.replace("`", "\\`")
    return escaped


def _format_file_prompt_arg(raw_path: str) -> str:
    needs_quotes = any(ch.isspace() or ch in ('"', "`") for ch in raw_path)
    if not needs_quotes:
        return raw_path
    return f'"{_escape_double_quoted_value(raw_path)}"'


def normalize_config(config: LauncherConfig) -> tuple[LauncherConfig, list[str]]:
    """Apply mutually-exclusive flag rules and collect user-facing warnings."""
    warnings: list[str] = []
    normalized = config.model_copy(deep=True)

    if normalized.mode == "no_optionals" and (normalized.boost or normalized.council):
        normalized = normalized.model_copy(update={"boost": False, "council": False})
        warnings.append("--no-optionals skips optional phases; cleared --boost and --council.")

    if normalized.auto_approve and normalized.no_visuals:
        warnings.append("--auto-approve has no effect when --no-visuals skips Phase 5.5.")

    return normalized, warnings


def check_prompt_file_safety(
    prompt_file: str,
    repo_path: str | Path | None,
) -> tuple[bool | None, str | None]:
    """Safely check existence of ``prompt_file`` strictly inside ``repo_path``.

    Returns ``(exists, warning_message)``. Never probes host files outside
    the canonical repository directory or paths with ``..`` traversal segments.
    """
    raw = prompt_file.strip()
    if not raw:
        return None, None

    if repo_path is None:
        return None, "Prompt file outside active repository is not verified for existence."

    try:
        repo_root = Path(repo_path).resolve()
    except OSError:
        return None, "Prompt file outside active repository is not verified for existence."

    if not repo_root.is_dir():
        return None, "Prompt file outside active repository is not verified for existence."

    candidate = Path(raw)
    if ".." in candidate.parts:
        return None, "Prompt file outside active repository is not verified for existence."

    try:
        resolved = candidate.resolve() if candidate.is_absolute() else (repo_root / candidate).resolve()
    except OSError:
        return None, "Prompt file outside active repository is not verified for existence."

    if not resolved.is_relative_to(repo_root):
        return None, "Prompt file outside active repository is not verified for existence."

    if resolved.is_file():
        return True, None

    return False, f"Prompt file not found inside repository: {raw}"


def build_command(
    config: LauncherConfig,
    *,
    repo_path: str | Path | None = None,
    spec_kit_initialized: bool = False,
) -> CommandBuildResult:
    """Validate, normalize, and render the canonical ``/e2e-sdlc`` command string."""
    normalized, warnings = normalize_config(config)

    if _has_disallowed_control_chars(normalized.prompt_text, allow_whitespace_controls=True):
        return CommandBuildResult(
            ok=False,
            error_code="invalid_config",
            error_message="Prompt text contains NUL or unsupported control characters.",
            command="",
            normalized_config=normalized,
            warnings=warnings,
            prompt_file_exists=None,
            spec_kit_initialized=spec_kit_initialized,
        )

    if _has_disallowed_control_chars(normalized.prompt_file, allow_whitespace_controls=False):
        return CommandBuildResult(
            ok=False,
            error_code="invalid_config",
            error_message="Prompt file path contains NUL or control characters.",
            command="",
            normalized_config=normalized,
            warnings=warnings,
            prompt_file_exists=None,
            spec_kit_initialized=spec_kit_initialized,
        )

    if len(normalized.prompt_file) > MAX_PROMPT_FILE_CHARS:
        return CommandBuildResult(
            ok=False,
            error_code="invalid_config",
            error_message=f"Prompt file path exceeds {MAX_PROMPT_FILE_CHARS} characters.",
            command="",
            normalized_config=normalized,
            warnings=warnings,
            prompt_file_exists=None,
            spec_kit_initialized=spec_kit_initialized,
        )

    parts: list[str] = [
        "/e2e-sdlc",
        "--full" if normalized.mode == "full" else "--no-optionals",
    ]
    if normalized.swarm:
        parts.append("--swarm")
    if normalized.council:
        parts.append("--council")
    if normalized.boost:
        parts.append("--boost")
    if normalized.auto_approve:
        parts.append("--auto-approve")
    if normalized.no_visuals:
        parts.append("--no-visuals")
    if normalized.watch_ci:
        parts.append("--watch-ci")

    prompt_file_exists: bool | None = None
    if normalized.prompt_mode == "inline":
        if normalized.prompt_text.strip():
            parts.append(f'--prompt "{_escape_double_quoted_value(normalized.prompt_text)}"')
        else:
            warnings.append("--prompt is empty (recommended to describe feature or point to a prompt file).")
    else:
        raw_file = normalized.prompt_file.strip()
        if raw_file:
            prompt_file_exists, file_warning = check_prompt_file_safety(raw_file, repo_path)
            if file_warning:
                warnings.append(file_warning)
            parts.append(f"--prompt {_format_file_prompt_arg(raw_file)}")
        else:
            warnings.append("--prompt is empty (recommended to describe feature or point to a prompt file).")

    return CommandBuildResult(
        ok=True,
        command=" ".join(parts),
        normalized_config=normalized,
        warnings=warnings,
        prompt_file_exists=prompt_file_exists,
        spec_kit_initialized=spec_kit_initialized,
    )
