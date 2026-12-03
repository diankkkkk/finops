// Verify as auditor (gate 3 CS-10). A member of the auditors group reads the routing record and attempts one write,
// both under their own identity. Unity Catalog refuses the write; the panel shows the rows read and the refusal as
// the backend returned them, nothing more.
import { Button } from "@/components/shell";

import { Region } from "@/components/shell";
import type { AuditorVerifyOut, MeOut } from "@/lib/api";
import { useAuditorVerify, useMe } from "@/lib/api";
import { shortStamp } from "@/lib/contract";
import { errorText } from "@/lib/errors";
import { BusyLine } from "@/components/fraud/parts";
import selector from "@/lib/selector";

/** The backend's refusals, in plain words (router: 403 not_auditor, 409 auditor_is_approver, 503 not configured). */
export const AUDITOR_STATE_WORDS: Record<number, string> = {
  403: "Only auditors can run this check. The workspace did not confirm you are one.",
  409: "You are in both the auditors and approvers groups. An auditor cannot also approve.",
  503: "The auditor check is not set up here. No auditors group is configured.",
};

export function isAuditor(me: MeOut | undefined): boolean {
  return (me?.roles ?? []).includes("auditor");
}

/** The desk the roster resolved for the signed-in user (gate 3 CS-8), from /api/me routing_role, roles and groups.
 *  Nothing is assumed: with no resolved role the chip says so. */
export function deskOf(me: MeOut | undefined): string {
  if (!me) return "";
  const roles = me.roles ?? [];
  const groups = me.groups ?? [];
  if (me.routing_role === "approver" || roles.includes("approver")) return "approver, routing changes";
  if (roles.includes("auditor")) return "auditor, read-only";
  if (groups.some((g) => /readers/.test(g))) return "reader";
  return "no desk resolved";
}

function failureWords(e: unknown): string {
  return errorText(e, "The check did not run.", AUDITOR_STATE_WORDS);
}

function Result({ r }: { r: AuditorVerifyOut }) {
  const w = r.write_attempt;
  // Gate-3 review L6: older payloads carry only `refused`.
  const outcome = w.outcome ?? (w.refused ? "refused" : "accepted");
  return (
    <div className="ffd-auditor-result" data-testid="auditor-result">
      <p className="ffd-sub">
        Read as <span className="dc-mono">{r.principal}</span>, a member of {r.auditors_group}: {r.record.length} record
        {r.record.length === 1 ? " row" : " rows"}.
      </p>
      {r.record.length ? (
        <table className="ffd-table" data-testid="auditor-rows">
          <thead><tr><th>Proposal</th><th>Segment</th><th>Version</th><th>Approved by</th><th>Written</th></tr></thead>
          <tbody>
            {r.record.map((x) => (
              <tr key={`${x.proposal_id}-${x.segment_code}-${x.version_number}`}>
                <td className="dc-mono">{x.proposal_id}</td>
                <td className="dc-mono">{x.segment_code}</td>
                <td className="dc-mono">{x.version_number}</td>
                <td>{x.approver_email}</td>
                <td className="dc-mono">{shortStamp(x.executed_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      <p className="ffd-auditor-write" data-testid="auditor-write" data-refused={w.refused ? "true" : "false"}
         data-outcome={outcome}>
        {outcome === "refused" ? (
          <>
            Then the same identity tried {w.attempt} on <span className="dc-mono">{w.target}</span>. Refused:{" "}
            <span className="dc-mono" data-testid="auditor-error-class">{w.error_class ?? "no error class recorded"}</span>
            {w.message ? <> &middot; <span className="dc-mono ffd-quiet">{w.message}</span></> : null}.
          </>
        ) : outcome === "inconclusive" ? (
          <>
            The write failed, not on a privilege denial, so this run proves nothing. Try again.
            {w.message ? <> <span className="dc-mono ffd-quiet">{w.message}</span></> : null}
          </>
        ) : outcome === "mock" ? (
          <>Mock data, so no workspace call was made. Live, the routing table refuses this write.</>
        ) : (
          <>
            The write passed the privilege check, a governance failure. Nothing was written, but report it.
          </>
        )}
      </p>
    </div>
  );
}

export function AuditorPanel() {
  const { data: me } = useMe(selector<MeOut>());
  const verify = useAuditorVerify();
  if (!isAuditor(me)) return null;
  return (
    <Region id="fraud.auditor-verify" className="ffd-card ffd-auditor">
      <div data-testid="auditor-panel">
        <h2 className="ffd-h2">Verify as auditor</h2>
        <p className="ffd-sub">
          Reads the routing record, then tries one write as you. Table permissions refuse it.
        </p>
        <Button tone="secondary" busy={verify.isPending} busyLabel="Checking..." onClick={() => verify.mutate()} data-testid="auditor-run">
          Verify as auditor
        </Button>
        {verify.isPending ? <BusyLine>Reading the record, then trying one write as you. Nothing is written if it is refused.</BusyLine> : null}
        {verify.data ? <Result r={verify.data.data} /> : null}
        {verify.isError ? <p role="alert" className="ffd-sub" data-testid="auditor-error">{failureWords(verify.error)}</p> : null}
      </div>
    </Region>
  );
}
