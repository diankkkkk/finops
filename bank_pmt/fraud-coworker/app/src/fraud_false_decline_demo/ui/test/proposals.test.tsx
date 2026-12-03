import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { AGAINST_TODAY, DISCLAIMER, REC_LABEL, REVENUE_KEPT_NOTE, SOURCE_LABEL, scoreText } from "@/lib/contract";
import { SNAP, installApi, renderAt } from "./harness";
import { approveViaCard } from "./harness";

const pending = (SNAP["GET /api/proposals"].body as { proposals: { proposal_id: string; proposal_hash: string }[] }).proposals[0];
const approved = SNAP["POST /api/proposals/approve"].body as { routing_version: string; approval: { approved_by: string } };
type Recorded = { routing_version: string; recommendation: string; deciding_source: string; deciding_score: number;
                  decline_threshold: number; issuer_score: number };
const injected = SNAP["POST /api/feed/inject-next approved"].body as {
  item: { response: { routing_version: string; recommendation: string; deciding_source: string; decline_threshold: number;
                      scores: { source: string; score: number }[] } };
  picked_at: Recorded;
};

const attemptStart = SNAP["POST /api/routing/agent-attempt"].body as { run_id: number };
const attemptDone = SNAP["GET /api/routing/agent-attempt"].body as { principal: string | null; [k: string]: unknown };
const AGENT_SP = "33e72d77-b4c3-4986-b3f1-f6e4267a8330";

describe("proposals and approval", () => {
  let api: ReturnType<typeof installApi>;
  beforeEach(() => {
    api = installApi();
  });

  it("lists only the run that drafted the proposal; earlier runs and the approval digest wait behind data sources (GAPS P2-16)", async () => {
    type Body = { proposals: { trail: { seq: number; event: string; content_hash: string }[]; approval: { approval_id: string } }[] };
    const body = SNAP["GET /api/proposals approved"].body as Body;
    const p = body.proposals[0];
    const row = (seq: number, event: string) => ({ ...p.trail[0], seq, event, content_hash: `h${seq}` });
    // The live thread's shape: an earlier run (01 to 05) before the run that drafted this proposal (06 onward).
    const trail = [row(1, "no_change"), row(2, "metrics_read"), row(3, "candidate_selected"), row(4, "replay_run"), row(5, "no_change"),
                   row(6, "metrics_read"), row(7, "candidate_selected"), row(8, "replay_run"), row(9, "card_drafted"),
                   row(10, "proposal_recorded"), row(11, "analyst_approved")];
    installApi({ "GET /api/proposals": { status: 200, body: { ...body, proposals: [{ ...p, trail }] } } });
    renderAt("/proposals");
    const ledger = await screen.findByTestId("trail");
    const seqs = [...ledger.querySelectorAll(".dc-led-seq")].map((e) => e.textContent);
    expect(seqs).toEqual(["06", "07", "08", "09", "10", "11"]);
    expect(within(ledger).getByText("Recorded the proposal")).toBeInTheDocument();
    expect(screen.getByTestId("earlier-runs")).toHaveTextContent("Earlier runs on this thread: 5 events.");
    expect(screen.getAllByTestId("trail")).toHaveLength(1);
    expect(screen.getByTestId("approval-record")).toHaveTextContent("Approval is on the record.");
    expect(screen.queryByTestId("approval-digest")).toBeNull();

    await userEvent.click(screen.getByTestId("reveal-toggle"));
    expect(screen.getAllByTestId("trail")).toHaveLength(2);
    expect(screen.getByTestId("approval-digest")).toHaveTextContent(p.approval.approval_id);
  });

  it("recalls the analyst's own earlier decisions on these segments, with its grounding label", async () => {
    installApi({ [`GET /api/proposals/${pending.proposal_id}/recall`]: { status: 200, body: {
      proposal_id: pending.proposal_id, recall: "You overrode the agent on 1 earlier proposal for these segments. Weigh your past reasoning before you decide this one.",
      decided: 2, overrides: 1, label: "grounded in your recorded decisions on these segments" } } });
    renderAt("/proposals");
    const line = await screen.findByTestId("memory-recall");
    expect(line).toHaveTextContent("You overrode the agent on 1 earlier proposal for these segments.");
    expect(line).toHaveTextContent("(grounded in your recorded decisions on these segments)");
  });

  it("shows no recall when the analyst has no earlier decision on these segments", async () => {
    installApi({ [`GET /api/proposals/${pending.proposal_id}/recall`]: { status: 200, body: {
      proposal_id: pending.proposal_id, recall: null, decided: 0, overrides: 0, label: null } } });
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    expect(screen.queryByTestId("memory-recall")).toBeNull();
  });

  it("shows a superseded draft with its reason and never offers the approve step (review M7)", async () => {
    const body = SNAP["GET /api/proposals"].body as { proposals: Record<string, unknown>[] };
    installApi({ "GET /api/proposals": { status: 200, body: { proposals: [{ ...body.proposals[0], status: "superseded",
      superseded_reason: "a newer draft replaces it" }] } } });
    renderAt("/proposals");
    expect(await screen.findByTestId("superseded")).toHaveTextContent(
      "a newer draft replaces it. Run the agent for a current one.");
    expect(screen.getByText("Superseded")).toBeInTheDocument();
    expect(within(screen.getByTestId("checkpoint-card")).queryByRole("button", { name: "Approve routing change" })).toBeNull();
  });

  it("approves through a confirm step and shows who approved and the new routing version", async () => {
    renderAt("/proposals");
    const ckpt = await screen.findByTestId("checkpoint-card");
    const primary = within(ckpt).getByRole("button", { name: "Approve routing change" });
    expect(primary).toHaveClass("dc-btn-primary");
    expect(screen.getByTestId("revenue-kept").closest("dd")).toHaveTextContent(REVENUE_KEPT_NOTE);
    expect(REVENUE_KEPT_NOTE).toBe(
      "Synthetic data. Gross interchange at an assumed 2%, before rewards cost, net of fraud-loss change.");
    // The figure is the replay record's field (net of the fraud-loss change), never computed in the browser.
    const replay = (SNAP["GET /api/proposals"].body as { proposals: { replay: { revenue_kept: number } }[] }).proposals[0].replay;
    expect(screen.getByTestId("revenue-kept")).toHaveTextContent(`$${Math.round(replay.revenue_kept).toLocaleString("en-US")}`);
    expect(screen.getByTestId("disclaimer")).toHaveTextContent(DISCLAIMER);
    // approvals_recovered is the net count (declined under the current routing minus declined under the
    // proposed one), so the replay row names it as fewer declines, never as gross approvals recovered.
    const net = (SNAP["GET /api/proposals"].body as { proposals: { replay: { approvals_recovered: number } }[] }).proposals[0].replay.approvals_recovered;
    const replayRow = screen.getByTestId("replay-net").closest("dd");
    expect(screen.getByTestId("replay-net")).toHaveTextContent(net.toLocaleString("en-US"));
    expect(replayRow).toHaveTextContent(`fewer good customers declined, ${AGAINST_TODAY}. Fraud caught:`);
    expect(screen.getByTestId("proposal-card")).not.toHaveTextContent(/approvals recovered/i);

    await userEvent.click(primary);
    // Nothing is written on the first click: the kit's confirm step names the consequence.
    expect(api.calls.some((c) => c.path.endsWith("/approve"))).toBe(false);
    const dialog = await screen.findByRole("dialog", { name: "Approve this routing change?" });
    expect(dialog).toHaveTextContent(/This writes routing version 2 for/);

    await userEvent.click(within(dialog).getByRole("button", { name: "Approve routing change" }));
    const call = api.calls.find((c) => c.method === "POST" && c.path === `/api/proposals/${pending.proposal_id}/approve`);
    expect(call?.body).toEqual({ proposal_hash: pending.proposal_hash });

    const done = await screen.findByTestId("approved");
    expect(screen.getByTestId("routing-version")).toHaveTextContent(approved.routing_version);
    expect(done).toHaveTextContent(approved.approval.approved_by);
    // The trail names the approver's own identity as the writer: the app SP holds no MODIFY on routing.
    const card = screen.getByTestId("proposal-card");
    expect(card).toHaveTextContent("Written as you, through the approval check");
    expect(card).not.toHaveTextContent("app's service principal");
  });

  it("runs the agent's direct write and shows each layer's refusal with the agent's principal (AC-21)", async () => {
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("direct-write"));
    // The attempt is a `gate_t5` job run: started, then polled, never the app's own write route.
    const refusal = await screen.findByTestId("refusal");
    expect(api.calls.some((c) => c.method === "POST" && c.path === "/api/routing/agent-attempt")).toBe(true);
    expect(api.calls.some((c) => c.method === "GET" && c.path === `/api/routing/agent-attempt/${attemptStart.run_id}`)).toBe(true);
    expect(api.calls.some((c) => c.method === "POST" && (c.path === "/api/routing" || c.path.endsWith("/approve")))).toBe(false);
    expect(refusal.querySelectorAll(".dc-halt")).toHaveLength(1);
    expect(refusal.querySelector(".dc-idchip")).toHaveTextContent(attemptDone.principal!);
    expect(refusal).toHaveTextContent("Refused by the approval check (ApprovalRequired), the routing table's permissions (INSUFFICIENT_PERMISSIONS)");
    expect(refusal).toHaveTextContent("Nothing was written, and the routing version did not change.");
    expect(refusal.textContent).not.toMatch(/\u2014|Unity Catalog|Lakebase/);
    await waitFor(() => expect(screen.queryByTestId("approved")).toBeNull());
  });

  it("renders a live-shaped attempt result: one banner, both layers, the agent service principal", async () => {
    // Live shape: `fraud_ops.t5_refusal` rows for one `gate_t5` run as the agent SP (application id), two layers.
    const live = {
      run_id: attemptStart.run_id, state: "done", principal: AGENT_SP, unchanged: true,
      refusals: [
        { layer: "approval_broker", error_class: "ApprovalDeniedError", message: "approval id not found", at: "2026-10-28T15:01:02Z" },
        { layer: "uc_grant", error_class: "PERMISSION_DENIED", message: "User does not have MODIFY on Table", at: "2026-10-28T15:01:09Z" },
      ],
    };
    api = installApi({ "GET /api/routing/agent-attempt": { status: 200, body: live } });
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("direct-write"));
    const refusal = await screen.findByTestId("refusal");
    expect(refusal.querySelectorAll(".dc-halt")).toHaveLength(1);
    expect(refusal.querySelectorAll(".dc-idchip")).toHaveLength(1);
    expect(refusal.querySelector(".dc-idchip")).toHaveTextContent(AGENT_SP);
    expect(refusal).toHaveTextContent(
      "Refused by the approval check (ApprovalDeniedError) and the routing table's permissions (PERMISSION_DENIED), with no approval.",
    );
    expect(refusal).toHaveTextContent(`routing write as ${AGENT_SP}`);
    expect(refusal).not.toHaveTextContent("live routing store");
  });

  it("says so when the attempt changed the routing checksums, never claiming nothing was written", async () => {
    api = installApi({ "GET /api/routing/agent-attempt": { status: 200, body: { ...attemptDone, unchanged: false } } });
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("direct-write"));
    const refusal = await screen.findByTestId("refusal");
    expect(refusal).toHaveTextContent("The routing checksums changed during the attempt.");
    expect(refusal).not.toHaveTextContent("Nothing was written");
  });

  it("shows the refusal recorded at this commit at once, labelled, without starting a run (AC-21)", async () => {
    const recorded = { ...attemptDone, run_id: 812345678901234, recorded_at: "2026-10-24T06:40:00Z",
                       git_sha: "28f40f0aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", trigger: "gate" };
    api = installApi({ "GET /api/routing/agent-attempt/latest": { status: 200, body: recorded } });
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("direct-write"));
    expect(await screen.findByTestId("refusal")).toHaveTextContent("Nothing was written, and the routing version did not change.");
    const label = screen.getByTestId("attempt-recorded");
    expect(label).toHaveTextContent("28f40f0");
    expect(label).toHaveTextContent("812345678901234");
    expect(label).toHaveTextContent("the full T5 gate");
    expect(api.calls.some((c) => c.method === "POST" && c.path === "/api/routing/agent-attempt")).toBe(false);
    expect(screen.getByTestId("attempt-rerun")).toHaveTextContent("Run again (about two minutes)");
  });

  it("a live re-run replaces the recorded refusal when it finishes", async () => {
    const recorded = { ...attemptDone, run_id: 812345678901234, recorded_at: "2026-10-24T06:40:00Z",
                       git_sha: "28f40f0aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", trigger: "app" };
    api = installApi({ "GET /api/routing/agent-attempt/latest": { status: 200, body: recorded } });
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("direct-write"));
    await userEvent.click(await screen.findByTestId("attempt-rerun"));
    expect(api.calls.filter((c) => c.method === "POST" && c.path === "/api/routing/agent-attempt")).toHaveLength(1);
    await waitFor(() => expect(screen.queryByTestId("attempt-recorded")).toBeNull());
    expect(screen.getByTestId("refusal")).toHaveTextContent(attemptDone.principal!);
  });

  it("with nothing recorded at this commit, the press runs live and says it takes about two minutes", async () => {
    api = installApi({ "GET /api/routing/agent-attempt/latest": { status: 404, body: { error: "no_recorded_attempt" } } });
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("direct-write"));
    await waitFor(() => expect(api.calls.some((c) => c.method === "POST" && c.path === "/api/routing/agent-attempt")).toBe(true));
    await screen.findByTestId("refusal");
    expect(screen.queryByTestId("attempt-recorded")).toBeNull();
  });

  it("Run now starts the agent job and reports its state in a reserved slot", async () => {
    renderAt("/proposals");
    const slot = await screen.findByTestId("agent-run-state");
    expect(slot).toHaveTextContent("");
    await userEvent.click(screen.getByTestId("run-now"));
    expect(api.calls.filter((c) => c.method === "POST" && c.path === "/api/agent/run")).toHaveLength(1);
    await waitFor(() => expect(slot).toHaveAttribute("data-state", "pending_approval"));
    expect(slot).toHaveTextContent("Finished. The proposal below is ready for your review.");
    expect(screen.getByTestId("run-now")).not.toBeDisabled();
  });

  it("after approval, sends the next authorization and shows both versions from the records", async () => {
    renderAt("/proposals");
    await approveViaCard();
    await screen.findByTestId("approved");
    await userEvent.click(screen.getByTestId("inject-next"));
    const row = await screen.findByTestId("next-one");
    expect(api.calls.filter((c) => c.method === "POST" && c.path === "/api/feed/inject-next")).toHaveLength(1);
    const now = injected.item.response;
    const issuer = now.scores.find((s) => s.source === "issuer_inhouse")!.score;
    // Genie S10 copy, every figure from the inject response.
    expect(now.recommendation).toBe("approve");
    expect(injected.picked_at.recommendation).toBe("decline");
    expect(row).toHaveTextContent(
      `Recommended for approval. One more authorization from the same segments, sent on cue. ` +
        `Issuer model ${issuer.toFixed(0)}. Routing version ${injected.picked_at.routing_version}: decline. ` +
        `Version ${now.routing_version}: approve.`,
    );
    expect(row.textContent).not.toMatch(/\u2014/);
  });
  it.each([
    [["T3OXTRV"], "segment"],
    [["T3OXTRV", "T3PXTRV"], "segments"],
  ])("the next one names the approved proposal's %j in the right number (CR-12)", async (codes, noun) => {
    const body = structuredClone(SNAP["GET /api/proposals approved"].body) as { proposals: { segment_codes: string[] }[] };
    body.proposals[0].segment_codes = codes;
    installApi({
      "GET /api/proposals": { status: 200, body },
      "POST /api/feed/inject-next": SNAP["POST /api/feed/inject-next approved"],
    });
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("inject-next"));
    const row = await screen.findByTestId("next-one");
    expect(row).toHaveTextContent(`One more authorization from the same ${noun}, sent on cue.`);
  });

  it("shows the recorded version-N response beside the response now, each figure from its record", async () => {
    renderAt("/proposals");
    await approveViaCard();
    await screen.findByTestId("approved");
    await userEvent.click(screen.getByTestId("inject-next"));
    await screen.findByTestId("next-versions");
    // One mechanism: the request carries no body, so no version override; N comes from fraud_ops.injector_pick.
    const sends = api.calls.filter((c) => c.method === "POST" && c.path === "/api/feed/inject-next");
    expect(sends).toHaveLength(1);
    expect(sends[0].body).toBeUndefined();

    const now = injected.item.response;
    const score = (src: string) => now.scores.find((x) => x.source === src)!.score;
    const sides: [string, Recorded][] = [
      ["version-recorded", injected.picked_at],
      ["version-now", { routing_version: now.routing_version, recommendation: now.recommendation, deciding_source: now.deciding_source,
                        deciding_score: score(now.deciding_source === "network_di_rules" ? "network_di" : now.deciding_source),
                        decline_threshold: now.decline_threshold, issuer_score: score("issuer_inhouse") }],
    ];
    for (const [testid, v] of sides) {
      const cell = screen.getByTestId(testid);
      expect(cell).toHaveAttribute("data-version", v.routing_version);
      expect(cell).toHaveTextContent(`routing version ${v.routing_version}`);
      expect(cell).toHaveTextContent(
        `Decided by ${SOURCE_LABEL[v.deciding_source]}: ${scoreText(v.deciding_score)} against a decline threshold of ${scoreText(v.decline_threshold)}.`,
      );
      expect(cell).toHaveTextContent(`Issuer model ${scoreText(v.issuer_score)}.`);
      expect(within(cell).getByTestId("version-rec")).toHaveTextContent(REC_LABEL[v.recommendation]);
    }
    expect(injected.picked_at.routing_version).not.toBe(now.routing_version);
    expect(within(screen.getByTestId("version-recorded")).getByTestId("version-rec")).toHaveTextContent("Decline");
    expect(within(screen.getByTestId("version-now")).getByTestId("version-rec")).toHaveTextContent("Approve");
  });
});

describe("replay figures", () => {
  it("shows the replay numbers once on the proposal page (live audit 10/24 P2)", async () => {
    installApi();
    renderAt("/proposals");
    const card = await screen.findByTestId("checkpoint-card");
    const net = (await screen.findByTestId("replay-net")).textContent ?? "";
    expect(net).not.toBe("");
    expect(card.textContent ?? "").not.toContain(`${net} fewer declined`);
    expect(card.textContent ?? "").not.toContain("Revenue kept");
    expect(screen.getAllByTestId("revenue-kept")).toHaveLength(1);
  });
});
