"""MCPServer + Apps definition and stdio entrypoint for ``e2e-sdlc``."""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

from mcp.server.apps import APP_MIME_TYPE, Apps
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.resources import FunctionResource
from mcp.types import CallToolResult, TextContent

from sdlc_mcp.models import (
    ClearTelemetryResult,
    CockpitSnapshot,
    CommandBuildResult,
    DeletePresetResult,
    LauncherConfig,
    LaunchTarget,
    PhaseId,
    PhaseStatus,
    RecordLaunchResult,
    ReportPhaseResult,
    SavePresetResult,
    SelectRepoResult,
    ViewHint,
)
from sdlc_mcp.service import SdlcManagerService
from sdlc_mcp.store import JsonStateStore, resolve_data_dir

UI_RESOURCE_URI = "ui://e2e-sdlc/app.html"
APP_HTML_ENV_VAR = "SDLC_MCP_APP_HTML"
PACKAGED_APP_HTML_PATH = Path(__file__).resolve().parent / "assets" / "app.html"


def load_app_html() -> str:
    """Resolve the single-file UI HTML dynamically on every ``resources/read`` call."""
    override_raw = os.environ.get(APP_HTML_ENV_VAR, "").strip()
    if override_raw:
        override_path = Path(override_raw).expanduser()
        if override_path.is_file():
            return override_path.read_text(encoding="utf-8")

    if PACKAGED_APP_HTML_PATH.is_file():
        return PACKAGED_APP_HTML_PATH.read_text(encoding="utf-8")

    raise FileNotFoundError(
        f"UI bundle not found at {PACKAGED_APP_HTML_PATH} and {APP_HTML_ENV_VAR} is unset or unreadable."
    )


def _summarize_cockpit(snapshot: CockpitSnapshot) -> str:
    if not snapshot.repo_valid or not snapshot.active_repo:
        if snapshot.repo_error:
            return f"e2e-sdlc Cockpit: Repository invalid ({snapshot.repo_error})."
        return "e2e-sdlc Cockpit: No active repository selected; onboarding view ready."
    repo_name = Path(snapshot.active_repo).name or snapshot.active_repo
    feature = snapshot.spec_kit.active_feature_dir or "none"
    init_state = "initialized" if snapshot.spec_kit.initialized else "missing .specify/"
    return (
        f"e2e-sdlc Cockpit ({repo_name}, {init_state}) — Feature: {feature} | "
        f"Tasks: {snapshot.tasks_progress.completed}/{snapshot.tasks_progress.total} "
        f"({snapshot.tasks_progress.percent}%) | PR: {snapshot.pr.state}."
    )


def _summarize_launcher(snapshot: CockpitSnapshot) -> str:
    if not snapshot.repo_valid or not snapshot.active_repo:
        return f"e2e-sdlc Launcher: No repository selected; {len(snapshot.presets)} saved presets available."
    repo_name = Path(snapshot.active_repo).name or snapshot.active_repo
    readiness = "Spec-Kit ready" if snapshot.spec_kit.initialized else "Spec-Kit missing (.specify/)"
    preset_info = f" | Initial preset: {snapshot.initial_preset_id}" if snapshot.initial_preset_id else ""
    return (
        f"e2e-sdlc Launcher ({repo_name}): {readiness} | "
        f"{len(snapshot.presets)} saved presets{preset_info}."
    )


def _summarize_status(snapshot: CockpitSnapshot) -> str:
    if not snapshot.repo_valid or not snapshot.active_repo:
        return "e2e-sdlc Status: No active repository selected."
    repo_name = Path(snapshot.active_repo).name or snapshot.active_repo
    feature = snapshot.spec_kit.active_feature_dir or "none"
    active_phase = next(
        (p for p in snapshot.phases if p.status in {"in_progress", "waiting_approval", "failed", "stale"}),
        None,
    )
    if active_phase is not None:
        phase_text = f"Phase {active_phase.id} ({active_phase.status})"
    else:
        completed = [p for p in snapshot.phases if p.status == "completed"]
        phase_text = f"Phase {completed[-1].id} completed" if completed else "Idle"
    return (
        f"e2e-sdlc Status ({repo_name}, {feature}): {phase_text} | "
        f"Tasks {snapshot.tasks_progress.completed}/{snapshot.tasks_progress.total} | PR: {snapshot.pr.state}."
    )


def create_server(
    *,
    data_dir: str | Path | None = None,
    service: SdlcManagerService | None = None,
) -> MCPServer:
    """Build and configure an ``MCPServer`` with ``Apps`` UI resources and all 11 tools."""
    svc = service or SdlcManagerService(store=JsonStateStore(resolve_data_dir(data_dir)))

    apps = Apps()
    apps.add_resource(
        FunctionResource.from_function(
            load_app_html,
            uri=UI_RESOURCE_URI,
            name="e2e-sdlc Process Manager",
            description="Single-file interactive UI bundle for the e2e-sdlc Process Manager.",
            mime_type=APP_MIME_TYPE,
            meta={"ui": {"prefersBorder": False}},
        )
    )

    @apps.tool(
        resource_uri=UI_RESOURCE_URI,
        visibility=["model", "app"],
        title="e2e-sdlc",
        description="Open or refresh the interactive e2e-sdlc Process Manager Cockpit and Launcher.",
        meta={
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "e2e-sdlc"},
                    {"type": "global", "title": "e2e-sdlc"},
                ]
            }
        },
    )
    async def open_sdlc_cockpit(
        repo_path: str | None = None,
        feature_dir: str | None = None,
    ) -> Annotated[CallToolResult, CockpitSnapshot]:
        snapshot = await svc.get_snapshot(
            repo_path=repo_path,
            feature_dir=feature_dir,
            view_hint="cockpit",
            refresh_pr=False,
        )
        return CallToolResult(
            content=[TextContent(type="text", text=_summarize_cockpit(snapshot))],
            structured_content=snapshot.model_dump(mode="json"),
        )

    @apps.tool(
        resource_uri=UI_RESOURCE_URI,
        visibility=["model", "app"],
        title="Show e2e-sdlc Launcher",
        description="Render the compact or full visual /e2e-sdlc Launcher & Flag Builder.",
    )
    async def show_sdlc_launcher(
        repo_path: str | None = None,
        preset_name: str | None = None,
        compact: bool = True,
    ) -> Annotated[CallToolResult, CockpitSnapshot]:
        view_hint: ViewHint = "inline-launcher" if compact else "launcher"
        snapshot = await svc.get_snapshot(
            repo_path=repo_path,
            view_hint=view_hint,
            preset_name=preset_name,
            refresh_pr=False,
        )
        return CallToolResult(
            content=[TextContent(type="text", text=_summarize_launcher(snapshot))],
            structured_content=snapshot.model_dump(mode="json"),
        )

    @apps.tool(
        resource_uri=UI_RESOURCE_URI,
        visibility=["model", "app"],
        title="Show e2e-sdlc Status",
        description="Render a compact inline 13-milestone /e2e-sdlc pipeline status card.",
    )
    async def show_sdlc_status(
        repo_path: str | None = None,
        feature_dir: str | None = None,
    ) -> Annotated[CallToolResult, CockpitSnapshot]:
        snapshot = await svc.get_snapshot(
            repo_path=repo_path,
            feature_dir=feature_dir,
            view_hint="inline-status",
            refresh_pr=False,
        )
        return CallToolResult(
            content=[TextContent(type="text", text=_summarize_status(snapshot))],
            structured_content=snapshot.model_dump(mode="json"),
        )

    mcp = MCPServer(
        name="e2e-sdlc",
        title="e2e-sdlc Process Manager",
        instructions="Interactive process manager for /e2e-sdlc Spec-Kit pipelines.",
        extensions=[apps],
    )

    @mcp.tool(
        title="Report e2e-sdlc Phase",
        description="Record live /e2e-sdlc phase transition telemetry in the persistent server store.",
        meta={"ui": {"visibility": ["model"]}},
    )
    async def report_sdlc_phase(
        repo_path: str,
        phase: PhaseId,
        status: PhaseStatus,
        run_id: str | None = None,
        feature_dir: str | None = None,
        flags: list[str] | None = None,
        note: str = "",
    ) -> ReportPhaseResult:
        return await svc.report_phase(
            repo_path=repo_path,
            phase=phase,
            status=status,
            run_id=run_id,
            feature_dir=feature_dir,
            flags=flags,
            note=note,
        )

    @mcp.tool(
        title="Get Cockpit Snapshot",
        description="Fetch current CockpitSnapshot for UI polling and PR refresh.",
        meta={"ui": {"visibility": ["app"]}},
    )
    async def app_get_snapshot(
        repo_path: str | None = None,
        feature_dir: str | None = None,
        view_hint: ViewHint = "cockpit",
        refresh_pr: bool = False,
    ) -> CockpitSnapshot:
        return await svc.get_snapshot(
            repo_path=repo_path,
            feature_dir=feature_dir,
            view_hint=view_hint,
            refresh_pr=refresh_pr,
        )

    @mcp.tool(
        title="Select Repository",
        description="Validate, persist, and switch the active repository directory.",
        meta={"ui": {"visibility": ["app"]}},
    )
    async def app_select_repo(
        repo_path: str,
        feature_dir: str | None = None,
    ) -> SelectRepoResult:
        return await svc.select_repo(repo_path, feature_dir=feature_dir)

    @mcp.tool(
        title="Save Launcher Preset",
        description="Create or update a named /e2e-sdlc launcher preset.",
        meta={"ui": {"visibility": ["app"]}},
    )
    async def app_save_preset(
        name: str,
        config: LauncherConfig,
        preset_id: str | None = None,
    ) -> SavePresetResult:
        return await svc.save_preset(name, config, preset_id=preset_id)

    @mcp.tool(
        title="Delete Launcher Preset",
        description="Delete a saved /e2e-sdlc launcher preset by ID.",
        meta={"ui": {"visibility": ["app"]}},
    )
    async def app_delete_preset(preset_id: str) -> DeletePresetResult:
        return await svc.delete_preset(preset_id)

    @mcp.tool(
        title="Build /e2e-sdlc Command",
        description="Validate flags, check prompt file safety, and render /e2e-sdlc command.",
        meta={"ui": {"visibility": ["app"]}},
    )
    async def app_build_command(
        config: LauncherConfig,
        repo_path: str | None = None,
    ) -> CommandBuildResult:
        return await svc.build_command(config, repo_path=repo_path)

    @mcp.tool(
        title="Record Command Launch",
        description="Persist a dispatched or copied /e2e-sdlc command in recent launches.",
        meta={"ui": {"visibility": ["app"]}},
    )
    async def app_record_launch(
        repo_path: str | None,
        command: str,
        target: LaunchTarget,
    ) -> RecordLaunchResult:
        return await svc.record_launch(repo_path, command, target)

    @mcp.tool(
        title="Clear Stale Telemetry",
        description="Dismiss stale or superseded telemetry runs without deleting repository files.",
        meta={"ui": {"visibility": ["app"]}},
    )
    async def app_clear_stale_telemetry(
        repo_path: str | None = None,
        run_id: str | None = None,
    ) -> ClearTelemetryResult:
        return await svc.clear_stale_telemetry(repo_path=repo_path, run_id=run_id)

    return mcp


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI options for ``python -m sdlc_mcp`` and ``e2e-sdlc-mcp``."""
    parser = argparse.ArgumentParser(description="e2e-sdlc Process Manager MCP Server")
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Persistent store directory (falls back to ~/.config/swarm-dev-core/e2e-sdlc when omitted or literal ${...}).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Start the e2e-sdlc MCP server on stdio transport."""
    args = parse_args(argv)
    server = create_server(data_dir=args.data_dir)
    server.run(transport="stdio")
