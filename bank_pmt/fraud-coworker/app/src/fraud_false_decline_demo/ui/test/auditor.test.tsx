import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { AUDITOR_STATE_WORDS } from "@/components/fraud/auditor";
import { SNAP, installApi, renderAt } from "./harness";

const me = SNAP["GET /api/me"].body as Record<string, unknown>;
const asAuditor = { status: 200, body: { ...me, roles: ["auditor"], groups: ["fraud-demo-auditors"] } };
const verified = {
  status: 200,
  body: {
    auditors_group: "fraud-demo-auditors",
    data_mode: "mock",
    principal: "connor.auditor@demo-issuer.example",
    record: [{ approver_email: "spencer.cook@databricks.com", executed_at: "2026-10-23T00:55:15Z", proposal_id: "prop-20261022-1",
               segment_code: "T3OXTRV", version_number: "2" }],
    write_attempt: { attempt: "an INSERT", target: "fraud.rule_version", refused: true, error_class: "PERMISSION_DENIED",
                     message: "User does not have MODIFY on Table fraud.rule_version" },
  },
};

describe("verify as auditor", () => {
  it("is not offered to someone outside the auditors group", async () => {
    installApi();
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    expect(screen.queryByTestId("auditor-panel")).toBeNull();
    expect(document.querySelector('.dc-idchip-pip[data-tier="auditor"][data-present="true"]')).toBeNull();
  });

  it("shows the auditor pip, the rows read and the refused write", async () => {
    const api = installApi({ "GET /api/me": asAuditor, "POST /api/auditor/verify": verified });
    renderAt("/proposals");
    const panel = await screen.findByTestId("auditor-panel");
    expect(panel.closest("[data-region]")).toHaveAttribute("data-region", "decision-record");
    await userEvent.click(within(panel).getByTestId("auditor-run"));
    const result = await within(panel).findByTestId("auditor-result");
    expect(within(result).getByTestId("auditor-rows")).toHaveTextContent("prop-20261022-1");
    expect(within(result).getByTestId("auditor-write")).toHaveAttribute("data-refused", "true");
    expect(within(result).getByTestId("auditor-error-class")).toHaveTextContent("PERMISSION_DENIED");
    expect(result).toHaveTextContent("User does not have MODIFY on Table fraud.rule_version");
    expect(api.calls.filter((c) => c.method === "POST").map((c) => c.path)).toEqual(["/api/auditor/verify"]);
  });

  it.each([
    ["inconclusive", "proves nothing"],
    ["mock", "no workspace call"],
    ["accepted", "passed the privilege check"],
  ])("never shows a %s probe as refused", async (outcome, words) => {
    // Gate-3 review L6 + M2: a timeout or a mock answer is not a refusal; an accepted probe is a grant defect.
    const body = { ...verified.body, write_attempt: { ...verified.body.write_attempt, refused: false, outcome,
                                                      error_class: null, message: null } };
    installApi({ "GET /api/me": asAuditor, "POST /api/auditor/verify": { status: 200, body } });
    renderAt("/proposals");
    const panel = await screen.findByTestId("auditor-panel");
    await userEvent.click(within(panel).getByTestId("auditor-run"));
    const write = await within(panel).findByTestId("auditor-write");
    expect(write).toHaveAttribute("data-outcome", outcome);
    expect(write).toHaveTextContent(words);
    expect(write.textContent).not.toMatch(/Refused:/);
  });

  it.each([403, 409, 503])("says what a %i means in plain words", async (status) => {
    installApi({ "GET /api/me": asAuditor, "POST /api/auditor/verify": { status, body: { error: "x" } } });
    renderAt("/proposals");
    const panel = await screen.findByTestId("auditor-panel");
    await userEvent.click(within(panel).getByTestId("auditor-run"));
    expect(await within(panel).findByTestId("auditor-error")).toHaveTextContent(AUDITOR_STATE_WORDS[status]);
  });
});
