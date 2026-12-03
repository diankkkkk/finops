// Reset the demo (DEMO-OPS 2026-10-24). An approver starts a new demo run from the account menu. The press queues a reset
// (one request row, written as the approver); the job starts within about a minute and writes the new run first. Nothing
// is deleted. The menu shows the state until the run ends, and the screens re-read when a run starts and when it ends.
import type { QueryClient } from "@tanstack/react-query";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { ConfirmDialog } from "@/components/shell";
import type { MeOut } from "@/lib/api";
import { describeApiError } from "@/lib/errors";
import type { DemoResetStatusOut } from "@/lib/shell-api";
import { isResetActive, useDemoReset, useDemoResetStatus } from "@/lib/shell-api";

export const RESET_LABEL = "Reset the demo";
export const RESET_NOTE = "Starts a new demo run for everyone. Approvers only.";
export const RESET_TITLE = "Reset the demo?";
export const RESET_BODY =
  "This starts a new demo run. Routing returns to version 1 and the feed restarts. " +
  "Approval history stays in the audit tables.";
export const RESET_PROVENANCE = "Recorded under your identity. The new run names you as the one who started it.";
/** The backend's refusals, in plain words (router: 403 approvers_only, 409 reset_running, 503 not_ready). */
export const RESET_WORDS: Record<number, string> = {
  403: "Only the approvers group can reset the demo.",
  409: "A reset is already running. Wait for it to finish.",
  503: "The reset is not set up here. Try again in a minute.",
};

export function isApprover(me: MeOut | undefined): boolean {
  return me?.routing_role === "approver" || (me?.roles ?? []).includes("approver");
}

export function resetFailure(e: unknown): string {
  return describeApiError(e, "The reset did not start.", RESET_WORDS).headline;
}

/** The menu's finished-run lines show for this long after the run started (the status carries no finish time). */
export const RESET_RECENT_MS = 5 * 60 * 1000;
/** When this browser session last pressed Reset the demo (ms); null after a reload or before any press. */
let resetPressedAt: number | null = null;
export function markResetPressed(now: number = Date.now()): void {
  resetPressedAt = now;
}

/** A finished run is news only when this browser started it, or it began within the last few minutes. Otherwise a reset
 *  from long ago reads as if one just happened (GAPS 2026-10-26 P1-4). */
function finishedNews(s: DemoResetStatusOut, now: number, pressedAt: number | null): boolean {
  const began = s.started_at ? Date.parse(s.started_at) : Number.NaN;
  if (Number.isNaN(began)) return false;
  if (pressedAt !== null && began >= pressedAt - 60_000) return true; // the run this browser asked for
  return now - began <= RESET_RECENT_MS;
}

/** What the menu says about the latest reset; null when none has run in this workspace or the last one is old news. */
export function resetProgress(
  s: DemoResetStatusOut | undefined,
  now: number = Date.now(),
  pressedAt: number | null = resetPressedAt,
): string | null {
  switch (s?.state) {
    case "queued":
      return "Reset requested. It starts within a minute.";
    case "running":
      return "Resetting the demo. The new run starts first, then the agent drafts.";
    case "succeeded":
      return s && finishedNews(s, now, pressedAt) ? "The demo is reset. A new run is in place." : null;
    case "failed":
      return s && finishedNews(s, now, pressedAt) ? "The reset failed. Open the demo_reset job run." : null;
    default:
      return null;
  }
}

/** Whether the screens must re-read: a run has just started (its demo run row is written first), or one has just ended. */
export function resetRefreshDue(prev: { run: number | null; state: string | undefined } | null, next: DemoResetStatusOut): boolean {
  if (!prev) return false; // the first answer: the page already shows what the run did
  const nowRunning = next.state === "running" && prev.state !== "running";
  const nowDone = next.state === "succeeded" || next.state === "failed";
  return nowRunning || (nowDone && (isResetActive(prev.state) || prev.run !== next.run_id));
}

/** Progress and refresh for an approver: polls while a request or run is active, and re-reads the screens as it changes. */
export function useResetWatch(enabled: boolean) {
  const queryClient: QueryClient = useQueryClient();
  const status = useDemoResetStatus(enabled);
  const seen = useRef<{ run: number | null; state: string | undefined } | null>(null);
  useEffect(() => {
    const d = status.data;
    if (!d) return;
    const prev = seen.current;
    seen.current = { run: d.run_id, state: d.state };
    if (resetRefreshDue(prev, d)) void queryClient.invalidateQueries();
  }, [status.data, queryClient]);
  return status;
}

/** The confirm step before the reset starts. A refused start keeps the dialog open with the reason. */
export function ResetDialog({ open, onClose, onStarted }: { open: boolean; onClose: () => void; onStarted: () => void }) {
  const queryClient = useQueryClient();
  const start = useDemoReset();
  const onConfirm = () =>
    start.mutate(undefined, {
      onSuccess: () => {
        markResetPressed();
        void queryClient.invalidateQueries({ queryKey: ["/api/demo/reset/status"] });
        start.reset();
        onClose();
        onStarted();
      },
    });
  return (
    <ConfirmDialog
      open={open}
      eyebrow="Demo run"
      title={RESET_TITLE}
      body={
        start.isError ? (
          <>
            {RESET_BODY}
            <span role="alert" className="ffd-reset-error">{" "}{resetFailure(start.error)}</span>
          </>
        ) : (
          RESET_BODY
        )
      }
      provenance={RESET_PROVENANCE}
      confirmLabel={RESET_LABEL}
      cancelLabel="Cancel"
      busy={start.isPending}
      busyLabel="Starting..."
      status="Starting the reset job. This takes about a minute."
      onConfirm={onConfirm}
      onCancel={() => {
        start.reset();
        onClose();
      }}
    />
  );
}

/** Mounted for approvers whatever the menu's state, so a finished reset refreshes the screens with the menu closed. */
export function ResetWatcher() {
  useResetWatch(true);
  return null;
}

/** The menu's reset progress line, while the menu is open (the status is read once for the page, shared by the cache). */
export function ResetProgress() {
  const status = useDemoResetStatus(true);
  const text = resetProgress(status.data);
  return text ? <span className="ffd-idmenu-note" role="status">{text}</span> : null;
}
