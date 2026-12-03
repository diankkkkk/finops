// The approve card's refusal, auditor hint and live-record steer (docs/runs-live-check.md). Every refusal reads in plain
// words under the Approve buttons; no rendered alert ends in a bare HTTP status.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { JOIN_LABEL, START_LABEL } from "@/components/fraud/runs";
import { APPROVAL_REASON_WORDS } from "@/lib/errors";
import { RUNS_ON, SNAP, approveViaCard, installApi, renderAt } from "./harness";

const pending = (SNAP["GET /api/proposals"].body as { proposals: { proposal_id: string }[] }).proposals[0];
const APPROVE_PATH = `POST /api/proposals/${pending.proposal_id}/approve`;
const BARE_STATUS = /HTTP \d{3}:\s*$/;
const none = { status: 200, body: { state: "none" } };
const started = { status: 200, body: { state: "started", run_id: "r1", run_name: "run-1711f4ac", presenter: "spencer.cook@databricks.com",
  lakebase_branch: "projects/p/branches/run-1711f4ac", started_at: "2026-11-06T18:00:00Z", expires_at: "2026-11-06T20:00:00Z", message: null } };
const joined = (hat: string) => ({ status: 200, body: { state: "joined", run_id: "r1", run_name: "run-1711f4ac", hat, expires_at: "2026-11-06T20:00:00Z" } });
const refusedWith = (body: unknown, status = 403) => ({ [APPROVE_PATH]: { status, body } });
const STEER = "This is the bank's live record. Start your run or join one to approve.";

/** Every alert the page shows: none may end in a bare status. */
function alertsOnPage() {
  return screen.queryAllByRole("alert").map((a) => a.textContent ?? "");
}

describe("the approve refusal, under the Approve buttons", () => {
  it.each(Object.keys(APPROVAL_REASON_WORDS))("%s renders its headline and one technical line", async (reason) => {
    installApi(refusedWith({ error: "approval_denied", reason }));
    renderAt("/proposals");
    await approveViaCard();
    const refusal = await screen.findByTestId("approve-refusal");
    expect(refusal).toHaveTextContent(APPROVAL_REASON_WORDS[reason]);
    expect(refusal).toHaveTextContent(`The approval check refused it (approval_denied: ${reason}).`);
    for (const text of alertsOnPage()) expect(text).not.toMatch(BARE_STATUS);
  });

  it("uses the two copies the live check expects, word for word", async () => {
    expect(APPROVAL_REASON_WORDS.not_an_approver).toBe("You are not an approver on the live record. Routing is unchanged.");
    expect(APPROVAL_REASON_WORDS.auditor_hat).toBe("Your auditor hat reads this run but cannot change it. Routing is unchanged.");
  });

  it("sits directly under the Approve button, before the write-test section", async () => {
    installApi(refusedWith({ error: "approval_denied", reason: "not_an_approver" }));
    renderAt("/proposals");
    await approveViaCard();
    const refusal = await screen.findByTestId("approve-refusal");
    const card = screen.getByTestId("checkpoint-card");
    const approve = within(card).getByRole("button", { name: "Approve routing change" });
    const writeTest = screen.getByTestId("direct-write");
    expect(approve.compareDocumentPosition(refusal) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(refusal.compareDocumentPosition(writeTest) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByTestId("attempt-slot").contains(refusal)).toBe(false);
  });

  it("a refusal with no code gets the generic line and the status, never a bare HTTP status", async () => {
    installApi({ [APPROVE_PATH]: { status: 500, body: "boom" } });
    renderAt("/proposals");
    await approveViaCard();
    const refusal = await screen.findByTestId("approve-refusal");
    expect(refusal).toHaveTextContent("The approval did not go through.");
    expect(refusal).toHaveTextContent("The server answered 500.");
    for (const text of alertsOnPage()) expect(text).not.toMatch(BARE_STATUS);
  });

  it("the pre-fix shape (a 403 with no reason) still reads as a sentence, never a bare status", async () => {
    installApi(refusedWith({ error: "approval_denied" }));
    renderAt("/proposals");
    await approveViaCard();
    const refusal = await screen.findByTestId("approve-refusal");
    expect(refusal).toHaveTextContent("The approval check refused it. Routing is unchanged.");
    expect(refusal).toHaveTextContent("The server answered 403 (approval_denied).");
    for (const text of alertsOnPage()) expect(text).not.toMatch(BARE_STATUS);
  });
});

describe("the guard against a bare status", () => {
  it("no rendered alert ends in a bare HTTP status, on a refused approval with no reason", async () => {
    installApi(refusedWith({ error: "approval_denied" }));
    renderAt("/proposals");
    await approveViaCard();
    await screen.findAllByRole("alert");
    for (const text of alertsOnPage()) expect(text).not.toMatch(BARE_STATUS);
  });
});

describe("the auditor hint", () => {
  it("shows only for a viewer who joined as auditor", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": joined("auditor") });
    renderAt("/proposals");
    expect(await screen.findByTestId("auditor-hint")).toHaveTextContent("You joined as auditor, so your approval will be refused.");
    expect(within(screen.getByTestId("checkpoint-card")).getByRole("button", { name: "Approve routing change" })).not.toBeDisabled();
  });

  it.each([["viewer"], ["co_approver"]])("not for the %s hat", async (hat) => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": joined(hat) });
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    expect(screen.queryByTestId("auditor-hint")).toBeNull();
  });

  it("not with runs off", async () => {
    installApi();
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    expect(screen.queryByTestId("auditor-hint")).toBeNull();
  });
});

describe("the live-record steer", () => {
  it("shows on the live record to a viewer with no run, with Start my run and Join a run, and Approve stays clickable", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": { status: 200, body: { state: "none" } } });
    renderAt("/proposals");
    const steer = await screen.findByTestId("live-record-steer");
    expect(steer).toHaveTextContent(STEER);
    expect(within(steer).getByRole("button", { name: START_LABEL })).toBeInTheDocument();
    expect(within(steer).getByRole("button", { name: JOIN_LABEL })).toBeInTheDocument();
    expect(within(screen.getByTestId("checkpoint-card")).getByRole("button", { name: "Approve routing change" })).not.toBeDisabled();
  });

  it("is not shown once the viewer has a run of their own", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": started, "GET /api/runs/join": { status: 200, body: { state: "none" } } });
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    expect(screen.queryByTestId("live-record-steer")).toBeNull();
  });

  it("is not shown with runs off, or to a viewer who joined a run", async () => {
    installApi();
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    expect(screen.queryByTestId("live-record-steer")).toBeNull();
    expect(screen.queryByText(STEER)).toBeNull();
  });

  it("is not shown to a viewer who joined a run (the server serves that run's proposals to them)", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": joined("viewer") });
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    expect(screen.queryByTestId("live-record-steer")).toBeNull();
  });

  it("is not shown once the proposal is approved", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": { status: 200, body: { state: "none" } } });
    renderAt("/proposals");
    await approveViaCard();
    await screen.findByTestId("approved");
    expect(screen.queryByTestId("live-record-steer")).toBeNull();
  });

  it("Join a run opens the account menu's join dialog", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": { status: 200, body: { state: "none" } } });
    renderAt("/proposals");
    await userEvent.click(within(await screen.findByTestId("live-record-steer")).getByRole("button", { name: JOIN_LABEL }));
    expect(await screen.findByRole("dialog", { name: JOIN_LABEL })).toBeInTheDocument();
  });

  it("Start my run says why when it is refused, in plain words", async () => {
    const { calls } = installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": { status: 200, body: { state: "none" } },
      "POST /api/runs/start": { status: 403, body: { error: "approvers_only" } } });
    renderAt("/proposals");
    await userEvent.click(within(await screen.findByTestId("live-record-steer")).getByRole("button", { name: START_LABEL }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/api/runs/start")).toBe(true));
    expect(await within(screen.getByTestId("live-record-steer")).findByRole("alert")).toHaveTextContent("Only the approvers group can start a run.");
    for (const text of alertsOnPage()) expect(text).not.toMatch(BARE_STATUS);
  });
});

describe("the live-record steer for a person who is not an approver (review finding 7)", () => {
  const nonApprover = { status: 200, body: { ...(SNAP["GET /api/me"].body as object), routing_role: null, roles: [], groups: [] } };
  const NON_APPROVER_STEER = "This is the bank's live record. Join a run to follow a change.";

  it("gets Join a run only, with copy that does not offer to start a run", async () => {
    installApi({ ...RUNS_ON, "GET /api/me": nonApprover, "GET /api/runs/mine": none, "GET /api/runs/join": { status: 200, body: { state: "none" } } });
    renderAt("/proposals");
    const steer = await screen.findByTestId("live-record-steer");
    expect(steer).toHaveTextContent(NON_APPROVER_STEER);
    expect(within(steer).queryByRole("button", { name: START_LABEL })).toBeNull();
    expect(within(steer).getByRole("button", { name: JOIN_LABEL })).toBeInTheDocument();
  });

  it("an approver still gets Start my run and Join a run", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": { status: 200, body: { state: "none" } } });
    renderAt("/proposals");
    const steer = await screen.findByTestId("live-record-steer");
    expect(steer).toHaveTextContent(STEER);
    expect(within(steer).getByRole("button", { name: START_LABEL })).toBeInTheDocument();
    expect(within(steer).getByRole("button", { name: JOIN_LABEL })).toBeInTheDocument();
  });
});
