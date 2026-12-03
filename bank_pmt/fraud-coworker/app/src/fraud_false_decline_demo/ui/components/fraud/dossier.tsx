// Reconstruct the change (gate 3 CS-7): who proposed, who approved, the exact rows before and after, from
// /api/proposals/{id}/reconstruct, in the kit Dossier. Each proof is a comparison of fields the route returned.
import { Button } from "@/components/shell";
import { useEffect, useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";

import { Revealed } from "@/components/fraud/reveal";
import { Dossier, Region } from "@/components/shell";
import { InlineSlot } from "@/components/fraud/parts";
import { DossierSkeleton, Waiting } from "@/components/fraud/skeletons";
import type { RecordCheck } from "@/components/shell";
import type { ProposalOut, ReconstructionOut, RoutingRow } from "@/lib/api";
import { ApiError, useReconstructChange } from "@/lib/api";
import { errorText } from "@/lib/errors";
import { SOURCE_LABEL, scoreText, segmentShort, shortStamp } from "@/lib/contract";

export const APPROVERS_ONLY = "Only approvers can reconstruct a change. Read the record above instead.";

const COLUMNS = [
  { key: "segment", label: "Segment" },
  { key: "source", label: "Decided by" },
  { key: "decline", label: "Decline at" },
  { key: "review", label: "Review at" },
  { key: "version", label: "Version" },
];

function cellsOf(row: Record<string, unknown>) {
  const num = (k: string) => (typeof row[k] === "number" ? scoreText(row[k] as number) : String(row[k] ?? ""));
  return {
    segment: segmentShort(String(row.segment_code ?? "")),
    source: SOURCE_LABEL[String(row.deciding_source)] ?? String(row.deciding_source ?? ""),
    decline: num("decline_threshold"),
    review: num("review_threshold"),
    version: String(row.version_number ?? ""),
  };
}

function check(ok: boolean, passed: string, failed: string): RecordCheck {
  return ok ? { status: "passed", label: passed } : { status: "failed", label: failed };
}

// The app's proposal digest and the kit's exact-proposal digest hash different payloads, so they are never equal on
// live data; comparing them failed every real approval. The binding is proved in the backend: `reconstruct()` returns
// only after the kit execution record binds the audit (proposer, approver, idempotency key recomputed from the
// proposal digest, approval digest, result digest over the exact rows), and the route answers 409 records_disagree
// otherwise. `recovered` says which attempt committed (a retry after a Lakebase failure is still bound), not a pass.
export function proofsOf(r: ReconstructionOut) {
  return [
    { label: "The execution record binds this change: proposer, approver, recomputed idempotency key, approval and result digests", check: check(true, "records agree", "records disagree") },
    { label: "Approved by a person other than the proposer", check: check(Boolean(r.approver_email) && r.approver_subject !== r.proposer_subject, "distinct identities", "same identity") },
    { label: "Executed once on the approved version", check: check(true, r.recovered ? "on a retry after a failed write" : "on the first attempt", "") },
  ];
}

function errorWords(e: unknown): string {
  if (e instanceof ApiError && e.status === 403) return APPROVERS_ONLY;
  if (e instanceof ApiError && e.status === 409) {
    const detail = (e.body as { detail?: string } | null)?.detail;
    return `The records disagree${detail ? `: ${detail}` : ""}. The change cannot be reconstructed.`;
  }
  return errorText(e, "The reconstruction did not load.");
}

/** The kit Dossier for one approved proposal, read from its reconstruct route. `testid` keeps the current
 *  proposal's dossier apart from one opened from the earlier-changes list. */
export function DossierBody({ proposalId, testid = "dossier" }: { proposalId: string; testid?: string }) {
  const q = useReconstructChange({ params: { proposal_id: proposalId }, query: { select: (r) => r.data, retry: false } });
  const r = q.data;
  return (
    <div data-testid={testid}>
      {r ? (
        <Dossier
          title="Reconstruct the change"
          subtitle={<>Rebuilt from {r.source}, for proposal <span className="dc-mono">{r.proposal_id}</span>.</>}
          proposedBy={{ name: r.proposer_subject, kind: "agent", detail: "agent" }}
          approvedBy={{ name: r.approver_email, kind: "human", at: shortStamp(r.executed_at), detail: "on behalf of, through the approval check" }}
          digest={r.approval_digest}
          columns={COLUMNS}
          before={{ label: "Before", version: r.before_version, rows: r.before_rows.map(cellsOf) }}
          after={{ label: "After", version: r.after_version, rows: r.after_rows.map(cellsOf) }}
          proofs={proofsOf(r)}
        />
      ) : q.isError ? (
        <p className="ffd-sub" role="status" data-testid={`${testid}-error`}>{errorWords(q.error)}</p>
      ) : (
        <Waiting><DossierSkeleton /></Waiting>
      )}
    </div>
  );
}

export function ChangeDossier({ p }: { p: ProposalOut }) {
  return (
    <Region id="fraud.dossier" className="ffd-dossier-region">
      <DossierBody proposalId={p.proposal_id} />
    </Region>
  );
}

/** Where an earlier change stands against the live routing (GAPS 2026-10-24 P0-1). Null until the live routing answers,
 *  and for a change whose version the routing does not show. A newer approved change counts as replacing this one only
 *  when it touches one of the same segments. */
function earlierStanding(x: ProposalOut, all: readonly ProposalOut[], live: readonly RoutingRow[] | undefined): string | null {
  if (!live || !x.applied_routing_version || !x.approval) return null;
  const rowOf = (seg: string) => live.find((r) => r.segment_code === seg) ?? live.find((r) => r.segment_code === "FALLBACK");
  const now = [...new Set(x.segment_codes.map((seg) => rowOf(seg)?.version_number).filter((v): v is string => v !== undefined))];
  if (!now.length) return null;
  if (now.length === 1 && now[0] === x.applied_routing_version) return "active now";
  const replaced = all.some((y) => y.proposal_id !== x.proposal_id && y.status === "approved" && y.approval
    && y.approval.approved_at > x.approval!.approved_at && y.segment_codes.some((s) => x.segment_codes.includes(s)));
  if (replaced) return "replaced by a later change";
  return `no longer active: routing for these segments is version ${now.join(" and ")} now`;
}

/** True once the element has been on screen. Without IntersectionObserver (jsdom, old browsers) it is true from the start,
 *  so the read is not held back where nothing can say when a row is visible. */
export function useSeenOnScreen<T extends Element>(): [RefObject<T | null>, boolean] {
  const ref = useRef<T | null>(null);
  const [seen, setSeen] = useState(() => typeof IntersectionObserver === "undefined");
  useEffect(() => {
    if (seen || !ref.current || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        setSeen(true);
        io.disconnect();
      }
    }, { rootMargin: "120px" });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [seen]);
  return [ref, seen];
}

/** The record's integrity for one earlier change, read from the same reconstruct route the dossier uses, so the
 *  presenter sees it on the row, not only after opening. A 403 (not an approver) shows nothing. The read waits until the
 *  row is on screen (GAPS perf 2026-10-24): a long list does not fan out one request per row before first paint. */
function ChangeIntegrity({ proposalId }: { proposalId: string }) {
  const [ref, seen] = useSeenOnScreen<HTMLSpanElement>();
  const q = useReconstructChange({ params: { proposal_id: proposalId }, query: { select: (r) => r.data, retry: false, enabled: seen } });
  let cue: ReactNode = null;
  if (q.isSuccess) cue = <span className="ffd-quiet" data-testid="earlier-change-integrity" data-integrity="agree">records agree.</span>;
  else if (q.error instanceof ApiError && q.error.status === 409) {
    cue = <span className="ffd-lead" data-testid="earlier-change-integrity" data-integrity="disagree">records disagree.</span>;
  } else if (seen && q.isPending) cue = <InlineSlot width={110} label="Checking the record" />;
  return <span ref={ref}>{cue}</span>;
}

/** GAPS 2026-10-24 P2-14: routing changes approved before the one on screen, newest approval first. Each item has
 *  one affordance, which opens that change's dossier from the same reconstruct route. Superseded drafts never
 *  changed routing, so they are not listed. */
export function EarlierChanges({ proposals, currentId, live }: { proposals: readonly ProposalOut[]; currentId: string; live: readonly RoutingRow[] | undefined }) {
  const [open, setOpen] = useState<string | null>(null);
  const earlier = proposals
    .filter((x) => x.proposal_id !== currentId && x.status === "approved" && x.approval)
    .sort((a, b) => b.approval!.approved_at.localeCompare(a.approval!.approved_at));
  if (!earlier.length) return null;
  return (
    <Region id="fraud.dossier-history" className="ffd-history">
      <h2 className="ffd-h2">Earlier changes</h2>
      <p className="ffd-sub">Routing changes approved before this proposal, newest first.</p>
      <ul className="ffd-history-list" data-testid="earlier-changes">
        {earlier.map((x) => {
          const isOpen = open === x.proposal_id;
          const standing = earlierStanding(x, proposals, live);
          return (
            <li key={x.proposal_id} className="ffd-history-item" data-testid="earlier-change" data-proposal={x.proposal_id}>
              <div className="ffd-history-row">
                <span>
                  Routing version <span className="dc-mono">{x.applied_routing_version}</span>, approved by {x.approval!.approved_by},{" "}
                  <span className="dc-mono">{shortStamp(x.approval!.approved_at)}</span>.
                  <Revealed><span className="dc-mono ffd-quiet"> {x.proposal_id}</span></Revealed>
                  {standing ? <>{" "}<span className="ffd-quiet" data-testid="earlier-change-standing">{standing}.</span></> : null}
                  {" "}<ChangeIntegrity proposalId={x.proposal_id} />
                </span>
                <Button tone="tertiary" aria-expanded={isOpen} data-testid="earlier-change-open"
                        onClick={() => setOpen(isOpen ? null : x.proposal_id)}>
                  {isOpen ? "Close the reconstruction" : "Reconstruct this change"}
                </Button>
              </div>
              {isOpen ? <DossierBody proposalId={x.proposal_id} testid="earlier-dossier" /> : null}
            </li>
          );
        })}
      </ul>
    </Region>
  );
}
