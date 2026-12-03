// The wake's progress for the page (2026-11-06, plan decision 19): GET /api/warm reports the wake's stages. It is polled
// every 500 ms only while a stage is still pending or active, and it stops when every stage is done or failed, or after
// 30 s (then `timedOut` says what is still open). retry() wakes again and refetches the page's queries.
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError } from "@/lib/api";

export type WakeStageKey = "compute" | "data" | "desk";
export type WakeStageState = "pending" | "active" | "done" | "failed";
export interface WakeStage {
  key: WakeStageKey;
  state: WakeStageState;
  ms?: number | null;
}
export interface WakeStatus {
  /** Names the wake: it rises by one per wake, and a POST that joins a wake answers that wake's epoch. */
  epoch?: number;
  started_at: string | null;
  cold: boolean;
  stages: WakeStage[];
}

export const WAKE_POLL_MS = 500;
export const WAKE_TIMEOUT_MS = 30_000;

/** The wake this page follows (review finding 4): the answer of the POST that started or joined it. A GET is never read
 * from an older wake than this, so a snapshot of the previous wake (the GET raced the POST) is not shown. */
let follow: { epoch: number; settled: Promise<void> } = { epoch: 0, settled: Promise.resolve() };

function followWake(post: Promise<WakeStatus | null>): Promise<void> {
  const next: { epoch: number; settled: Promise<void> } = { epoch: 0, settled: Promise.resolve() };
  next.settled = post.then((s) => { next.epoch = s?.epoch ?? 0; }, () => undefined);
  follow = next;
  return next.settled;
}

/** Starts the wake, or joins the one in flight or in its window (force: an explicit retry, which bypasses the window), and
 * follows the epoch its answer names. Never throws: a failed POST leaves the page following nothing new. Fire and forget. */
export function startWake(force = false): Promise<void> {
  return followWake(
    fetch(force ? "/api/warm?force=true" : "/api/warm", { method: "POST", keepalive: true }).then(
      async (r) => (r.ok ? ((await r.json().catch(() => null)) as WakeStatus | null) : null),
      () => null,
    ),
  );
}

/** Every stage pending: what the page shows for a snapshot that is older than the wake it follows. */
function pendingOf(epoch: number): WakeStatus {
  return { epoch, started_at: null, cold: false, stages: (["compute", "data", "desk"] as WakeStageKey[]).map((key) => ({ key, state: "pending", ms: null })) };
}

async function readWake(): Promise<WakeStatus> {
  await follow.settled; // the page's own POST first, so this read is never ahead of the wake it follows
  const r = await fetch("/api/warm", { headers: { Accept: "application/json" } });
  if (!r.ok) throw new ApiError(r.status, r.statusText, await r.json().catch(() => null));
  const snap = (await r.json()) as WakeStatus;
  await follow.settled;
  // A snapshot of an older wake is stale: it is not shown. Pending keeps the poll going until the followed wake answers.
  return (snap.epoch ?? 0) < follow.epoch ? pendingOf(follow.epoch) : snap;
}

const isOpen = (s: WakeStage) => s.state === "pending" || s.state === "active";

/** True while a stage the wake still owes is open. desk is the page's own data: it is open until the page lands
 * (deskLanded), and the server never completes it. */
export function wakeIsOpen(status: WakeStatus | undefined, deskLanded = false): boolean {
  return !!status && status.stages.some((s) => isOpen(s) && (s.key !== "desk" || !deskLanded));
}

/** The status is polled only for compute and data: the server finishes those; desk is left to the page. A wake whose compute
 * and data are done has nothing left to say about a cold start, so its cold flag does not show (a reload inside the window). */
export const wakeIsPolling = (status: WakeStatus | undefined) => !!status && status.stages.some((s) => s.key !== "desk" && isOpen(s));

/**
 * The wake's progress. `deskLanded` is true once the page's first data has landed; until then desk stays open, and a
 * desk still open at 30 s times out like any other stage.
 */
export function useWakeStatus(deskLanded = false) {
  const qc = useQueryClient();
  const [epoch, setEpoch] = useState(0); // a retry starts a fresh query and a fresh 30 s clock
  const [clockUp, setClockUp] = useState(false);
  const clockUpRef = useRef(false);

  useEffect(() => {
    clockUpRef.current = false;
    setClockUp(false);
    const t = setTimeout(() => {
      clockUpRef.current = true;
      setClockUp(true);
    }, WAKE_TIMEOUT_MS);
    return () => clearTimeout(t);
  }, [epoch]);

  const query = useQuery({
    queryKey: ["/api/warm", epoch],
    queryFn: readWake,
    retry: false,
    refetchInterval: (q) => (wakeIsPolling(q.state.data) && !clockUpRef.current ? WAKE_POLL_MS : false),
  });

  const retry = async () => {
    await startWake(true);
    setEpoch((e) => e + 1);
    await qc.invalidateQueries();
  };

  const stages: WakeStage[] = (query.data?.stages ?? []).map((s) => (s.key === "desk" && deskLanded ? { ...s, state: "done" } : s));
  return {
    cold: (query.data?.cold ?? false) && wakeIsPolling(query.data),
    stages,
    timedOut: clockUp && wakeIsOpen(query.data, deskLanded),
    retry,
  };
}
