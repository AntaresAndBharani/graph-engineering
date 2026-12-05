import "@testing-library/jest-dom/vitest";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { McpHostClient } from "../lib/hostBridge";
import {
  CANONICAL_MILESTONES,
  DEFAULT_SPEC_INIT_COMMAND,
  type CockpitSnapshot,
  type PhaseSnapshot,
} from "../types";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    value: "visible",
  });
});

function buildPhases(
  overrides: Partial<Record<string, Partial<PhaseSnapshot>>> = {},
): PhaseSnapshot[] {
  return CANONICAL_MILESTONES.map((m) => ({
    id: m.id,
    label: m.label,
    optional_gate: m.optional,
    status: "completed",
    source: "inferred",
    detail: `${m.shortLabel} ready`,
    updated_at: "2026-12-05T10:00:00Z",
    ...(overrides[m.id] ?? {}),
  }));
}

function makeCockpitSnapshot(
  overrides: Partial<CockpitSnapshot> = {},
): CockpitSnapshot {
  return {
    generated_at: "2026-12-05T10:20:00Z",
    view_hint: "cockpit",
    initial_preset_id: null,
    active_repo: "/repos/graph-engineering",
    repo_valid: true,
    repo_error: null,
    spec_kit: {
      initialized: true,
      init_command: DEFAULT_SPEC_INIT_COMMAND,
      active_feature_dir: "specs/001-e2e-sdlc-mcp-app",
      feature_source: "feature_json",
      available_features: ["specs/001-e2e-sdlc-mcp-app"],
    },
    phases: buildPhases({
      "9": {
        status: "in_progress",
        source: "telemetry",
        detail: "3/5 tasks done (60%)",
      },
      "10": { status: "idle", source: "idle", detail: "Pending", updated_at: null },
      "11": { status: "idle", source: "idle", detail: "Pending", updated_at: null },
    }),
    tasks_progress: { total: 5, completed: 3, percent: 60 },
    artifacts: [
      {
        key: "spec",
        label: "spec.md",
        relative_path: "specs/001-e2e-sdlc-mcp-app/spec.md",
        exists: true,
        file_uri: "file:///repos/graph-engineering/specs/001-e2e-sdlc-mcp-app/spec.md",
        size_bytes: 4096,
        modified_at: "2026-12-05T10:05:00Z",
      },
      {
        key: "tasks",
        label: "tasks.md",
        relative_path: "specs/001-e2e-sdlc-mcp-app/tasks.md",
        exists: false,
        file_uri: null,
        size_bytes: null,
        modified_at: null,
      },
    ],
    git: {
      is_git_repo: true,
      branch: "feat/001-e2e-sdlc-mcp-app",
      dirty: true,
      changed_files: 2,
      ahead: 1,
      behind: 0,
      error: null,
    },
    pr: {
      state: "none",
      number: null,
      title: null,
      url: null,
      ci_rollup: "none",
      checks_total: 0,
      checks_passed: 0,
      checks_failed: 0,
      checks_pending: 0,
      cached_at: null,
      status_reason: null,
    },
    telemetry: null,
    recent_repos: [
      {
        path: "/repos/graph-engineering",
        name: "graph-engineering",
        last_opened_at: "2026-12-05T10:20:00Z",
      },
    ],
    presets: [],
    recent_launches: [],
    ...overrides,
  };
}

describe("CockpitView, telemetry, polling & inline cards", () => {
  it("renders Waiting for Approval with age hint and never converts Phase 5.5 to Stale", () => {
    const snapshot = makeCockpitSnapshot({
      phases: buildPhases({
        "5.5": {
          status: "waiting_approval",
          source: "telemetry",
          detail: "Paused at visual approval gate",
        },
        "6": { status: "idle", source: "idle", detail: "Idle", updated_at: null },
        "7": { status: "idle", source: "idle", detail: "Idle", updated_at: null },
        "8": { status: "idle", source: "idle", detail: "Idle", updated_at: null },
        "9": { status: "idle", source: "idle", detail: "Idle", updated_at: null },
        "10": { status: "idle", source: "idle", detail: "Idle", updated_at: null },
        "11": { status: "idle", source: "idle", detail: "Idle", updated_at: null },
      }),
      telemetry: {
        run_id: "run-55",
        status: "waiting_approval",
        stale: false,
        heartbeat_age_minutes: 42,
        flags: ["--full", "--swarm"],
        current_phase: "5.5",
        heartbeat_at: "2026-12-05T09:38:00Z",
      },
    });

    const client: McpHostClient = {
      getHostCapabilities: () => ({ message: { text: {} }, serverTools: {} }),
      getHostContext: () => undefined,
      callServerTool: vi.fn(async () => ({ structuredContent: snapshot })),
      sendMessage: vi.fn(async () => ({ isError: false })),
      openLink: vi.fn(async () => ({ isError: false })),
      request: vi.fn(async () => ({ isError: false }) as never),
    };

    render(<App initialSnapshot={snapshot} hostClient={client} />);

    expect(screen.getAllByText(/Waiting for Approval · 42m/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Human Gate · Non-Stale")).toBeInTheDocument();
    expect(screen.queryByText(/Stale Running Telemetry/i)).not.toBeInTheDocument();
  });

  it("dismisses stale telemetry via app_clear_stale_telemetry without altering repo files", async () => {
    const user = userEvent.setup();
    const staleSnapshot = makeCockpitSnapshot({
      phases: buildPhases({
        "5": {
          status: "stale",
          source: "telemetry",
          detail: "No heartbeat for 47m",
        },
      }),
      telemetry: {
        run_id: "run-stale",
        status: "running",
        stale: true,
        heartbeat_age_minutes: 47,
        flags: ["--full"],
        current_phase: "5",
        heartbeat_at: "2026-12-05T09:33:00Z",
      },
    });
    const clearedSnapshot = makeCockpitSnapshot({ telemetry: null });

    const callServerTool = vi.fn(async ({ name }) => {
      if (name === "app_clear_stale_telemetry") {
        return {
          structuredContent: {
            ok: true,
            error_code: null,
            error_message: null,
            cleared_count: 1,
            snapshot: clearedSnapshot,
          },
        };
      }
      return { structuredContent: staleSnapshot };
    });

    const client: McpHostClient = {
      getHostCapabilities: () => ({ message: { text: {} }, serverTools: {} }),
      getHostContext: () => undefined,
      callServerTool,
      sendMessage: vi.fn(async () => ({ isError: false })),
      openLink: vi.fn(async () => ({ isError: false })),
      request: vi.fn(async () => ({ isError: false }) as never),
    };

    render(<App initialSnapshot={staleSnapshot} hostClient={client} />);

    expect(
      screen.getByText(/Stale Running Telemetry · 47m/i),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Dismiss Run" }));

    await waitFor(() => {
      expect(callServerTool).toHaveBeenCalledWith({
        name: "app_clear_stale_telemetry",
        arguments: { repo_path: "/repos/graph-engineering", run_id: "run-stale" },
      });
    });
    expect(
      screen.queryByText(/Stale Running Telemetry/i),
    ).not.toBeInTheDocument();
  });

  it("handles toggle-aux-pane isError and -32601 with non-crashing copyable path toast", async () => {
    const user = userEvent.setup();
    const snapshot = makeCockpitSnapshot();
    const requestMock = vi
      .fn()
      .mockResolvedValueOnce({ isError: true })
      .mockRejectedValueOnce(new Error("Method not found (-32601)"));

    const client: McpHostClient = {
      getHostCapabilities: () => ({ serverTools: {} }),
      getHostContext: () => undefined,
      callServerTool: vi.fn(async () => ({ structuredContent: snapshot })),
      sendMessage: vi.fn(async () => ({ isError: false })),
      openLink: vi.fn(async () => ({ isError: false })),
      request: requestMock,
    };

    render(<App initialSnapshot={snapshot} hostClient={client} />);

    const specBtn = screen.getByRole("button", { name: /spec\.md/i });
    await user.click(specBtn);

    await waitFor(() => {
      expect(screen.getByText(/Copy Artifact Path \(spec\.md\)/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Copy Path" })).toBeInTheDocument();

    await user.click(specBtn);
    await waitFor(() => {
      expect(
        screen.getByText(/does not support opening side-pane file tabs/i),
      ).toBeInTheDocument();
    });
  });

  it("triggers immediate single-flight refresh_pr=true poll when pr.state === 'pending' and pauses when hidden", async () => {
    const pendingSnapshot = makeCockpitSnapshot({
      pr: {
        state: "pending",
        number: null,
        title: null,
        url: null,
        ci_rollup: "none",
        checks_total: 0,
        checks_passed: 0,
        checks_failed: 0,
        checks_pending: 0,
        cached_at: null,
        status_reason: "Refreshing PR status...",
      },
    });
    const hydratedSnapshot = makeCockpitSnapshot({
      pr: {
        state: "open",
        number: 42,
        title: "feat: mcp app",
        url: "https://github.com/AntaresAndBharani/graph-engineering/pull/42",
        ci_rollup: "passing",
        checks_total: 5,
        checks_passed: 5,
        checks_failed: 0,
        checks_pending: 0,
        cached_at: "2026-12-05T10:20:05Z",
        status_reason: null,
      },
    });

    const callServerTool = vi.fn(async () => ({
      structuredContent: hydratedSnapshot,
    }));

    const client: McpHostClient = {
      getHostCapabilities: () => ({
        message: { text: {} },
        openLinks: {},
        serverTools: {},
      }),
      getHostContext: () => undefined,
      callServerTool,
      sendMessage: vi.fn(async () => ({ isError: false })),
      openLink: vi.fn(async () => ({ isError: false })),
      request: vi.fn(async () => ({ isError: false }) as never),
    };

    render(<App initialSnapshot={pendingSnapshot} hostClient={client} />);

    expect(screen.getByText("Refreshing PR status...")).toBeInTheDocument();

    await waitFor(() => {
      expect(callServerTool).toHaveBeenCalledWith({
        name: "app_get_snapshot",
        arguments: {
          repo_path: "/repos/graph-engineering",
          feature_dir: "specs/001-e2e-sdlc-mcp-app",
          view_hint: "cockpit",
          refresh_pr: true,
        },
      });
    });

    await waitFor(() => {
      expect(screen.getByText("PR #42 (open)")).toBeInTheDocument();
      expect(screen.getByText("CI passing (5/5)")).toBeInTheDocument();
    });

    // Verify visibility pause stops scheduled timer refreshes while hidden
    const callsBeforeHide = callServerTool.mock.calls.length;
    vi.useFakeTimers();
    Object.defineProperty(document, "visibilityState", {
      configurable: true,
      value: "hidden",
    });
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
      vi.advanceTimersByTime(20000);
    });
    expect(callServerTool.mock.calls.length).toBe(callsBeforeHide);
  });

  it("renders unavailable PR gracefully and supports inline-status drill-down to full cockpit", async () => {
    const user = userEvent.setup();
    const inlineSnapshot = makeCockpitSnapshot({
      view_hint: "inline-status",
      pr: {
        state: "unavailable",
        number: null,
        title: null,
        url: null,
        ci_rollup: "unavailable",
        checks_total: 0,
        checks_passed: 0,
        checks_failed: 0,
        checks_pending: 0,
        cached_at: null,
        status_reason: "gh CLI not authenticated",
      },
    });

    const client: McpHostClient = {
      getHostCapabilities: () => ({ message: { text: {} }, serverTools: {} }),
      getHostContext: () => undefined,
      callServerTool: vi.fn(async () => ({
        structuredContent: { ...inlineSnapshot, view_hint: "cockpit" },
      })),
      sendMessage: vi.fn(async () => ({ isError: false })),
      openLink: vi.fn(async () => ({ isError: false })),
      request: vi.fn(async () => ({ isError: false }) as never),
    };

    render(<App initialSnapshot={inlineSnapshot} hostClient={client} />);

    expect(screen.getByTestId("inline-status-card")).toBeInTheDocument();
    expect(screen.getByText("PR: Unavailable")).toBeInTheDocument();
    expect(screen.getByText("Tasks: 3/5 (60%)")).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Open Full Cockpit" }),
    );

    await waitFor(() => {
      expect(screen.getByTestId("cockpit-view")).toBeInTheDocument();
      expect(screen.getByText(/PR Unavailable/i)).toBeInTheDocument();
    });
  });

  it("opens PR external link when caps.openLinks is supported, guards 0/0 tasks, and preserves valid repo on invalid_repo_path", async () => {
    const user = userEvent.setup();
    const snapshot = makeCockpitSnapshot({
      tasks_progress: { total: 0, completed: 0, percent: 0 },
      pr: {
        state: "open",
        number: 77,
        title: "feat: demo",
        url: "https://github.com/AntaresAndBharani/graph-engineering/pull/77",
        ci_rollup: "failing",
        checks_total: 5,
        checks_passed: 3,
        checks_failed: 2,
        checks_pending: 0,
        cached_at: "2026-12-05T10:20:00Z",
        status_reason: null,
      },
    });

    const openLinkMock = vi.fn(async () => ({ isError: false }));
    const callServerTool = vi.fn(async ({ name }) => {
      if (name === "app_select_repo") {
        return {
          structuredContent: {
            ok: false,
            error_code: "invalid_repo_path",
            error_message: "Repository directory does not exist.",
            snapshot,
          },
        };
      }
      return { structuredContent: snapshot };
    });

    const client: McpHostClient = {
      getHostCapabilities: () => ({
        message: { text: {} },
        openLinks: {},
        serverTools: {},
      }),
      getHostContext: () => undefined,
      callServerTool,
      sendMessage: vi.fn(async () => ({ isError: false })),
      openLink: openLinkMock,
      request: vi.fn(async () => ({ isError: false }) as never),
    };

    render(<App initialSnapshot={snapshot} hostClient={client} />);

    expect(screen.getByText("0/0 · 0%")).toBeInTheDocument();
    expect(screen.getByText("CI failing (3/5)")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "PR #77 (open)" }));
    expect(openLinkMock).toHaveBeenCalledWith({
      url: "https://github.com/AntaresAndBharani/graph-engineering/pull/77",
    });

    // Click Phase 0 in stepper updates detail inspector
    await user.click(
      screen.getByRole("button", { name: /P0 Pre-Flight & Discovery/i }),
    );
    expect(screen.getByText("Phase 0")).toBeInTheDocument();

    // Test invalid_repo_path surfaces alert and keeps active_repo intact
    await user.type(
      screen.getByLabelText("Open repository path"),
      "/bad/missing-repo",
    );
    await user.click(screen.getByRole("button", { name: "Open" }));

    await waitFor(() => {
      expect(screen.getAllByText("invalid_repo_path").length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getAllByText("/repos/graph-engineering").length).toBeGreaterThanOrEqual(1);
  });
});
