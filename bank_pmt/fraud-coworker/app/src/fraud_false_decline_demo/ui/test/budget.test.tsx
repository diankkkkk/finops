import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { APPROVAL_REASON_MIN, SECOND_APPROVER_NOTE } from "@/components/fraud/budget-admin";
import { REQUEST_WAITING } from "@/components/fraud/spend";
import { REFRESH_LABEL } from "@/components/shell";
import { SNAP, installApi, renderAt } from "./harness";

// Issue #82 adoption: a person at the limit asks for more; an approver approves from the identity menu's panel.
const HALTED_SPEND = {
  status: 200,
  body: {
    ...(SNAP["GET /api/spend"].body as object),
    you: { operator: "fraud.analyst@demo-issuer.example", tokens: 200000, ceiling: 200000, usd: null },
  },
};

const REQUEST = {
  request_id: "r1", principal: "fraud.analyst@demo-issuer.example", budget_window: "2026-10-24", tokens: 250000,
  reason: "Disputes review for the call", requested_by: "fraud.analyst@demo-issuer.example",
  requested_at: "2026-10-24T15:00:00Z", expires_at: "2026-10-24T15:15:00Z", status: "pending", decided_by: "",
  decided_at: null, decision_reason: "", self_approved: false,
};

const budget = (patch: Record<string, unknown> = {}) => ({
  status: 200,
  body: {
    person: "fraud.analyst@demo-issuer.example", budget_window: "2026-10-24", base_ceiling: 200000, ceiling: 200000,
    granted_today: 0, used: 0, halted: false, usd: 0, ceiling_usd: 0, price_label: "illustrative, not a quote",
    pending: null, latest: null, is_approver: false, persistence: "in process only", record_attached: false, ...patch,
  },
});

describe("ask for more tokens (issue #82)", () => {
  it("a halted person can send a request with a reason, and the request goes to the budget route", async () => {
    const api = installApi({ "GET /api/spend": HALTED_SPEND, "GET /api/budget": budget({ halted: true, used: 200000 }),
      "POST /api/budget/requests": { status: 200, body: REQUEST } });
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    await userEvent.click(await within(dock).findByRole("button", { name: "Request more tokens" }));
    const form = await screen.findByTestId("spend-request");
    await userEvent.type(within(form).getByLabelText("Reason for the request"), "Disputes review for the call");
    await userEvent.click(within(form).getByRole("button", { name: "Send request" }));
    await waitFor(() => expect(api.calls.filter((c) => c.path === "/api/budget/requests")).toHaveLength(1));
    expect(api.calls.find((c) => c.path === "/api/budget/requests")?.body).toEqual({
      tokens: 100000, reason: "Disputes review for the call",
    });
  });

  it("a request already waiting is shown, and the person is not offered another", async () => {
    installApi({ "GET /api/spend": HALTED_SPEND, "GET /api/budget": budget({ halted: true, used: 200000, pending: REQUEST }) });
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    expect(await within(dock).findByText(REQUEST_WAITING)).toBeInTheDocument();
    expect(within(dock).queryByRole("button", { name: "Request more tokens" })).toBeNull();
  });
});

describe("the budgets panel for approvers (issue #83)", () => {
  const ADMIN = {
    status: 200,
    body: {
      budget_window: "2026-10-24", price_label: "illustrative, not a quote",
      rows: [{ principal: "fraud.analyst@demo-issuer.example", spent_tokens: 200000, ceiling_tokens: 200000,
               spent_usd: 2.4, ceiling_usd: 2.4, halted: true, is_fleet: false }],
      requests: [REQUEST],
    },
  };

  it("an approver opens the panel from the identity menu and approves with a reason", async () => {
    const api = installApi({ "GET /api/budget": budget({ is_approver: true }), "GET /api/budget/admin": ADMIN,
      "POST /api/budget/requests/r1/approve": { status: 200, body: { ...REQUEST, status: "approved", decided_by: "fraud.coapprover@demo-issuer.example", self_approved: false } } });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Budgets (admin)" }));
    const panel = await screen.findByTestId("budget-admin");
    expect(await within(panel).findByText("Pending token requests")).toBeInTheDocument();
    await userEvent.type(within(panel).getByLabelText("Reason for the approval"), "Approved for the 10/30 call");
    await userEvent.click(within(panel).getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(api.calls.find((c) => c.path === "/api/budget/requests/r1/approve")?.body)
      .toEqual({ reason: "Approved for the 10/30 call" }));
  });

  it("an approver's own raise is refused and the panel says a second approver approves it", async () => {
    installApi({ "GET /api/budget": budget({ is_approver: true }), "GET /api/budget/admin": ADMIN,
      "POST /api/budget/requests/r1/approve": { status: 403,
        body: { error: "self-approval-disallowed", detail: "an approver cannot approve their own request here" } } });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Budgets (admin)" }));
    const panel = await screen.findByTestId("budget-admin");
    await userEvent.type(await within(panel).findByLabelText("Reason for the approval"), "my own raise");
    await userEvent.click(within(panel).getByRole("button", { name: "Approve" }));
    expect(await within(panel).findByText(SECOND_APPROVER_NOTE)).toBeInTheDocument();
  });

  it("an approval with no reason is not sent", async () => {
    const api = installApi({ "GET /api/budget": budget({ is_approver: true }), "GET /api/budget/admin": ADMIN });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Budgets (admin)" }));
    const panel = await screen.findByTestId("budget-admin");
    await userEvent.click(await within(panel).findByRole("button", { name: "Approve" }));
    expect(await within(panel).findByText(`Add a reason first, at least ${APPROVAL_REASON_MIN} characters.`))
      .toBeInTheDocument();
    expect(api.calls.filter((c) => c.path.endsWith("/approve"))).toHaveLength(0);
  });

  it("is a centred panel over the page, and asks for a reason only when a request is pending", async () => {
    installApi({ "GET /api/budget": budget({ is_approver: true }), "GET /api/budget/admin": ADMIN });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Budgets (admin)" }));
    const panel = await screen.findByTestId("budget-admin");
    expect(panel.className).toContain("dc-dialog");
    expect(panel.parentElement?.className).toContain("dc-overlay");
    expect(await within(panel).findByText("Pending token requests")).toBeInTheDocument();
    expect(within(panel).getByLabelText("Reason for the approval")).toBeInTheDocument();
  });

  it("shows no reason field when nothing is pending", async () => {
    installApi({ "GET /api/budget": budget({ is_approver: true }), "GET /api/budget/admin": { status: 200, body: { ...ADMIN.body, requests: [] } } });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Budgets (admin)" }));
    const panel = await screen.findByTestId("budget-admin");
    expect(await within(panel).findByText("fraud.analyst@demo-issuer.example")).toBeInTheDocument();
    expect(within(panel).queryByLabelText("Reason for the approval")).toBeNull();
  });

  it("a person who is not an approver is not offered the panel", async () => {
    installApi({ "GET /api/budget": budget({ is_approver: false }) });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    await screen.findByRole("menuitem", { name: REFRESH_LABEL });  // the menu is open
    await waitFor(() => expect(screen.queryByRole("menuitem", { name: "Budgets (admin)" })).toBeNull());
  });
});
