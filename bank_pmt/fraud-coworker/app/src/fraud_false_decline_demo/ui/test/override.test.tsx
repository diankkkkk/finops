// The override with a reason (issue #89). It records beside the approval; it never writes routing and never approves.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { installApi, renderAt, SNAP } from "./harness";

const pending = (SNAP["GET /api/proposals"].body as { proposals: { proposal_id: string; proposal_hash: string; title: string }[] })
  .proposals[0];
const PID = pending.proposal_id;
const HASH = pending.proposal_hash;
const REASON = "Chargeback spike on segment B this week";
const RECORD = {
  override_id: "ov-1",
  proposal_id: PID,
  proposal_hash: HASH,
  recommendation: pending.title,
  decision: "override",
  recorded_by: "spencer.cook@databricks.com",
  reason: REASON,
  recorded_at: "2026-10-25T15:00:00Z",
};
const OVERRIDE_PATH = `/api/proposals/${PID}/override`;

async function overrideFromCard(reason: string) {
  const card = await screen.findByTestId("checkpoint-card");
  await userEvent.click(within(card).getByRole("button", { name: "Override with reason" }));
  const dialog = await screen.findByRole("dialog", { name: "Override the agent's recommendation" });
  await userEvent.type(within(dialog).getByPlaceholderText("Add a note for the record"), reason);
  await userEvent.click(within(dialog).getByRole("button", { name: "Override with reason" }));
}

describe("override with a reason (issue #89)", () => {
  it("sends the exact proposal hash and the reason, and never writes routing or approves", async () => {
    const { calls } = installApi({
      [`POST ${OVERRIDE_PATH}`]: { status: 200, body: { override_id: "ov-1", recorded_at: RECORD.recorded_at, recorded_by: RECORD.recorded_by, already_recorded: false } },
    });
    renderAt("/proposals");
    await overrideFromCard(REASON);
    await waitFor(() => expect(screen.getByTestId("override-recorded")).toBeInTheDocument());
    const posted = calls.filter((c) => c.method === "POST" && c.path === OVERRIDE_PATH);
    expect(posted).toHaveLength(1);
    expect(posted[0].body).toEqual({ proposal_hash: HASH, reason: REASON });
    expect(calls.some((c) => c.method === "POST" && (c.path === "/api/routing" || c.path.endsWith("/approve")))).toBe(false);
  });

  it("shows the record beside the approval: who, what the agent recommended, the decision and the reason", async () => {
    installApi({ "GET /api/overrides": { status: 200, body: { overrides: [RECORD] } } });
    renderAt("/proposals");
    const table = await screen.findByTestId("override-record");
    const row = within(table).getByTestId("override-row");
    expect(row).toHaveTextContent("spencer.cook@databricks.com");
    expect(row).toHaveTextContent(pending.title);
    expect(row).toHaveTextContent("Overridden");
    expect(row).toHaveTextContent(REASON);
    expect(table).toHaveTextContent("Routing is unchanged by any of them.");
  });

  it("shows no record table when none is recorded", async () => {
    installApi({ "GET /api/overrides": { status: 200, body: { overrides: [] } } });
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    expect(screen.queryByTestId("override-record")).toBeNull();
  });

  it("a refusal is said plainly and nothing is recorded", async () => {
    installApi({ [`POST ${OVERRIDE_PATH}`]: { status: 403, body: { error: "approvers_only" } } });
    renderAt("/proposals");
    await overrideFromCard(REASON);
    expect(await screen.findByTestId("override-error")).toHaveTextContent("Only the approvers group can override a proposal.");
    expect(screen.getByTestId("override-error")).toHaveTextContent("The server answered 403 (approvers_only).");
    expect(screen.queryByTestId("override-recorded")).toBeNull();
  });
});
