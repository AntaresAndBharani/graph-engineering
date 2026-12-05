import { useCallback, useEffect, useRef, useState } from "react";
import type { CockpitSnapshot } from "../types";

export const ACTIVE_POLL_INTERVAL_MS = 3000;
export const IDLE_POLL_INTERVAL_MS = 15000;

export interface UseAdaptivePollingOptions {
  enabled: boolean;
  snapshot: CockpitSnapshot | null;
  onRefresh: (options: { refreshPr: boolean }) => Promise<void>;
}

export interface UseAdaptivePollingResult {
  isRefreshing: boolean;
  refreshNow: (options?: { refreshPr?: boolean }) => Promise<void>;
}

function getPollDelayMs(snapshot: CockpitSnapshot | null): number {
  const status = snapshot?.telemetry?.status;
  if (status === "running" || status === "waiting_approval") {
    return ACTIVE_POLL_INTERVAL_MS;
  }
  return IDLE_POLL_INTERVAL_MS;
}

/**
 * Single-flight adaptive polling hook:
 * - Enforces max 1 active app_get_snapshot call via inFlightRef.
 * - Immediately triggers refresh_pr=true when pr.state === "pending" (once per pending snapshot).
 * - Polls at 3000ms during running/waiting_approval, 15000ms when idle.
 * - Pauses automatically while document.visibilityState !== "visible".
 */
export function useAdaptivePolling({
  enabled,
  snapshot,
  onRefresh,
}: UseAdaptivePollingOptions): UseAdaptivePollingResult {
  const inFlightRef = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastPendingKeyRef = useRef<string | null>(null);
  const onRefreshRef = useRef(onRefresh);
  onRefreshRef.current = onRefresh;

  const [isRefreshing, setIsRefreshing] = useState(false);

  const clearPendingTimer = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const executeRefresh = useCallback(
    async (refreshPr: boolean): Promise<void> => {
      if (inFlightRef.current) {
        return;
      }
      inFlightRef.current = true;
      setIsRefreshing(true);
      try {
        await onRefreshRef.current({ refreshPr });
      } finally {
        inFlightRef.current = false;
        setIsRefreshing(false);
      }
    },
    [],
  );

  const refreshNow = useCallback(
    async (options?: { refreshPr?: boolean }): Promise<void> => {
      await executeRefresh(options?.refreshPr ?? true);
    },
    [executeRefresh],
  );

  useEffect(() => {
    if (!enabled) {
      clearPendingTimer();
      return;
    }

    const isVisible =
      typeof document === "undefined" ||
      document.visibilityState === "visible";

    if (!isVisible) {
      clearPendingTimer();
      return;
    }

    if (snapshot?.pr.state === "pending") {
      const pendingKey = `${snapshot.generated_at}:${snapshot.active_repo ?? ""}:${snapshot.git.branch ?? ""}`;
      if (lastPendingTriggerKey(lastPendingKeyRef.current, pendingKey)) {
        lastPendingKeyRef.current = pendingKey;
        void executeRefresh(true);
        return;
      }
    } else {
      lastPendingKeyRef.current = null;
    }

    const delayMs = getPollDelayMs(snapshot);
    clearPendingTimer();
    timerRef.current = setTimeout(() => {
      if (
        typeof document !== "undefined" &&
        document.visibilityState !== "visible"
      ) {
        return;
      }
      void executeRefresh(snapshot?.pr.state === "pending");
    }, delayMs);

    return () => {
      clearPendingTimer();
    };
  }, [enabled, snapshot, clearPendingTimer, executeRefresh]);

  useEffect(() => {
    if (typeof document === "undefined" || !enabled) {
      return;
    }

    const handleVisibilityChange = () => {
      if (document.visibilityState !== "visible") {
        clearPendingTimer();
        return;
      }
      void executeRefresh(false);
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [enabled, clearPendingTimer, executeRefresh]);

  return {
    isRefreshing,
    refreshNow,
  };
}

function lastPendingTriggerKey(prev: string | null, next: string): boolean {
  return prev !== next;
}
