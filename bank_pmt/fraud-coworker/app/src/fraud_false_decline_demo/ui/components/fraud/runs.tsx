// Per-presenter runs (docs/PER-PRESENTER-RUNS-PLAN.md), dark-launched. An approver presses Start my run in the account
// menu; start_run forks their own Lakebase branch (ttl 2h) within about a minute. The run chip in the top bar says where
// their run is (being started, open until a time, refused, or ended), or where their join is. Others join a run by
// picking it from the open runs (no ID is typed; a ?run= link preselects one) and a hat (viewer, auditor or co-approver). With the flag off every piece here renders nothing.
import type { ReactNode } from "react";
import { useEffect, useState } from "react";

import "@/styles/runs.css";
import type { QuorumOut, RunOut } from "@/lib/api";
import { useMe } from "@/lib/api";
import selector from "@/lib/selector";
import { describeApiError, CODE_WORDS } from "@/lib/errors";
import type { MyJoin, MyRun, RunHat } from "@/lib/shell-api";
import { isApprover } from "@/components/fraud/reset";
import { useJoinRun, useMyJoin, useMyRun, useOpenRuns, useStartMyRun } from "@/lib/shell-api";
import { BusyLine } from "@/components/fraud/parts";
import { Button, Spinner } from "@/components/shell";

export const START_LABEL = "Start my run";
export const START_NOTE = "Your copy of the demo, open for 2 hours.";
/** The backend's refusals, in plain words (router: 403 approvers_only, 409 run_open, 503 not_ready). */
export const START_WORDS: Record<number, string> = {
  403: "Only the approvers group can start a run.",
  409: "Your run is already open.",
  503: "Runs are not set up in this deployment, or the start did not go through. Try again in a minute.",
};

export function startFailure(e: unknown): string {
  return describeApiError(e, "Your run did not start.", START_WORDS).headline;
}

const clock = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "";

/** One line about the presenter's run, or null when runs are off or they have not started one. */
export function runLine(run: MyRun | undefined): string | null {
  if (run === undefined || run === "off") return null;
  const r: RunOut = run;
  switch (r.state) {
    case "queued":
      return "Starting your run. This takes about a minute.";
    case "started":
      return `${r.run_name ? `Your run ${r.run_name}.` : "Your run."} Ends ${clock(r.expires_at)}.`;
    case "refused":
      return `Your run did not start: ${r.message ?? "no reason given"}`;
    case "ended":
      return `Your run ended ${clock(r.expires_at)}.`;
    default:
      return null;
  }
}

export const JOIN_LABEL = "Join a run";
export const COPY_LABEL = "Copy join link";
/** Join a run lists the open runs and takes no typed ID. A joiner who opens a ?run= link gets that run preselected. */
export const NONE_OPEN = "No run is open right now. Ask your presenter to start one.";
export const RUN_NEEDED = "Choose the run you are joining.";
export const LOOKING = "Looking for open runs.";
/** How long a join may stay queued before the dialog says so (the join job takes a few minutes to serve a request). */
export const JOIN_WAIT_MS = 90_000;
export const JOIN_TIMEOUT = "Your join has not been answered after a minute and a half. Ask your presenter whether the run is still open.";
/** The hats, in the order the cards show. The name is the card's title, the line is its one description. */
export const HATS: { hat: RunHat; name: string; line: string }[] = [
  { hat: "viewer", name: "Viewer", line: "See the run as it happens." },
  { hat: "auditor", name: "Auditor", line: "Check the record. You cannot change it." },
  { hat: "co_approver", name: "Co-approver", line: "A second approval on every change." },
];
const HAT_NAMES: Record<RunHat, string> = { viewer: "viewer", auditor: "auditor", co_approver: "co-approver" };
const HAT_TITLES: Record<RunHat, string> = { viewer: "Viewer", auditor: "Auditor", co_approver: "Co-approver" };

/** The one line for a join link or run name that is not open: a bad format, an unknown run, or a run that ended. */
export const CLOSED_RUN = "That run is not open. Ask your presenter for a new link.";
export const HAT_NEEDED = "Choose a hat to join.";

export const JOIN_WORDS: Record<number, string> = {
  400: CLOSED_RUN,
  403: "Your account cannot ask to join a run here.",
  404: CLOSED_RUN,
  409: "You already asked to join a run. Wait for that one to finish.",
  503: "Runs are not set up in this deployment, or the join did not go through. Try again in a minute.",
};

/** The codes that mean the run is not open. The caller's words win over the shared map (describeApiError). */
const CLOSED_CODES = ["bad_run_name", "run_not_found", "run_ended"];

/** The join's own copy for the codes it meets. The shared internal_error line is generic, so the join words it itself. */
export const JOIN_CODE_WORDS: Record<string, string> = {
  internal_error: "The join did not go through. Try again.",
  bad_run_name: CLOSED_RUN,
  run_not_found: CLOSED_RUN,
  run_ended: CLOSED_RUN,
  not_eligible: CODE_WORDS.not_eligible,
  owner_cannot_co_approve: CODE_WORDS.owner_cannot_co_approve,
};

export function joinFailure(e: unknown): string {
  return describeApiError(e, "The join did not go through.", JOIN_WORDS, JOIN_CODE_WORDS).headline;
}

/** The run named by a join link's ?run=, the way the backend reads it (kit parse_run_name); null if none. */
export function runFromSearch(search: string): string | null {
  const v = new URLSearchParams(search).get("run")?.trim().toLowerCase() ?? "";
  return /^run-[0-9a-f]{8}$/.test(v) ? v : null;
}

export function joinLink(runName: string, origin: string): string {
  return `${origin}/?run=${runName}`;
}

export function joinLine(j: MyJoin | undefined): string | null {
  if (j === undefined || j === "off") return null;
  const name = j.run_name ?? "the run";
  const hat = j.hat ? HAT_NAMES[j.hat] : "a hat";
  switch (j.state) {
    case "queued": return `Joining ${name} as ${hat}. This can take a few minutes.`;
    case "joined": return `You are in ${name} as ${hat} until ${clock(j.expires_at)}.`;
    case "refused":
      if (j.code && CLOSED_CODES.includes(j.code)) return CLOSED_RUN;
      return `You did not join ${name}: ${(j.code && CODE_WORDS[j.code]) || j.message || "no reason given"}`;
    case "ended": return `${name} ended ${clock(j.expires_at)}.`;
    default: return null;
  }
}

/** A run's change that waits for its second approval (ADR 0023 item 7), or null. */
export function coApprovalLine(q: QuorumOut | null | undefined): string | null {
  if (!q || q.needed < 2 || q.approved_by.length === 0 || q.approved_by.length >= q.needed) return null;
  return `Approved by ${q.approved_by[0]}. This run has a co-approver, so a second person must approve before routing changes. ` +
    `The first approval counts until ${clock(q.expires_at)}.`;
}

/** Copies the owner's join link and says so for two seconds. The copy can fail (no clipboard permission): then it says so. */
export function useCopyJoinLink(runName: string) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const t = setTimeout(() => setState("idle"), 2000);
    return () => clearTimeout(t);
  }, [state]);
  const copy = () => {
    void navigator.clipboard.writeText(joinLink(runName, window.location.origin)).then(
      () => setState("copied"),
      () => setState("failed"),
    );
  };
  return { state, copy };
}

const COPY_ICON = (
  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
    <rect x="5" y="5" width="8.5" height="8.5" rx="1.5" />
    <path d="M3 10.5V3.5A1.5 1.5 0 0 1 4.5 2H11" />
  </svg>
);
const CHECK_ICON = (
  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
    <path d="M3 8.5l3 3 7-7" />
  </svg>
);

/** A run name in the chip: the one fixed-width piece of it, set in the mono face. */
const idText = (name: string | null | undefined) => <span className="dc-mono ffd-run-chip-id">{name ?? "the run"}</span>;
/** The end time, the chip's last piece. Narrow windows hide it (runs.css); the chip's title still says it. */
const ends = (iso: string | null | undefined) => <span className="ffd-run-chip-ends"> · Ends {clock(iso)}</span>;

/** The run chip in the top bar: the presenter's own run (with Copy join link while it is open), or the join. Renders nothing
 * while runs are off or there is no run and no join. A chip, not a band: it takes the top bar's control height and type. */
export function RunChip() {
  const mine = useMyRun();
  const joined = useMyJoin(useRunsOn() === true);
  const own = runLine(mine.data);
  const j = joined.data !== undefined && joined.data !== "off" ? joined.data : undefined;
  const m = mine.data !== undefined && mine.data !== "off" ? mine.data : undefined;
  const openRun = m?.state === "started" && m.run_name ? m.run_name : null;
  const copy = useCopyJoinLink(openRun ?? "");
  if (own === null && (joinLine(joined.data) === null)) return null;
  let text: ReactNode;
  let tone: "info" | "risk" = "info";
  if (own !== null && m) {
    switch (m.state) {
      case "queued": text = "Starting your run"; break;
      case "started": text = <>{idText(m.run_name)}{ends(m.expires_at)}</>; break;
      case "refused": text = "Your run did not start"; tone = "risk"; break;
      case "ended": text = `Your run ended ${clock(m.expires_at)}`; tone = "risk"; break;
      default: text = ""; break;
    }
  } else if (j) {
    switch (j.state) {
      case "queued": text = <>Joining {idText(j.run_name)}</>; break;
      case "joined": text = <>{j.hat ? HAT_TITLES[j.hat] : "Joined"} · {idText(j.run_name)}{ends(j.expires_at)}</>; break;
      case "refused": text = "Not joined"; tone = "risk"; break;
      case "ended": text = <>{idText(j.run_name)} ended {clock(j.expires_at)}</>; tone = "risk"; break;
      default: text = ""; break;
    }
  } else {
    return null;
  }
  const sentence = own ?? joinLine(j) ?? "";
  const shown = copy.state === "copied" ? "Link copied" : copy.state === "failed" ? "Copy failed" : text;
  return (
    <span className="ffd-run-chip" data-tone={tone} data-testid="run-chip" title={sentence}>
      <span className="ffd-run-chip-text" aria-live="polite">{shown}</span>
      {openRun ? (
        <button type="button" className="ffd-run-chip-copy" aria-label={COPY_LABEL} title={COPY_LABEL} onClick={copy.copy}>
          {copy.state === "copied" ? CHECK_ICON : COPY_ICON}
        </button>
      ) : null}
    </span>
  );
}

/** Join a run: pick one of the open runs (or the one a ?run= link names), a hat, one request. Each run and each hat is a
 * card; the Join button needs both. Nobody types a run ID. */
export function JoinRunPanel({ open, onClose, initial = "" }: { open: boolean; onClose: () => void; initial?: string }) {
  const [picked, setPicked] = useState(initial);
  const [hat, setHat] = useState<RunHat | null>(null);
  const [waitedOut, setWaitedOut] = useState(false);
  const join = useJoinRun();
  const { data } = useMyJoin(open);
  const { data: openRuns } = useOpenRuns(open);
  useEffect(() => { if (open && initial) setPicked(initial); }, [open, initial]);
  // The open runs, as the server lists them. "off" (runs are off here) lists none.
  const loaded = openRuns !== undefined;
  const list = openRuns !== undefined && openRuns !== "off" ? openRuns.runs.filter((r) => r.run_name) : [];
  // The run chosen: the card picked, or a link's run while it is open, or the only open run when no link named one.
  const chosen = list.find((r) => r.run_name === picked)?.run_name ?? (!initial && list.length === 1 ? list[0].run_name ?? null : null);
  const linkClosed = initial !== "" && loaded && !list.some((r) => r.run_name === initial);
  // The polled state wins once it says more than none; the POST's queued answer would otherwise stay on screen.
  const polled = data !== undefined && data !== "off" && data.state !== "none" ? data : undefined;
  const current: MyJoin | undefined = polled ?? join.data ?? data;
  const waiting = current !== undefined && current !== "off" && current.state === "queued";
  // A queued join that is still queued after JOIN_WAIT_MS says so, plainly, instead of leaving the screen as it was.
  useEffect(() => {
    if (!waiting) return;
    const t = setTimeout(() => setWaitedOut(true), JOIN_WAIT_MS);
    return () => clearTimeout(t);
  }, [waiting]);
  useEffect(() => { if (!open) setWaitedOut(false); }, [open]);
  if (!open) return null;
  const fieldLine = join.isError || join.isPending ? null
    : linkClosed ? CLOSED_RUN
    : loaded && list.length === 0 ? NONE_OPEN
    : null;
  const result = join.isError ? joinFailure(join.error) : waitedOut && waiting ? JOIN_TIMEOUT : joinLine(current);
  return (
    <div className="dc-overlay" role="presentation" onClick={onClose}>
      <div className="dc-dialog ffd-join" role="dialog" aria-modal="true" aria-label={JOIN_LABEL} data-testid="join-run"
           onClick={(e) => e.stopPropagation()}>
        <div className="ffd-join-head">
          <h2 className="ffd-join-title">{JOIN_LABEL}</h2>
          <button type="button" className="ffd-join-close" onClick={onClose}>Close</button>
        </div>
        {!loaded ? <p className="ffd-sub" role="status">{LOOKING}</p> : null}
        {fieldLine ? <p className={fieldLine === CLOSED_RUN ? "ffd-sub ffd-join-warn" : "ffd-sub"} role="status">{fieldLine}</p> : null}
        {list.length > 0 ? (
          <div role="radiogroup" aria-labelledby="ffd-join-run" className="ffd-hats">
            <span id="ffd-join-run" className="ffd-join-label">Run</span>
            {list.map((r) => (
              <label key={r.run_name} className="ffd-hat" data-checked={chosen === r.run_name || undefined}>
                <input type="radio" name="run" value={r.run_name ?? ""} checked={chosen === r.run_name}
                       aria-labelledby={`ffd-run-name-${r.run_name}`} aria-describedby={`ffd-run-line-${r.run_name}`}
                       onChange={() => { setPicked(r.run_name ?? ""); join.reset(); }} />
                <span id={`ffd-run-name-${r.run_name}`} className="ffd-hat-name dc-mono">{r.run_name}</span>
                <span id={`ffd-run-line-${r.run_name}`} className="ffd-hat-line">
                  {r.presenter ? `${r.presenter}'s run` : "A run"}. Ends {clock(r.expires_at)}.
                </span>
              </label>
            ))}
          </div>
        ) : null}
        {list.length > 1 && !chosen ? <p className="ffd-sub">{RUN_NEEDED}</p> : null}
        <div role="radiogroup" aria-labelledby="ffd-join-hat" className="ffd-hats">
          <span id="ffd-join-hat" className="ffd-join-label">Hat</span>
          {HATS.map((h) => (
            <label key={h.hat} className="ffd-hat" data-checked={hat === h.hat || undefined}>
              <input type="radio" name="hat" value={h.hat} checked={hat === h.hat} aria-labelledby={`ffd-hat-name-${h.hat}`}
                     aria-describedby={`ffd-hat-${h.hat}`} onChange={() => { setHat(h.hat); join.reset(); }} />
              <span id={`ffd-hat-name-${h.hat}`} className="ffd-hat-name">{h.name}</span>
              <span id={`ffd-hat-${h.hat}`} className="ffd-hat-line">{h.line}</span>
            </label>
          ))}
        </div>
        <div className="ffd-join-actions">
          <Button tone="primary" busy={join.isPending} busyLabel="Joining..." disabled={!chosen || !hat || join.isPending}
                  onClick={() => { if (chosen && hat) { setWaitedOut(false); join.mutate({ run: chosen, hat }); } }}>Join</Button>
          {!hat ? <p className="ffd-sub">{HAT_NEEDED}</p> : null}
        </div>
        {join.isPending && chosen && hat ? <BusyLine>{`Joining ${chosen} as ${HAT_NAMES[hat]}. This can take a few minutes.`}</BusyLine> : null}
        {!join.isPending && result ? <p className="ffd-sub" role="status">{result}</p> : null}
      </div>
    </div>
  );
}

/** The account menu's Copy join link, for the owner of an open run. */
export function CopyJoinLinkItem() {
  const { data } = useMyRun();
  const open = data !== undefined && data !== "off" && data.state === "started" && data.run_name ? data.run_name : null;
  const { state, copy } = useCopyJoinLink(open ?? "");
  if (!open) return null;
  return (
    <>
      <button type="button" role="menuitem" className="ffd-idmenu-item" onClick={copy}>
        {COPY_LABEL}
      </button>
      {state === "copied" ? <span className="ffd-idmenu-note">Link copied.</span> : state === "failed" ? <span className="ffd-idmenu-note">Copy failed.</span> : null}
    </>
  );
}

/** Asks the account menu to open Join a run (it owns the dialog). Any screen can ask, so no screen keeps its own copy. */
export const JOIN_RUN_REQUEST = "ffd-join-run-request";
export function requestJoinRun(): void {
  window.dispatchEvent(new Event(JOIN_RUN_REQUEST));
}

/** The hat this person wears in a run they joined (a joined viewer sees that run's proposals), or null. */
export function useViewerHat(): RunHat | null {
  const { data } = useMyJoin(useRunsOn() === true);
  return data !== undefined && data !== "off" && data.state === "joined" ? (data.hat ?? null) : null;
}

/** On a proposal that is the live record, while runs are on and this person has no run of their own (and no join): the
 * steer to start one or join one. The server serves the live record exactly to a person with neither, so the proposal is
 * the live record for them. Renders nothing otherwise, and approving stays clickable either way. */
export function LiveRecordSteer({ liveRecord }: { liveRecord: boolean }) {
  const { data } = useMyRun();
  const { data: me } = useMe(selector());
  const hat = useViewerHat();
  const start = useStartMyRun();
  if (!liveRecord || data === undefined || data === "off" || data.state !== "none" || hat !== null) return null;
  // The server 403s Start my run for a person who is not an approver (review finding 7), so only approvers see it. Anyone
  // can join a run in a hat, so Join a run is offered to everyone.
  const approver = isApprover(me);
  return (
    <div className="ffd-run-steer" data-testid="live-record-steer">
      <p className="ffd-sub">
        {approver ? "This is the bank's live record. Start your run or join one to approve." : "This is the bank's live record. Join a run to follow a change."}
      </p>
      <div className="ffd-actions">
        {approver ? (
          <Button tone="secondary" busy={start.isPending} busyLabel="Starting..." onClick={() => start.mutate()}>{START_LABEL}</Button>
        ) : null}
        <Button tone="tertiary" onClick={requestJoinRun}>{JOIN_LABEL}</Button>
      </div>
      {start.isPending ? <BusyLine>Starting your run. This takes about a minute.</BusyLine> : null}
      {start.isError ? <p role="alert" className="ffd-sub">{startFailure(start.error)}</p> : null}
    </div>
  );
}

/** The account menu's Start my run, for approvers, when runs are on and no run of theirs is open or starting. */
export function StartRunItem({ onDone }: { onDone: () => void }) {
  const { data, errorUpdatedAt } = useMyRun();
  const start = useStartMyRun();
  // The run lookup failed: the approver keeps the item, disabled, with the reason. Opening the menu again retries the lookup.
  // errorUpdatedAt, not isError: a retry of a lookup that never loaded flips isError off, and that flip must not remount the item.
  if (data === undefined && errorUpdatedAt > 0) {
    return (
      <>
        <button type="button" role="menuitem" className="ffd-idmenu-item" disabled>{START_LABEL}</button>
        <span className="ffd-idmenu-note">Your run status did not load. Open this menu again to retry.</span>
      </>
    );
  }
  if (data === undefined || data === "off" || data.state === "queued" || data.state === "started") return null;
  return (
    <>
      {/* A menuitem (the kit Button has no role): the kit's Spinner and aria-busy show the wait instead. */}
      <button type="button" role="menuitem" className="ffd-idmenu-item" disabled={start.isPending} aria-busy={start.isPending || undefined}
              onClick={() => start.mutate(undefined, { onSettled: onDone })}>
        {start.isPending ? <><Spinner />Starting...</> : START_LABEL}
      </button>
      <span className="ffd-idmenu-note">
        {start.isPending ? "Starting your run. This takes about a minute." : start.isError ? startFailure(start.error) : START_NOTE}
      </span>
    </>
  );
}

/** Whether per-presenter runs are on in this deployment: the server's own setting, on /api/me (MeOut.runs_on). Undefined
 * until /api/me answers. Not the run lookup: that one can fail on its own, and a failure says nothing about the setting. */
export function useRunsOn(): boolean | undefined {
  const { data } = useMe(selector());
  return data?.runs_on;
}

/** Whether the run lookup failed and has not loaded. The lookup decides what the approver's run shows, never whether runs are on. */
export function useRunsLookupErrored(): boolean {
  const { data, errorUpdatedAt } = useMyRun();
  return data === undefined && errorUpdatedAt > 0;
}
