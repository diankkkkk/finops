// Join a run in the account menu (ADR 0023 item 5): pick an open run (or the one a ?run= link names), a hat, one request.
// Nobody types a run ID. A queued join that the server does not answer in time says so; the owner's join link still copies.
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CLOSED_RUN, HAT_NEEDED, JOIN_LABEL, JOIN_TIMEOUT, JOIN_WAIT_MS, NONE_OPEN, RUN_NEEDED } from "@/components/fraud/runs";
import { installApi, renderAt, RUNS_ON } from "./harness";

const none = { status: 200, body: { state: "none" } };
const started = { status: 200, body: { state: "started", run_id: "r1", run_name: "run-1711f4ac", presenter: "fraud.analyst@demo-issuer.example",
  lakebase_branch: "projects/p/branches/run-1711f4ac", started_at: "2026-11-05T18:00:00Z", expires_at: "2026-11-05T20:00:00Z", message: null } };
const queued = { status: 200, body: { state: "queued", run_name: "run-1711f4ac", hat: "viewer", requested_at: "2026-11-05T18:00:00Z" } };
const openRun = (name: string, presenter: string) => ({ state: "started", run_id: `id-${name}`, run_name: name, presenter,
  lakebase_branch: `projects/p/branches/${name}`, started_at: "2026-11-05T18:00:00Z", expires_at: "2026-11-05T20:00:00Z", message: null });
const OPEN_ONE = { status: 200, body: { runs: [openRun("run-1711f4ac", "spencer.cook@databricks.com")] } };
const OPEN_TWO = { status: 200, body: { runs: [openRun("run-2b3c4d5e", "spencer.cook@databricks.com"), openRun("run-1711f4ac", "marc.leprince@databricks.com")] } };
const OPEN_OTHER = { status: 200, body: { runs: [openRun("run-2b3c4d5e", "spencer.cook@databricks.com")] } };
const OPEN_NONE = { status: 200, body: { runs: [] } };
const CLOCK = /\d{1,2}:\d{2} [AP]M/;

/** Opens the account menu's Join a run dialog and returns it. */
async function openJoin() {
  fireEvent.click(await screen.findByRole("button", { name: "Account" }));
  fireEvent.click(await screen.findByRole("menuitem", { name: JOIN_LABEL }));
  return screen.findByRole("dialog", { name: JOIN_LABEL });
}

describe("Join a run (account menu, runs on)", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    window.history.replaceState({}, "", "/");
  });

  it("lists each open run as a card with its presenter and end time, and no ID field", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_TWO });
    renderAt("/");
    const dialog = await openJoin();
    const runs = await within(dialog).findByRole("radiogroup", { name: "Run" });
    expect(within(runs).getAllByRole("radio").map((r) => r.getAttribute("value"))).toEqual(["run-2b3c4d5e", "run-1711f4ac"]);
    expect(within(runs).getByRole("radio", { name: "run-1711f4ac" })).toHaveAccessibleDescription(
      new RegExp(`^marc\\.leprince@databricks\\.com's run\\. Ends ${CLOCK.source}\\.$`));
    expect(within(dialog).queryByRole("textbox")).toBeNull();
  });

  it("preselects the one open run, and Join waits for a hat", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_ONE });
    renderAt("/");
    const dialog = await openJoin();
    expect(await within(dialog).findByRole("radio", { name: "run-1711f4ac" })).toBeChecked();
    const join = within(dialog).getByRole("button", { name: "Join" });
    expect(join).toBeDisabled();
    expect(within(dialog).getByText(HAT_NEEDED)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("radio", { name: /Auditor/ }));
    expect(join).toBeEnabled();
  });

  it("does not preselect when several runs are open, and says to choose one", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_TWO });
    renderAt("/");
    const dialog = await openJoin();
    await within(dialog).findByRole("radiogroup", { name: "Run" });
    for (const r of within(dialog).getAllByRole("radio", { name: /run-/ })) expect(r).not.toBeChecked();
    expect(within(dialog).getByText(RUN_NEEDED)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("radio", { name: /Viewer/ }));
    expect(within(dialog).getByRole("button", { name: "Join" })).toBeDisabled();
  });

  it("says no run is open, with no ID field to fall back on", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_NONE });
    renderAt("/");
    const dialog = await openJoin();
    expect(await within(dialog).findByText(NONE_OPEN)).toBeInTheDocument();
    expect(within(dialog).queryByRole("radiogroup", { name: "Run" })).toBeNull();
    expect(within(dialog).queryByRole("textbox")).toBeNull();
    await userEvent.click(within(dialog).getByRole("radio", { name: /Viewer/ }));
    expect(within(dialog).getByRole("button", { name: "Join" })).toBeDisabled();
  });

  it("preselects the run a ?run= link names, even among several open runs", async () => {
    window.history.replaceState({}, "", "/?run=RUN-1711F4AC");
    const { calls } = installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_TWO,
      "POST /api/runs/join": queued });
    renderAt("/");
    const dialog = await screen.findByRole("dialog", { name: JOIN_LABEL });
    expect(await within(dialog).findByRole("radio", { name: "run-1711f4ac" })).toBeChecked();
    expect(within(dialog).getByRole("radio", { name: "run-2b3c4d5e" })).not.toBeChecked();
    await userEvent.click(within(dialog).getByRole("radio", { name: /Viewer/ }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Join" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/api/runs/join")?.body).toEqual({ run: "run-1711f4ac", hat: "viewer" }));
  });

  it("says the run is not open when a ?run= link names a run that is not open", async () => {
    window.history.replaceState({}, "", "/?run=RUN-1711F4AC");
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_OTHER });
    renderAt("/");
    const dialog = await screen.findByRole("dialog", { name: JOIN_LABEL });
    expect(await within(dialog).findByText(CLOSED_RUN)).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Join" })).toBeDisabled();
  });

  it("posts the run and the hat picked, once", async () => {
    const { calls } = installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_ONE,
      "POST /api/runs/join": { status: 200, body: { state: "queued", run_name: "run-1711f4ac", hat: "co_approver", requested_at: "2026-11-05T18:00:00Z" } } });
    renderAt("/");
    const dialog = await openJoin();
    await within(dialog).findByRole("radio", { name: "run-1711f4ac" });
    await userEvent.click(within(dialog).getByRole("radio", { name: /Co-approver/ }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Join" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "POST" && c.path === "/api/runs/join")).toHaveLength(1));
    expect(calls.find((c) => c.method === "POST" && c.path === "/api/runs/join")?.body).toEqual({ run: "run-1711f4ac", hat: "co_approver" });
    expect(await within(dialog).findByText("Joining run-1711f4ac as co-approver. This can take a few minutes.")).toBeInTheDocument();
  });

  it("shows the three hats as cards with one line each, and none chosen", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_ONE });
    renderAt("/");
    const dialog = await openJoin();
    const group = within(dialog).getByRole("radiogroup", { name: "Hat" });
    const radios = within(group).getAllByRole("radio");
    expect(radios).toHaveLength(3);
    expect(radios.map((r) => r.getAttribute("value"))).toEqual(["viewer", "auditor", "co_approver"]);
    expect(within(group).getByRole("radio", { name: "Viewer" })).toHaveAccessibleDescription("See the run as it happens.");
    expect(within(group).getByRole("radio", { name: "Auditor" })).toHaveAccessibleDescription("Check the record. You cannot change it.");
    expect(within(group).getByRole("radio", { name: "Co-approver" })).toHaveAccessibleDescription("A second approval on every change.");
    expect(radios.some((r) => (r as HTMLInputElement).checked)).toBe(false);
  });

  it("moves the hat with the arrow keys", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_ONE });
    renderAt("/");
    const dialog = await openJoin();
    const viewer = within(dialog).getByRole("radio", { name: /Viewer/ });
    viewer.focus();
    await userEvent.keyboard(" ");
    expect(viewer).toBeChecked();
    await userEvent.keyboard("{ArrowDown}");
    expect(within(dialog).getByRole("radio", { name: /Auditor/ })).toBeChecked();
    expect(viewer).not.toBeChecked();
  });

  it("says the server found no live run when a join is refused as not found", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_ONE,
      "POST /api/runs/join": { status: 404, body: { error: "run_not_found" } } });
    renderAt("/");
    const dialog = await openJoin();
    await within(dialog).findByRole("radio", { name: "run-1711f4ac" });
    await userEvent.click(within(dialog).getByRole("radio", { name: /Viewer/ }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Join" }));
    expect(await within(dialog).findByText(CLOSED_RUN)).toBeInTheDocument();
  });

  it("says so, plainly, when a queued join is still not answered after 90 seconds", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": queued, "GET /api/runs/open": OPEN_ONE,
      "POST /api/runs/join": queued });
    renderAt("/");
    const dialog = await openJoin();
    await within(dialog).findByRole("radio", { name: "run-1711f4ac" });
    fireEvent.click(within(dialog).getByRole("radio", { name: /Viewer/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Join" }));
    await waitFor(() => expect(within(dialog).getByText("Joining run-1711f4ac as viewer. This can take a few minutes.")).toBeInTheDocument(), { timeout: 3000 });
    act(() => { vi.advanceTimersByTime(JOIN_WAIT_MS - 5_000); });
    expect(within(dialog).queryByText(JOIN_TIMEOUT)).toBeNull();
    act(() => { vi.advanceTimersByTime(10_000); });
    await waitFor(() => expect(within(dialog).getByText(JOIN_TIMEOUT)).toBeInTheDocument(), { timeout: 3000 });
  });

  it("offers nothing while runs are off", async () => {
    installApi();
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    expect(screen.queryByRole("menuitem", { name: JOIN_LABEL })).toBeNull();
  });

  it("shows the owner's run as one chip in the top bar, with a copy button for the join link", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    installApi({ ...RUNS_ON, "GET /api/runs/mine": started, "GET /api/runs/join": none });
    renderAt("/");
    const chip = await screen.findByTestId("run-chip");
    expect(chip.closest("header.dc-topbar")).not.toBeNull();
    expect(chip).toHaveTextContent(new RegExp(`^run-1711f4ac · Ends ${CLOCK.source}$`));
    expect(screen.queryByText("Send this link to the people joining you.")).toBeNull();
    await userEvent.click(within(chip).getByRole("button", { name: "Copy join link" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/?run=run-1711f4ac`));
    expect(await screen.findByTestId("run-chip")).toHaveTextContent("Link copied");
    await waitFor(() => expect(screen.getByTestId("run-chip")).not.toHaveTextContent("Link copied"), { timeout: 3000 });
  });

  it("keeps Copy join link in the account menu for the owner", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": started, "GET /api/runs/join": none });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    expect(await screen.findByRole("menuitem", { name: "Copy join link" })).toBeInTheDocument();
  });

  it("shows the joined run as one chip in the top bar, the hat first", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none,
      "GET /api/runs/join": { status: 200, body: { state: "joined", run_name: "run-1711f4ac", hat: "auditor", expires_at: "2026-11-05T20:00:00Z" } } });
    renderAt("/");
    const chip = await screen.findByTestId("run-chip");
    expect(chip.closest("header.dc-topbar")).not.toBeNull();
    expect(chip).toHaveTextContent(new RegExp(`^Auditor · run-1711f4ac · Ends ${CLOCK.source}$`));
    expect(within(chip).queryByRole("button")).toBeNull();
  });

  it("follows the polled state after the request was queued", async () => {
    let polls = 0;
    const { calls } = installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": none, "GET /api/runs/open": OPEN_ONE,
      "POST /api/runs/join": queued });
    const base = globalThis.fetch;
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.pathname : input.url;
      if (url.endsWith("/api/runs/join") && (init?.method ?? "GET") === "GET" && calls.some((c) => c.method === "POST" && c.path === "/api/runs/join")) {
        polls += 1;
        return Promise.resolve(new Response(JSON.stringify({ state: "joined", run_name: "run-1711f4ac", hat: "viewer", expires_at: "2026-11-05T20:00:00Z" }),
          { status: 200, headers: { "Content-Type": "application/json" } }));
      }
      return base(input, init);
    });
    renderAt("/");
    const dialog = await openJoin();
    await within(dialog).findByRole("radio", { name: "run-1711f4ac" });
    await userEvent.click(within(dialog).getByRole("radio", { name: /Viewer/ }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Join" }));
    expect(await within(dialog).findByText(/^You are in run-1711f4ac as viewer until/)).toBeInTheDocument();
    expect(polls).toBeGreaterThan(0);
  });
});
