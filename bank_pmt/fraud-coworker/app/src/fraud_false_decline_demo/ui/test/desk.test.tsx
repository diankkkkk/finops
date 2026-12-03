import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { deskOf } from "@/components/fraud/auditor";
import type { MeOut } from "@/lib/api";
import { SNAP, installApi, renderAt } from "./harness";

const me = SNAP["GET /api/me"].body as MeOut;

describe("the roster desk on the identity chip", () => {
  it("names the desk the roster resolved, never a hard-coded one", () => {
    expect(deskOf({ ...me, routing_role: "approver", roles: ["approver"] })).toBe("approver, routing changes");
    expect(deskOf({ ...me, routing_role: null, roles: ["auditor"], groups: ["fraud-demo-auditors"] })).toBe("auditor, read-only");
    expect(deskOf({ ...me, routing_role: null, roles: [], groups: ["fraud-demo-readers"] })).toBe("reader");
    expect(deskOf({ ...me, routing_role: null, roles: [], groups: [] })).toBe("no desk resolved");
  });

  it("shows it on the chip from /api/me", async () => {
    installApi({ "GET /api/me": { status: 200, body: { ...me, routing_role: "approver", roles: ["approver"], groups: ["fraud-demo-approvers"] } } });
    renderAt("/");
    const chip = await screen.findByText("approver, routing changes");
    expect(chip.closest(".dc-idchip")).not.toBeNull();
    expect(document.body.textContent).not.toMatch(/issuer fraud desk/);
  });
});
