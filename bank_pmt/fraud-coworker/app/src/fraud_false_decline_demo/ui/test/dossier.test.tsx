import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { APPROVERS_ONLY, proofsOf } from "@/components/fraud/dossier";
import type { ProposalOut, ProposalsOut, ReconstructionOut } from "@/lib/api";
import { SNAP, installApi, renderAt } from "./harness";

const approved = SNAP["GET /api/proposals approved"];
const rec = SNAP["GET /api/proposals/reconstruct"].body as ReconstructionOut;

describe("reconstruct the change", () => {
  it("is not shown before approval", async () => {
    installApi();
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    expect(screen.queryByTestId("dossier")).toBeNull();
  });

  it("shows who proposed, who approved and the rows before and after, in the decision record", async () => {
    installApi({ "GET /api/proposals": approved });
    renderAt("/proposals");
    const d = await screen.findByTestId("dossier");
    expect(d.closest("[data-extension]")).toHaveAttribute("data-region", "decision-record");
    expect(await within(d).findByText(rec.approver_email, { exact: false })).toBeInTheDocument();
    expect(d).toHaveTextContent(rec.proposer_subject);
    expect(d).toHaveTextContent(rec.approval_digest);
    expect(d).toHaveTextContent("Before");
    expect(d).toHaveTextContent("After");
  });

  it("computes each proof from the returned fields, and fails one that does not hold", () => {
    expect(proofsOf(rec).map((p) => p.check.status)).toEqual(["passed", "passed", "passed"]);
    // Live data: the app and kit digests hash different payloads and never match; that is not a failure.
    const live = { ...rec, kit_proposal_digest: "f".repeat(64), recovered: false };
    expect(proofsOf(live).map((p) => p.check.status)).toEqual(["passed", "passed", "passed"]);
    expect(proofsOf({ ...rec, recovered: true })[2].check.label).toBe("on a retry after a failed write");
    const selfApproved = { ...rec, approver_subject: rec.proposer_subject };
    expect(proofsOf(selfApproved).map((p) => p.check.status)).toEqual(["passed", "failed", "passed"]);
  });

  it("says the records disagree when the reconstruction refuses (409 records_disagree)", async () => {
    installApi({
      "GET /api/proposals": approved,
      [`GET /api/proposals/${rec.proposal_id}/reconstruct`]: { status: 409, body: { error: "records_disagree", detail: "the audited rows are not exactly the proposed rows" } },
    });
    renderAt("/proposals");
    const err = await screen.findByTestId("dossier-error");
    expect(err).toHaveTextContent("The records disagree: the audited rows are not exactly the proposed rows");
  });

  it("lists earlier approved changes newest first, never a superseded draft, and opens each one's dossier (GAPS P2-14)", async () => {
    const cur = (SNAP["GET /api/proposals"].body as ProposalsOut).proposals[0];
    const done = (approved.body as ProposalsOut).proposals[0];
    const earlier = (id: string, at: string, version: string): ProposalOut =>
      ({ ...done, proposal_id: id, applied_routing_version: version, approval: { ...done.approval!, proposal_id: id, approved_at: at } });
    const older = earlier("prop-20261022-1", "2026-10-23T00:55:00Z", "2");
    const newer = earlier("prop-20261023-3", "2026-10-23T22:10:00Z", "3");
    const dropped: ProposalOut = { ...cur, proposal_id: "prop-20261023-2", status: "superseded", superseded_reason: "a newer draft replaces it" };
    const api = installApi({
      "GET /api/proposals": { status: 200, body: { proposals: [cur, dropped, older, newer] } },
      [`GET /api/proposals/${newer.proposal_id}/reconstruct`]: { status: 200, body: { ...rec, proposal_id: newer.proposal_id } },
    });
    renderAt("/proposals");
    const list = await screen.findByTestId("earlier-changes");
    expect(list.closest("[data-extension]")).toHaveAttribute("data-region", "decision-record");
    const items = within(list).getAllByTestId("earlier-change");
    // The current draft and the superseded one are not listed; the newest approval comes first.
    expect(items.map((i) => i.dataset.proposal)).toEqual([newer.proposal_id, older.proposal_id]);
    // Beat 1 is unchanged: no dossier until someone opens one. The row's integrity cue reads the same route on load.
    await waitFor(() => expect(within(items[0]).getByTestId("earlier-change-integrity")).toHaveAttribute("data-integrity", "agree"));
    expect(screen.queryByTestId("dossier")).toBeNull();
    expect(screen.queryByTestId("earlier-dossier")).toBeNull();
    // One affordance per item.
    expect(within(items[0]).getAllByRole("button")).toHaveLength(1);

    const open = within(items[0]).getByTestId("earlier-change-open");
    await userEvent.click(open);
    expect(open).toHaveAttribute("aria-expanded", "true");
    const d = await within(items[0]).findByTestId("earlier-dossier");
    expect(await within(d).findByText(rec.approver_email, { exact: false })).toBeInTheDocument();
    expect(d).toHaveTextContent(newer.proposal_id);
    expect(new Set(api.calls.filter((c) => c.path.endsWith("/reconstruct")).map((c) => c.path)))
      .toEqual(new Set([`/api/proposals/${newer.proposal_id}/reconstruct`, `/api/proposals/${older.proposal_id}/reconstruct`]));
    await userEvent.click(open);
    expect(within(items[0]).queryByTestId("earlier-dossier")).toBeNull();
  });

  it("keeps the current approved proposal's dossier where it was and leaves it out of the earlier list", async () => {
    const done = (approved.body as ProposalsOut).proposals[0];
    const prior: ProposalOut = { ...done, proposal_id: "prop-20261022-1", approval: { ...done.approval!, approved_at: "2026-10-23T00:55:00Z" } };
    installApi({ "GET /api/proposals": { status: 200, body: { proposals: [done, prior] } } });
    renderAt("/proposals");
    expect(await screen.findAllByTestId("dossier")).toHaveLength(1);
    const items = within(await screen.findByTestId("earlier-changes")).getAllByTestId("earlier-change");
    expect(items.map((i) => i.dataset.proposal)).toEqual([prior.proposal_id]);
  });

  it("shows no earlier-changes list when nothing was approved before", async () => {
    installApi({ "GET /api/proposals": approved });
    renderAt("/proposals");
    await screen.findByTestId("dossier");
    expect(screen.queryByTestId("earlier-changes")).toBeNull();
  });

  it("tells a non-approver plainly that only approvers can reconstruct", async () => {
    installApi({
      "GET /api/proposals": approved,
      [`GET /api/proposals/${(approved.body as { proposals: { proposal_id: string }[] }).proposals[0].proposal_id}/reconstruct`]: {
        status: 403, body: { error: "approvers_only" },
      },
    });
    renderAt("/proposals");
    expect(await screen.findByTestId("dossier-error")).toHaveTextContent(APPROVERS_ONLY);
  });

  describe("earlier changes against the live routing and their integrity (GAPS 2026-10-24 P0-1)", () => {
    const cur = (SNAP["GET /api/proposals"].body as ProposalsOut).proposals[0];
    const done = (approved.body as ProposalsOut).proposals[0];
    const change = (id: string, at: string, version: string, segs = done.segment_codes): ProposalOut =>
      ({ ...done, proposal_id: id, segment_codes: segs, applied_routing_version: version, approval: { ...done.approval!, proposal_id: id, approved_at: at } });
    const row = (items: HTMLElement[], id: string) => within(items.find((i) => i.dataset.proposal === id)!);

    it("says whether each earlier change is still active: active now, replaced by a later change, or no longer active", async () => {
      // Live routing is version 1 on every segment. "active" was applied at 1; "replaced" was overtaken by a newer
      // approval on the same segments; "gone" was applied at 2 and nothing newer touches its segments.
      const active = change("prop-20261023-1", "2026-10-23T00:55:00Z", "1");
      const replaced = change("prop-20261023-2", "2026-10-23T10:00:00Z", "2");
      const gone = change("prop-20261023-3", "2026-10-23T22:10:00Z", "2");
      installApi({ "GET /api/proposals": { status: 200, body: { proposals: [cur, gone, replaced, active] } } });
      renderAt("/proposals");
      const items = within(await screen.findByTestId("earlier-changes")).getAllByTestId("earlier-change");
      await waitFor(() => expect(row(items, active.proposal_id).getByTestId("earlier-change-standing")).toHaveTextContent("active now."));
      expect(row(items, replaced.proposal_id).getByTestId("earlier-change-standing")).toHaveTextContent("replaced by a later change.");
      expect(row(items, gone.proposal_id).getByTestId("earlier-change-standing"))
        .toHaveTextContent("no longer active: routing for these segments is version 1 now.");
    });

    it("does not call an earlier change replaced by a newer approval that touches other segments only", async () => {
      const old = change("prop-20261023-2", "2026-10-23T10:00:00Z", "2");
      const elsewhere = change("prop-20261023-3", "2026-10-23T22:10:00Z", "2", ["T1PXTRV"]);
      installApi({ "GET /api/proposals": { status: 200, body: { proposals: [cur, elsewhere, old] } } });
      renderAt("/proposals");
      const items = within(await screen.findByTestId("earlier-changes")).getAllByTestId("earlier-change");
      await waitFor(() => expect(row(items, old.proposal_id).getByTestId("earlier-change-standing")).toBeInTheDocument());
      expect(row(items, old.proposal_id).getByTestId("earlier-change-standing"))
        .toHaveTextContent("no longer active: routing for these segments is version 1 now.");
    });

    it("shows the record's integrity on each row without opening it: agree, disagree, or nothing for a non-approver", async () => {
      const ok = change("prop-20261023-1", "2026-10-23T00:55:00Z", "1");
      const bad = change("prop-20261023-2", "2026-10-23T10:00:00Z", "2");
      const forbidden = change("prop-20261023-3", "2026-10-23T22:10:00Z", "2");
      const api = installApi({
        "GET /api/proposals": { status: 200, body: { proposals: [cur, forbidden, bad, ok] } },
        [`GET /api/proposals/${bad.proposal_id}/reconstruct`]: { status: 409, body: { error: "records_disagree", detail: "the audited rows are not exactly the proposed rows" } },
        [`GET /api/proposals/${forbidden.proposal_id}/reconstruct`]: { status: 403, body: { error: "approvers_only" } },
      });
      renderAt("/proposals");
      const items = within(await screen.findByTestId("earlier-changes")).getAllByTestId("earlier-change");
      await waitFor(() => expect(row(items, bad.proposal_id).getByTestId("earlier-change-integrity")).toHaveAttribute("data-integrity", "disagree"));
      expect(row(items, bad.proposal_id).getByTestId("earlier-change-integrity")).toHaveTextContent("records disagree.");
      await waitFor(() => expect(row(items, ok.proposal_id).getByTestId("earlier-change-integrity")).toHaveTextContent("records agree."));
      expect(row(items, forbidden.proposal_id).queryByTestId("earlier-change-integrity")).toBeNull();
      // The cue is read, not opened: no dossier, and one affordance per row.
      expect(screen.queryByTestId("earlier-dossier")).toBeNull();
      for (const i of items) expect(within(i).getAllByRole("button")).toHaveLength(1);
      expect(api.calls.some((c) => c.path === `/api/proposals/${bad.proposal_id}/reconstruct`)).toBe(true);
    });
  });
});
