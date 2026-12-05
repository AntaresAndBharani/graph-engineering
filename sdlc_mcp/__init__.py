"""Interactive e2e-sdlc Process Manager MCP App package.

Keep this module strictly lightweight with zero eager ``mcp`` imports so
stdlib-only helpers (such as ``python -m sdlc_mcp.plugin_sync``) run cleanly
without requiring optional dependencies.
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
