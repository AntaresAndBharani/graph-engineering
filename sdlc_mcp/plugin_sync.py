"""Cross-platform, stdlib-only helper for syncing the portable ``e2e_sdlc`` MCP entry."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Sequence

SERVER_KEY = "e2e_sdlc"


def build_e2e_sdlc_server_entry() -> dict[str, Any]:
    """Return the portable ``mcpServers['e2e_sdlc']`` entry using plugin tokens."""
    return {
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


def _load_existing_config(config_path: Path) -> dict[str, Any]:
    """Read and validate an existing ``mcp_config.json`` object."""
    if config_path.is_dir():
        raise ValueError(f"MCP config path '{config_path}' is a directory, expected a JSON file.")

    raw_text = config_path.read_text(encoding="utf-8-sig")
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON in MCP config '{config_path}': {exc}") from exc

    if not isinstance(parsed, dict):
        raise ValueError(
            f"Malformed MCP config '{config_path}': top-level JSON value must be an object, "
            f"got {type(parsed).__name__}."
        )
    return dict(parsed)


def _atomic_write_json(config_path: Path, data: dict[str, Any]) -> None:
    """Write JSON UTF-8 without BOM atomically via a temp file in the target directory."""
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=config_path.parent,
            prefix=f".{config_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, config_path)
    except Exception:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def sync_mcp_config(config_path: Path) -> dict[str, Any]:
    """Create or non-destructively upsert ``mcpServers['e2e_sdlc']`` at ``config_path``."""
    target = Path(config_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    data = _load_existing_config(target) if target.exists() else {}

    existing_servers = data.get("mcpServers")
    if existing_servers is None and "mcpServers" not in data:
        mcp_servers: dict[str, Any] = {}
    elif isinstance(existing_servers, dict):
        mcp_servers = dict(existing_servers)
    else:
        raise ValueError(
            f"Malformed MCP config '{target}': 'mcpServers' must be a JSON object, "
            f"got {type(existing_servers).__name__}."
        )

    mcp_servers[SERVER_KEY] = build_e2e_sdlc_server_entry()
    data["mcpServers"] = mcp_servers

    _atomic_write_json(target, data)
    return data


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for syncing ``e2e_sdlc`` into an ``mcp_config.json`` file."""
    parser = argparse.ArgumentParser(
        description="Non-destructively register or update the e2e_sdlc MCP server entry."
    )
    parser.add_argument(
        "--mcp-config",
        required=True,
        type=Path,
        help="Path to the target mcp_config.json file.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        sync_mcp_config(args.mcp_config)
    except (OSError, ValueError) as exc:
        print(f"Error syncing MCP config: {exc}", file=sys.stderr)
        return 1

    print(f"Synced '{SERVER_KEY}' in {args.mcp_config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
