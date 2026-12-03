// The shell's loading signals (plan decision 19): the page bar's progress and the cold-start status in the top bar. The
// status shows only on a cold start (the wake reports cold) and only once the page has waited two seconds. Its stages come
// from the server's wake; the page's own data completes "desk". At the 30 s limit the open stages go to failed, and the kit
// shows its failure text with Retry.
import { useIsFetching, useIsMutating, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { useDelayedFlag } from "@/components/shell";
import type { StagedStage } from "@/components/shell";
import { useWakeStatus, type WakeStage, type WakeStageKey } from "@/lib/wake";

export const STAGE_LABELS: Record<WakeStageKey, string> = {
  compute: "Starting compute",
  data: "Connecting data",
  desk: "Loading desk",
};
const ORDER: WakeStageKey[] = ["compute", "data", "desk"];
/** A cold status waits this long on the page before it may show. */
export const STAGED_AFTER_MS = 2000;

/** Whether the page's first data is still on its way, and whether it has landed since the page started. */
export function useFirstDataWaiting(): { waiting: boolean; landed: boolean } {
  const waiting = useIsFetching({ predicate: (q) => q.state.data === undefined }) > 0;
  const seen = useRef(false);
  if (waiting) seen.current = true;
  return { waiting, landed: seen.current && !waiting };
}

/** A query that never had data and is in error: a first load that failed. */
const firstLoadFailed = (q: { state: { status: string; data: unknown } }) => q.state.status === "error" && q.state.data === undefined;

/** Whether a first load has errored. A failed read is not waiting, so the waiting flag alone would miss it. Recomputed on the
 * cache's updates only: a cache clear (sign-out) is not a load that failed, and it must not re-render the shell. */
export function useFirstLoadErrored(): boolean {
  const qc = useQueryClient();
  const [errored, setErrored] = useState(() => qc.getQueryCache().getAll().some(firstLoadFailed));
  useEffect(() => qc.getQueryCache().subscribe((event) => {
    if (event.type === "updated") setErrored(qc.getQueryCache().getAll().some(firstLoadFailed));
  }), [qc]);
  return errored;
}

/** The page bar's busy flag (review finding 7): a query waiting for its first data, or a write in flight. A background poll of a
 * query that already has data (feed 1 s, wake 500 ms, spend 30 s, runs 3 s) does not light the bar. The caller passes the
 * waiting flag it computed once for the shell (useFirstDataWaiting), so the predicate subscription is not repeated. */
export function useShellBusy(waiting: boolean): boolean {
  const writing = useIsMutating() > 0; // always called: the order of hooks never changes
  return waiting || writing;
}

/** The top bar's cold-start status. It shows on a cold start only (the wake reports cold), after the page has waited two
 * seconds on its first data, a first load has failed, or something has already failed or timed out. Open stages go to failed
 * at the 30 s limit, or at once when a first load errors, so the kit shows its failure text with Retry. */
export function useStagedStatus(first: { waiting: boolean; landed: boolean }) {
  const { waiting, landed } = first;
  const errored = useFirstLoadErrored();
  const wake = useWakeStatus(landed);
  const failOpen = wake.timedOut || errored;
  const byKey = new Map<WakeStageKey, WakeStage>(wake.stages.map((s) => [s.key, s]));
  const stages: StagedStage[] = ORDER.map((key) => {
    const state = byKey.get(key)?.state ?? "pending";
    const open = state === "pending" || state === "active";
    return { key, label: STAGE_LABELS[key], state: failOpen && open ? "failed" : state };
  });
  const anyFailed = stages.some((s) => s.state === "failed");
  const distressed = waiting || errored || wake.timedOut || anyFailed;
  const waitedLongEnough = useDelayedFlag(distressed, STAGED_AFTER_MS);
  const visible = wake.cold && waitedLongEnough;
  const done = stages.filter((s) => s.state === "done").length;
  return {
    visible,
    stages,
    retry: () => { void wake.retry(); },
    /** The page bar's known progress while the status shows; undefined (indeterminate) otherwise. */
    progress: visible ? done / ORDER.length : undefined,
  };
}
