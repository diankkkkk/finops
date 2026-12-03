import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  isApprover, RESET_BODY, RESET_LABEL, RESET_TITLE, RESET_WORDS, resetFailure, resetProgress, resetRefreshDue,
} from "@/components/fraud/reset";
import type { DemoResetStatusOut } from "@/lib/shell-api";
import { DemoResetError, isResetActive } from "@/lib/shell-api";
import { installApi, renderAt, SNAP } from "./harness";

const started = { run_id: null, state: "queued", started_at: "2026-10-24T15:00:00Z" };
const queuedWords = "Reset requested. It starts within a minute.";
const running = "Resetting the demo. The new run starts first, then the agent drafts.";
const readerMe = { status: 200, body: { ...(SNAP["GET /api/me"].body as object), routing_role: null, roles: [] } };

async function openResetDialog() {
  fireEvent.click(await screen.findByRole("button", { name: "Account" }));
  fireEvent.click(screen.getByRole("menuitem", { name: RESET_LABEL }));
  return screen.findByRole("dialog", { name: RESET_TITLE });
}

describe("Reset the demo (account menu, approvers only)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("is offered to an approver", async () => {
    installApi();
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    expect(screen.getByRole("menuitem", { name: RESET_LABEL })).toBeInTheDocument();
  });

  it("is not offered to a reader", async () => {
    installApi({ "GET /api/me": readerMe });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    expect(screen.queryByRole("menuitem", { name: RESET_LABEL })).toBeNull();
    expect(screen.getByRole("menuitem", { name: "Refresh my sign-in" })).toBeInTheDocument();
  });

  it("asks before it starts anything, then queues one request and says so, then says it is running", async () => {
    const { calls } = installApi({
      "POST /api/demo/reset": { status: 200, body: started },
      "GET /api/demo/reset/status": { status: 200, body: { run_id: 9, state: "running", started_at: started.started_at } },
    });
    renderAt("/");
    const dialog = await openResetDialog();
    expect(within(dialog).getByText(RESET_BODY)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    await userEvent.click(within(dialog).getByRole("button", { name: RESET_LABEL }));
    await waitFor(() => expect(calls.filter((c) => c.method === "POST" && c.path === "/api/demo/reset")).toHaveLength(1));
    expect(await screen.findByText(running)).toBeInTheDocument();
  });

  it("says nothing about an old reset in the account menu, and the success line for one that just ran", async () => {
    const { calls } = installApi({
      "GET /api/demo/reset/status": { status: 200, body: { run_id: 9, state: "succeeded", started_at: "2026-10-24T15:00:00Z" } },
    });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    await screen.findByRole("menuitem", { name: RESET_LABEL });
    await waitFor(() => expect(calls.some((c) => c.path === "/api/demo/reset/status")).toBe(true));
    await new Promise((r) => setTimeout(r, 50));  // the status answer has rendered by now
    expect(screen.queryByText("The demo is reset. A new run is in place.")).toBeNull();
  });

  it("shows the success line in the menu for a run that began within minutes", async () => {
    const recent = new Date(Date.now() - 60_000).toISOString();
    installApi({ "GET /api/demo/reset/status": { status: 200, body: { run_id: 9, state: "succeeded", started_at: recent } } });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    expect(await screen.findByText("The demo is reset. A new run is in place.")).toBeInTheDocument();
  });

  it("keeps the dialog open and says why when a reset is already running", async () => {
    installApi({ "POST /api/demo/reset": { status: 409, body: { error: "reset_running" } } });
    renderAt("/");
    const dialog = await openResetDialog();
    await userEvent.click(within(dialog).getByRole("button", { name: RESET_LABEL }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(RESET_WORDS[409]);
    expect(screen.getByRole("dialog", { name: RESET_TITLE })).toBeInTheDocument();
  });

  it("does not start a reset when the dialog is cancelled", async () => {
    const { calls } = installApi();
    renderAt("/");
    const dialog = await openResetDialog();
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });
});

describe("reset helpers", () => {
  it("names an approver from the roster role or the roles list, and nobody else", () => {
    expect(isApprover({ routing_role: "approver" } as never)).toBe(true);
    expect(isApprover({ routing_role: null, roles: ["approver"] } as never)).toBe(true);
    expect(isApprover({ routing_role: null, roles: ["auditor"] } as never)).toBe(false);
    expect(isApprover(undefined)).toBe(false);
  });

  it("says what each refusal means, and never prints a backend detail", () => {
    expect(resetFailure(new DemoResetError(403, "approvers_only"))).toBe(RESET_WORDS[403]);
    expect(resetFailure(new DemoResetError(409, "reset_running"))).toBe(RESET_WORDS[409]);
    expect(resetFailure(new DemoResetError(500, "boom"))).toBe("The reset did not start.");
    expect(resetFailure(new Error("secret detail"))).toBe("The reset did not start.");
  });

  it("reads the latest run's state in plain words, and nothing when no reset has run", () => {
    const now = Date.parse("2026-10-26T03:00:00Z");
    const fresh = new Date(now - 60_000).toISOString();
    expect(resetProgress({ run_id: null, state: "queued", started_at: null }, now, null)).toBe(queuedWords);
    expect(resetProgress({ run_id: 9, state: "running", started_at: null }, now, null)).toBe(running);
    expect(resetProgress({ run_id: 9, state: "succeeded", started_at: fresh }, now, null)).toBe("The demo is reset. A new run is in place.");
    expect(resetProgress({ run_id: 9, state: "failed", started_at: fresh }, now, null)).toMatch(/demo_reset job run/);
    expect(resetProgress({ run_id: null, state: "none", started_at: null }, now, null)).toBeNull();
    expect(resetProgress(undefined, now, null)).toBeNull();
  });

  it("shows a finished run's success line only for a reset this browser pressed, or one started within minutes", () => {
    const now = Date.parse("2026-10-26T03:00:00Z");
    const old = { run_id: 9, state: "succeeded" as const, started_at: "2026-10-24T15:00:00Z" };
    expect(resetProgress(old, now, null)).toBeNull(); // the stale line: nothing is running and no one pressed here
    expect(resetProgress(old, now, Date.parse("2026-10-24T14:59:30Z"))).toBe("The demo is reset. A new run is in place.");
    expect(resetProgress({ ...old, state: "failed" }, now, null)).toBeNull();
    const recent = { ...old, started_at: new Date(now - 4 * 60_000).toISOString() };
    expect(resetProgress(recent, now, null)).toBe("The demo is reset. A new run is in place.");
    expect(resetProgress({ ...recent, started_at: null }, now, null)).toBeNull();
  });

  it("re-reads the screens when a run starts and when it ends, and not on a steady poll", () => {
    const s = (run_id: number | null, state: DemoResetStatusOut["state"]): DemoResetStatusOut => ({ run_id, state, started_at: null });
    expect(resetRefreshDue(null, s(null, "queued"))).toBe(false); // the first answer: the page shows what it did
    expect(resetRefreshDue({ run: null, state: "queued" }, s(9, "running"))).toBe(true); // a new run began
    expect(resetRefreshDue({ run: 9, state: "running" }, s(9, "running"))).toBe(false); // still running
    expect(resetRefreshDue({ run: 9, state: "running" }, s(9, "succeeded"))).toBe(true); // it ended
    expect(resetRefreshDue({ run: null, state: "queued" }, s(9, "failed"))).toBe(true); // queued, then failed
    expect(resetRefreshDue({ run: 8, state: "succeeded" }, s(9, "succeeded"))).toBe(true); // a newer run has ended
    expect(resetRefreshDue({ run: 9, state: "succeeded" }, s(9, "succeeded"))).toBe(false); // nothing changed
  });

  it("treats only queued and running as active (the status polls while one is)", () => {
    expect(["queued", "running"].map(isResetActive)).toEqual([true, true]);
    expect(["succeeded", "failed", "none", undefined].map(isResetActive)).toEqual([false, false, false, false]);
  });

  it("carries no em or en dash in what the dialog says", () => {
    const dashes = new RegExp(String.fromCharCode(0x2013, 0x2014));  // en and em dash: none in what the dialog says
    expect(`${RESET_BODY} ${RESET_TITLE} ${RESET_WORDS[409]}`).not.toMatch(dashes);
  });
});
