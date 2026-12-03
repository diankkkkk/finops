// Loading (CERTIFY 1, 2026-11-06): every write shows its spinner and the step it waits on; every read region shows a
// loading element while it waits; the page bar and the cold notice; the run lookups go out together; only transient
// failures are retried. "Held" requests wait until the test releases them, so the pending state can be seen.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api";
import { retryQuery } from "@/lib/query";
import { RunJoinError, RunStartError, DemoResetError } from "@/lib/shell-api";
import { SNAP, HERO_ID, RUNS_ON, approveViaCard, installApi, renderAt } from "./harness";
import { RESET_LABEL, RESET_TITLE } from "@/components/fraud/reset";

const pending = (SNAP["GET /api/proposals"].body as { proposals: { proposal_id: string }[] }).proposals[0];
const none = { status: 200, body: { state: "none" } };
const noJoin = { status: 200, body: { state: "none" } };
// Every loading element the kit or Fraud draws: the kit's skeleton blocks, the reveal wrapper that carries aria-busy, the
// spinner, the page bar, and the run banner's placeholder-less fade.
const LOADING = ".dc-skel-box, [aria-busy='true'], .dc-spinner, .ffd-busy-line, .dc-pagebar, .ffd-run-banner";

/** Holds the requests that match until the returned release() runs; everything else answers from the snapshot. */
function hold(match: (method: string, path: string) => boolean) {
  const answer = globalThis.fetch;
  let release!: () => void;
  const gate = new Promise<void>((r) => { release = r; });
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    return match(method, url.pathname) ? gate.then(() => answer(input, init)) : answer(input, init);
  });
  return { release };
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("every write shows its spinner and the step it waits on", () => {
  it("approve: the button says Approving and the card names the broker step", async () => {
    installApi();
    const h = hold((m, p) => m === "POST" && p === `/api/proposals/${pending.proposal_id}/approve`);
    renderAt("/proposals");
    await approveViaCard();
    const card = await screen.findByTestId("checkpoint-card");
    const button = within(card).getByRole("button", { name: "Approving..." });
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(card.querySelector(".dc-spinner")).not.toBeNull();
    expect(card).toHaveTextContent("Checking your approval");
    h.release();
    await screen.findByTestId("approved");
  });

  it("override: the button says Recording and the card names the write", async () => {
    installApi();
    const h = hold((m, p) => m === "POST" && p.endsWith("/override"));
    renderAt("/proposals");
    const card = await screen.findByTestId("checkpoint-card");
    await userEvent.click(within(card).getByRole("button", { name: "Override with reason" }));
    const dialog = await screen.findByRole("dialog", { name: "Override the agent's recommendation" });
    await userEvent.type(within(dialog).getByPlaceholderText("Add a note for the record"), "Checked the replay");
    await userEvent.click(within(dialog).getByRole("button", { name: "Override with reason" }));
    expect(await within(card).findByRole("button", { name: "Recording..." })).toHaveAttribute("aria-busy", "true");
    expect(card).toHaveTextContent("Recording your reason beside this proposal. Routing does not change.");
    h.release();
  });

  it("start my run (the live-record steer): the button and the line say the run takes about a minute", async () => {
    installApi({ "GET /api/runs/mine": none, "GET /api/runs/join": noJoin });
    const h = hold((m, p) => m === "POST" && p === "/api/runs/start");
    renderAt("/proposals");
    const steer = await screen.findByTestId("live-record-steer");
    await userEvent.click(within(steer).getByRole("button", { name: "Start my run" }));
    // Kit 1.3.0: a busy button is aria-disabled and ignores clicks, but keeps keyboard focus (not native-disabled).
    const starting = await within(steer).findByRole("button", { name: "Starting..." });
    expect(starting).toHaveAttribute("aria-busy", "true");
    expect(starting).toHaveAttribute("aria-disabled", "true");
    expect(steer).toHaveTextContent("Starting your run. This takes about a minute.");
    h.release();
  });

  it("join a run: the join button and the line say the request is on its way", async () => {
    const oneOpenRun = { status: 200, body: { runs: [{ state: "started", run_id: "r1", run_name: "run-1711f4ac",
      presenter: "spencer.cook@databricks.com", lakebase_branch: "projects/p/branches/run-1711f4ac", started_at: null,
      expires_at: "2026-11-05T20:00:00Z", message: null }] } };
    installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": noJoin, "GET /api/runs/open": oneOpenRun });
    const h = hold((m, p) => m === "POST" && p === "/api/runs/join");
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Join a run" }));
    const dialog = await screen.findByRole("dialog", { name: "Join a run" });
    await userEvent.click(within(dialog).getByRole("radio", { name: /Auditor/ }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Join" }));
    expect(await within(dialog).findByText("Joining run-1711f4ac as auditor. This can take a few minutes.")).toBeInTheDocument();
    h.release();
  });

  it("start the feed: the button and the line say the feed is starting", async () => {
    installApi();
    const h = hold((m, p) => m === "POST" && p === "/api/feed/start");
    renderAt("/");
    const primary = await screen.findByTestId("feed-primary");
    await waitFor(() => expect(primary).not.toBeDisabled());
    fireEvent.click(primary);
    expect(await screen.findByText("Starting the feed. Authorizations arrive about one a second.")).toBeInTheDocument();
    expect(screen.getByTestId("feed-primary")).toHaveAttribute("aria-busy", "true");
    h.release();
  });

  it("send the next authorization: the button and the line say one is being sent", async () => {
    installApi();
    renderAt("/proposals");
    await approveViaCard();
    await screen.findByTestId("approved");
    const h = hold((m, p) => m === "POST" && p === "/api/feed/inject-next");
    await userEvent.click(screen.getByTestId("inject-next"));
    expect(await screen.findByRole("button", { name: "Sending..." })).toHaveAttribute("aria-busy", "true");
    expect(screen.getByText("Sending one authorization to be scored.")).toBeInTheDocument();
    h.release();
  });

  it("run now: the button and the line say the agent is starting", async () => {
    installApi();
    const h = hold((m, p) => m === "POST" && p === "/api/agent/run");
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("run-now"));
    expect(await screen.findByText("Starting the portfolio agent. This takes about a minute.")).toBeInTheDocument();
    h.release();
  });

  it("try the write without an approval: the button and the line say the agent is trying it", async () => {
    installApi();
    const h = hold((m, p) => m === "POST" && p === "/api/routing/agent-attempt");
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("direct-write"));
    expect(await screen.findByText("Trying the write as the agent's principal. Nothing is written if it is refused.")).toBeInTheDocument();
    h.release();
  });

  it("verify as auditor: the button and the line say the check is running", async () => {
    installApi({ "GET /api/me": { status: 200, body: { ...(SNAP["GET /api/me"].body as object), roles: ["auditor"], groups: ["fraud-demo-auditors"] } } });
    const h = hold((m, p) => m === "POST" && p === "/api/auditor/verify");
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("auditor-run"));
    expect(await screen.findByRole("button", { name: "Checking..." })).toHaveAttribute("aria-busy", "true");
    expect(screen.getByText("Reading the record, then trying one write as you. Nothing is written if it is refused.")).toBeInTheDocument();
    h.release();
  });

  it("request more tokens: the button and the line say the request is being sent", async () => {
    const halted = { status: 200, body: { ...(SNAP["GET /api/spend"].body as object),
      you: { operator: "fraud.analyst@demo-issuer.example", tokens: 200000, ceiling: 200000, usd: null } } };
    const budget = { status: 200, body: { person: "fraud.analyst@demo-issuer.example", budget_window: "2026-10-24", base_ceiling: 200000,
      ceiling: 200000, granted_today: 0, used: 200000, halted: true, usd: 0, ceiling_usd: 0, price_label: "illustrative, not a quote",
      pending: null, latest: null, is_approver: false, persistence: "in process only", record_attached: false } };
    installApi({ "GET /api/spend": halted, "GET /api/budget": budget });
    const h = hold((m, p) => m === "POST" && p === "/api/budget/requests");
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    await userEvent.click(await within(dock).findByRole("button", { name: "Request more tokens" }));
    const form = await screen.findByTestId("spend-request");
    await userEvent.type(within(form).getByLabelText("Reason for the request"), "Disputes review for the call");
    await userEvent.click(within(form).getByRole("button", { name: "Send request" }));
    expect(await within(form).findByText("Sending your request to the budget admins.")).toBeInTheDocument();
    h.release();
  });
});

it("reset the demo: the dialog's button and its status say the reset job is starting", async () => {
  installApi();
  const h = hold((m, p) => m === "POST" && p === "/api/demo/reset");
  renderAt("/");
  fireEvent.click(await screen.findByRole("button", { name: "Account" }));
  fireEvent.click(await screen.findByRole("menuitem", { name: RESET_LABEL }));
  const dialog = await screen.findByRole("dialog", { name: RESET_TITLE });
  await userEvent.click(within(dialog).getByRole("button", { name: RESET_LABEL }));
  expect(await within(dialog).findByRole("button", { name: "Starting..." })).toHaveAttribute("aria-busy", "true");
  expect(dialog).toHaveTextContent("Starting the reset job. This takes about a minute.");
  h.release();
});

it("approve a budget request: the panel says the change is being recorded", async () => {
  const request = { request_id: "r1", principal: "fraud.analyst@demo-issuer.example", budget_window: "2026-10-24", tokens: 250000,
    reason: "Disputes review for the call", requested_by: "fraud.analyst@demo-issuer.example", requested_at: "2026-10-24T15:00:00Z",
    expires_at: "2026-10-24T15:15:00Z", status: "pending", decided_by: "", decided_at: null, decision_reason: "", self_approved: false };
  const admin = { status: 200, body: { budget_window: "2026-10-24", price_label: "illustrative, not a quote",
    rows: [{ principal: "fraud.analyst@demo-issuer.example", spent_tokens: 200000, ceiling_tokens: 200000, spent_usd: 2.4,
             ceiling_usd: 2.4, halted: true, is_fleet: false }], requests: [request] } };
  installApi({ "GET /api/budget": { status: 200, body: { person: "fraud.analyst@demo-issuer.example", budget_window: "2026-10-24",
    base_ceiling: 200000, ceiling: 200000, granted_today: 0, used: 0, halted: false, usd: 0, ceiling_usd: 0,
    price_label: "illustrative, not a quote", pending: null, latest: null, is_approver: true, persistence: "in process only",
    record_attached: false } }, "GET /api/budget/admin": admin });
  const h = hold((m, p) => m === "POST" && p === "/api/budget/requests/r1/approve");
  renderAt("/");
  fireEvent.click(await screen.findByRole("button", { name: "Account" }));
  fireEvent.click(await screen.findByRole("menuitem", { name: "Budgets (admin)" }));
  const panel = await screen.findByTestId("budget-admin");
  await userEvent.type(await within(panel).findByLabelText("Reason for the approval"), "Approved for the 10/30 call");
  await userEvent.click(within(panel).getByRole("button", { name: "Approve" }));
  expect(await within(panel).findByText("Recording the budget change.")).toBeInTheDocument();
  h.release();
});

describe("every read region shows a loading element while it waits", () => {
  it.each([["/"], ["/comparison"], ["/proposals"], [`/auth/${HERO_ID}`]])("%s: the page shows a loading element in every region while it waits", async (path) => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
    renderAt(path);
    // The router mounts after a tick. While the data waits, the page shows its loading elements (the identity chip and
    // the page's own skeletons) ...
    // the identity placeholder shows after the kit's 300 ms delay
    await waitFor(() => expect(document.querySelector(".ffd-who .dc-skel-box")).not.toBeNull());
    expect(document.querySelectorAll(LOADING).length).toBeGreaterThan(0);
    // ... and every region on the page while its data waits carries a loading element (words alone are not a loading state).
    for (const region of document.querySelectorAll("[data-region]")) {
      // The Run-now bar has no read of its own until it is pressed, so it has nothing to load (certify 2: it sits outside
      // the proposal's skeleton and shows at once).
      if (region.getAttribute("data-extension") === "fraud.agent-run") continue;
      expect(region.querySelector(LOADING), `region ${region.getAttribute("data-region")} shows no loading element`).not.toBeNull();
    }
    // Every loading element sits inside the kit's .dc-root scope, so it takes the theme tokens and the type in both themes.
    for (const el of document.querySelectorAll(LOADING)) {
      expect(el.closest(".dc-root"), `loading element outside .dc-root: ${el.className}`).not.toBeNull();
    }
  });
});

describe("the page bar", () => {
  it("the bar shows while a query is in flight and goes once the data lands", async () => {
    const base = installApi();
    const h = hold((m, p) => m === "GET" && p === "/api/queue");
    renderAt("/");
    await waitFor(() => expect(document.querySelector(".dc-pagebar")).not.toBeNull());
    h.release();
    await waitFor(() => expect(document.querySelector(".dc-pagebar")).toBeNull());
    expect(base.calls.some((c) => c.path === "/api/queue")).toBe(true);
  });
});

describe("the run lookups go out together, and only transient failures are retried", () => {
  it("the join is requested while the run lookup is still waiting", async () => {
    const base = installApi({ ...RUNS_ON, "GET /api/runs/mine": none, "GET /api/runs/join": noJoin });
    const h = hold((m, p) => m === "GET" && p === "/api/runs/mine");
    renderAt("/");
    await waitFor(() => expect(base.calls.some((c) => c.path === "/api/runs/join")).toBe(true));
    expect(base.calls.some((c) => c.path === "/api/runs/mine")).toBe(false);
    h.release();
  });

  it("the run and join errors are ApiErrors, so the retry rule reads their status", () => {
    expect(new RunStartError(409, "run_open")).toBeInstanceOf(ApiError);
    expect(new RunJoinError(403, "not_eligible")).toBeInstanceOf(ApiError);
    expect(new DemoResetError(403, "approvers_only")).toBeInstanceOf(ApiError);
    expect(retryQuery(0, new RunJoinError(403, "not_eligible"))).toBe(false);
    expect(retryQuery(0, new RunStartError(503, ""))).toBe(true);
  });

  it.each([[403], [500]])("a %i answer is shown at once, not retried", async (status) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: retryQuery, retryDelay: 1 } } });
    const wrapper = ({ children }: { children: React.ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    const probe = vi.fn(async () => { throw new ApiError(status, "", {}); });
    renderHook(() => useQuery({ queryKey: ["probe", status], queryFn: probe }), { wrapper });
    await waitFor(() => expect(client.getQueryState(["probe", status])?.status).toBe("error"));
    expect(probe).toHaveBeenCalledTimes(1);
  });

  it("a 503 is retried up to three times before it is shown", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: retryQuery, retryDelay: 1 } } });
    const wrapper = ({ children }: { children: React.ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    const probe = vi.fn(async () => { throw new ApiError(503, "", {}); });
    renderHook(() => useQuery({ queryKey: ["probe", 503], queryFn: probe }), { wrapper });
    await waitFor(() => expect(client.getQueryState(["probe", 503])?.status).toBe("error"));
    expect(probe).toHaveBeenCalledTimes(4);
  });
});
