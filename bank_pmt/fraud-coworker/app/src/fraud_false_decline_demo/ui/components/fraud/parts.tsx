// Small pieces shared by the four screens. Everything is laid out on the coworker-ds tokens; the
// classes prefixed `ffd-` live in styles/globals.css and only arrange, never recolor, DS components.
import { IdentityChip, Reveal, Skeleton, Spinner, useDelayedFlag } from "@/components/shell";
import type { IdentityChipProps } from "@/components/shell";
import type { ReactNode } from "react";
import { Component, useLayoutEffect, useRef } from "react";

import { isNotFound } from "@/lib/query";
import { describeApiError } from "@/lib/errors";
import { useReveal } from "@/components/fraud/reveal";

/** A failed action in plain words: the headline, then one technical line (who refused, and the code). Never a bare status. */
export function ApiErrorLine({ error, what, words, testId }: { error: unknown; what: string; words?: Record<number, string>; testId?: string }) {
  const copy = describeApiError(error, what, words);
  return (
    <p role="alert" className="ffd-sub" data-testid={testId}>
      {copy.headline} <span className="dc-mono ffd-quiet">{copy.detail}</span>
    </p>
  );
}

export function SimulatedBadge() {
  return (
    <span className="ffd-sim" data-testid="simulated-badge" title="Simulated score, not vendor output">
      simulated
    </span>
  );
}

const PRESENCE_TIER: Record<string, string> = { fleet: "Fleet", you: "You", auditor: "Auditor" };

/** "Fleet: present", "Auditor: not present": the words a presence dot shows on hover. */
export function presenceLabel(tier: string, present: boolean): string {
  return `${PRESENCE_TIER[tier] ?? tier}: ${present ? "present" : "not present"}`;
}

/**
 * The coworker-ds IdentityChip, with a visible hover label on each presence dot (design critique P0-4).
 * The DS dots carry only a `title`, which shows late or not at all; this adds `data-label`, and
 * globals.css prints it on hover. The DS markup and its present/not-present pattern are unchanged.
 */
export function PresenceChip(props: IdentityChipProps) {
  const ref = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    ref.current?.querySelectorAll<HTMLElement>(".dc-idchip-pip").forEach((pip) => {
      pip.dataset.label = presenceLabel(pip.dataset.tier ?? "", pip.dataset.present === "true");
    });
  });
  return (
    <span ref={ref} className="ffd-idchip" title={props.name}>
      <IdentityChip {...props} />
    </span>
  );
}

export interface RailRow {
  label: string;
  children: ReactNode;
  /** The one thing worth checking on this screen (amber, once). */
  check?: boolean;
  /** What produced this row, shown only with "Show data sources" on (a `Source` tag). */
  source?: ReactNode;
}

/** The labeled rail: label on the left, prose on the right, one idea per row. */
export function Rail({ rows }: { rows: RailRow[] }) {
  return (
    <dl className="dc-ckpt-rail ffd-rail">
      {rows.map((r) => (
        <div className="ffd-rail-row" key={r.label}>
          <dt data-kind={r.check ? "check" : undefined}>{r.label}</dt>
          <dd data-kind={r.check ? "check" : undefined}>
            {r.children}
            {r.source ? <span className="ffd-rail-src">{r.source}</span> : null}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** A pre-sized placeholder, so loaded content never shoves a neighbor. */
/** Visually hidden words for a screen reader: the label a waiting slot shows. */
function WaitWords({ label }: { label?: string }) {
  return label ? <span className="ffd-sr-only">{label}</span> : null;
}

/** A block that waits: the kit's Reveal and Skeleton, sized to the final content. Nothing shows for the first 300 ms, then a
 * static skeleton, then a slow shimmer after 1 s; the wrapper carries aria-busy until the content lands. The wrapper is a live
 * status holding the label's words, so the step it waits for is announced. */
export function Slot({ height, label }: { height: number; label?: string }) {
  return (
    <div role="status">
      <WaitWords label={label} />
      <Reveal ready={false} fallback={<Skeleton height={height} />} />
    </div>
  );
}

/** Words that wait, inline: a skeleton the width of the words it stands for. Same timing as Slot, and the same live status. */
export function InlineSlot({ width = 96, label }: { width?: number; label?: string }) {
  const shown = useDelayedFlag(true);
  return (
    <span role="status">
      {shown ? (
        <>
          <WaitWords label={label} />
          <Skeleton className="ffd-inline-slot" width={width} height="0.95em" radius={4} />
        </>
      ) : null}
    </span>
  );
}

/** The step an action is waiting on: a spinner and one plain line. Polite, so a screen reader hears the step. */
export function BusyLine({ children }: { children: ReactNode }) {
  return <p className="ffd-busy-line" role="status" aria-live="polite"><Spinner />{children}</p>;
}

export function ScreenHead({ eyebrow, title, sub, aside }: { eyebrow: string; title: string; sub?: ReactNode; aside?: ReactNode }) {
  return (
    <div className="ffd-head">
      <div>
        <div className="dc-eyebrow">{eyebrow}</div>
        <h1 className="ffd-title">{title}</h1>
        {sub ? <p className="ffd-sub">{sub}</p> : null}
      </div>
      {aside ? <div className="ffd-head-aside">{aside}</div> : null}
    </div>
  );
}

interface BoundaryState {
  error: Error | null;
}

/** Load failures render in place of the content, in the same slot. */
/** notFound: what to show when the load answered 404, in place of the failure line. */
export class LoadBoundary extends Component<{ children: ReactNode; what: string; notFound?: ReactNode }, BoundaryState> {
  state: BoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): BoundaryState {
    return { error };
  }

  componentDidCatch(error: Error) {
    console.error("[fraud desk] a part of the page failed to render:", error);
  }

  render() {
    if (this.state.error && this.props.notFound !== undefined && isNotFound(this.state.error)) {
      return (
        <div className="ffd-card ffd-loadfail" role="status" data-testid="not-found">
          {this.props.notFound}
        </div>
      );
    }
    if (this.state.error) {
      // A load failure keeps its headline; the line under it says what the server answered (never a bare status).
      return (
        <div className="ffd-card ffd-loadfail" role="alert">
          The {this.props.what} did not load. <span className="dc-mono">{describeApiError(this.state.error, "").detail}</span>
        </div>
      );
    }
    return this.props.children;
  }
}

// coworker-ds StatusPill maps APPROVED to "Filed" (a disputes word) and takes no label override, so the
// fraud desk renders the same .dc-status pill with its own words. Tones follow DESIGN-LANGUAGE.md: a decline
// is not an error (muted, never lava); a person's approval and a live approval read teal; pending reads amber.
const DECISION_TONE: Record<string, string> = {
  Approved: "teal",
  Declined: "muted",
  "Sent to review": "slate",
  "Awaiting approval": "slate", // amber is spent on the BEFORE YOU APPROVE row, once per screen
};

/** routine: a host decision in a list (feed rows) reads quiet, so colour is left for the row worth checking. */
export function DecisionPill({ label, routine = false }: { label: string; routine?: boolean }) {
  const tone = routine ? (label === "Declined" ? "slate" : "muted") : DECISION_TONE[label] ?? "muted";
  return (
    <span className="dc-status" data-tone={tone}>
      {label}
    </span>
  );
}

// coworker-ds AuditorTrail labels every agent row "Case Agent" (the disputes product name, on the voice kill
// list) and shows raw event codes. Same ledger markup and classes, fraud desk words.
const EVENT_LABEL: Record<string, string> = {
  segment_metrics_read: "Read the segment results",
  metrics_read: "Read the segment results",
  metrics_not_read: "Could not read the segment results",
  candidate_selected: "Picked the segments to change",
  no_candidate: "Found nothing worth changing",
  no_change: "Ended the run with no change",
  replay_computed: "Replayed the last 15 days",
  replay_run: "Replayed the last 15 days",
  card_drafted: "Drafted the proposal",
  proposal_drafted: "Drafted the proposal",
  proposal_recorded: "Recorded the proposal",
  analyst_approved: "Approved the change",
  routing_write_refused: "Write refused, no matching approval",
};

export function eventLabel(event: string): string {
  const v = /^routing_v(\d+)_written$/.exec(event);
  return v ? `Wrote routing version ${v[1]}` : EVENT_LABEL[event] ?? event.replaceAll("_", " ");
}

export type TrailRow = {
  seq: number; event: string; isAgent: boolean; actorIdentity?: string; source: string; time: string; contentHash: string;
  /** The row's computed check (gate 3 CS-6). Absent means nobody checked it, and the row says so. */
  check?: { status: "passed" | "failed" | "not_checked"; detail: string } | null;
};

const CHECK_WORDS = { passed: "\u2713 check passed", failed: "check failed", not_checked: "not checked" } as const;

export function FraudTrail({ rows, agentName }: { rows: TrailRow[]; agentName: string }) {
  // The source and the content hash are machinery: they show with "Show data sources" on, and the ledger grid drops them off.
  const revealed = useReveal();
  const cols: { label: string; key: string; detail?: boolean }[] = [
    { label: "Seq", key: "seq" }, { label: "Event", key: "event" }, { label: "Actor", key: "actor" }, { label: "Role", key: "role" },
    { label: "Source", key: "source", detail: true }, { label: "Time", key: "time" }, { label: "Content hash", key: "hash", detail: true },
    { label: "Integrity", key: "integrity" },
  ];
  const shown = cols.filter((c) => !c.detail || revealed);
  return (
    <div className="dc-table-card" data-testid="trail" data-detail={revealed ? "on" : "off"}>
      <div className="dc-ledger-row dc-ledger-head">{shown.map((c) => <span key={c.key}>{c.label}</span>)}</div>
      {rows.map((r) => (
        <div className="dc-ledger-row" key={r.seq}>
          <span className="dc-led-seq">{String(r.seq).padStart(2, "0")}</span>
          <span className="dc-led-event">{eventLabel(r.event)}</span>
          <span className="dc-led-actor">
            <span className="dc-diamond" data-actor={r.isAgent ? "agent" : "human"} aria-hidden="true" />
            {r.isAgent ? agentName : r.actorIdentity || "analyst"}
          </span>
          <span className="dc-led-autonomy">{r.isAgent ? "proposes" : "decides"}</span>
          {revealed ? <span className="dc-led-src">{r.source}</span> : null}
          <span className="dc-led-time">{r.time}</span>
          {revealed ? <span className="dc-led-hash">{r.contentHash}</span> : null}
          <span className="dc-led-integrity" data-check={r.check?.status ?? "not_checked"} title={r.check?.detail ?? "No integrity check has run on this row."}>
            {CHECK_WORDS[r.check?.status ?? "not_checked"]}
          </span>
        </div>
      ))}
    </div>
  );
}
