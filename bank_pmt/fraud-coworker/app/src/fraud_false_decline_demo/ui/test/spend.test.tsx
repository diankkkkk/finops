import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { HALT_PLACEHOLDER } from "@/components/fraud/spend";
import { SNAP, installApi, renderAt } from "./harness";

const spend = SNAP["GET /api/spend"].body as { you: { tokens: number; ceiling: number; usd: number | null }; source: string };

describe("AI spend in the dock", () => {
  it("is one compact line under the limit, never the same figures twice (Spencer 10/26)", async () => {
    installApi();
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    const tile = await within(dock).findByTestId("budget-tile");
    expect(tile).toHaveClass("dc-dock-spend");
    expect(within(dock).queryByTestId("spend-line")).toBeNull();
    expect(dock).not.toHaveTextContent("Your AI use:");
  });

  it("shows tokens against the ceiling, and no dollar figure the backend did not send", async () => {
    installApi();
    renderAt("/");
    const tile = await within(await screen.findByTestId("agent-dock")).findByTestId("budget-tile");
    expect(spend.you.usd).toBeNull();
    expect(tile).toHaveAttribute("data-usd", "none");
    expect(tile).toHaveTextContent("tokens");
    // The metering source is a data-source detail: shown only with Show data sources on (live audit 10/24).
    expect(tile).not.toHaveTextContent(spend.source);
  });

  it("shows dollars when the backend sends them, and the agent run when there is one", async () => {
    const withUsd = { status: 200, body: { ...(SNAP["GET /api/spend"].body as object),
      you: { ...spend.you, tokens: 12400, usd: 0.37 }, agent: { ceiling: 500000, operator: "agent-sp", tokens: 20000, usd: 0.6 }, agent_run_id: 42 } };
    installApi({ "GET /api/spend": withUsd });
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    const tiles = await within(dock).findAllByTestId("budget-tile");
    // One tile, so the business case and its action stay above the fold at 1440 (live audit 10/24 P1-5).
    expect(tiles).toHaveLength(1);
    expect(tiles[0]).toHaveAttribute("data-usd", "present");
    expect(tiles[0]).toHaveTextContent("$0.37");
    expect(tiles[0]).toHaveTextContent("12.4K");
    expect(within(dock).queryByTestId("spend-agent")).toBeNull();  // the agent's run is behind Show data sources
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    const agent = await within(dock).findByTestId("spend-agent");
    expect(agent).toHaveTextContent("The agent's last run: 20.0K tokens");
    await waitFor(() => expect(within(dock).getByTestId("spend-agent")).toHaveTextContent("run 42"));
  });
});

// G9: the limit, the window, what happens at the limit, the agent's own runs, and the halt.
type SpendBody = Record<string, unknown> & { you: { ceiling: number; tokens: number; usd: number | null; operator: string } };
const withSpend = (patch: Partial<SpendBody>) => ({ status: 200, body: { ...(SNAP["GET /api/spend"].body as SpendBody), ...patch } });
const ZERO_AGENT = { operator: "portfolio agent", tokens: 0, ceiling: 400000, usd: null };
const DRAFTED = { operator: "portfolio agent", tokens: 40430, ceiling: 400000, usd: null };

describe("AI budget controls (G9)", () => {
  it("states the limit, its window, and what happens at the limit", async () => {
    installApi();
    renderAt("/");
    await screen.findByTestId("agent-dock");
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    const limit = await within(screen.getByTestId("agent-dock")).findByTestId("spend-limit");
    expect(limit).toHaveTextContent("Your limit is 200K tokens today.");
    expect(limit).toHaveTextContent("At the limit, chat stops until 00:00 UTC");
    expect(limit).toHaveTextContent("Genie still answers.");
  });

  it("a scheduled tick that spent nothing does not hide the run that drafted", async () => {
    installApi({ "GET /api/spend": withSpend({ agent: ZERO_AGENT, agent_run_id: 9, agent_run_state: "succeeded",
      agent_run_outcome: "no_change", agent_spent: DRAFTED, agent_spent_run_id: 8 }) });
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    expect(await within(dock).findByTestId("spend-agent")).toHaveTextContent(
      "The agent's last run: 0 tokens (no change, so no model call).");
    expect(within(dock).getByTestId("spend-agent-spent")).toHaveTextContent("Last run that spent: 40.4K tokens");
    expect(within(dock).getByTestId("spend-agent-spent")).toHaveTextContent("run 8");  // the run id is a data-source detail
  });

  it("a queued agent run is named, not hidden", async () => {
    installApi({ "GET /api/spend": withSpend({ agent: null, agent_run_id: 10, agent_run_state: "queued", agent_spent: DRAFTED,
      agent_spent_run_id: 8 }) });
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    expect(await within(dock).findByTestId("spend-agent")).toHaveTextContent("The agent's run is queued. Its tokens show when it ends.");
  });

  it("over today's ceiling the tile is halted, and the chat input is disabled with the reason", async () => {
    installApi({ "GET /api/spend": withSpend({ you: { operator: "fraud.analyst@demo-issuer.example", tokens: 200000, ceiling: 200000, usd: null } }) });
    renderAt("/comparison");
    const panel = await screen.findByTestId("chat-panel");
    expect(await within(panel).findByTestId("chat-halted")).toHaveTextContent("Your chat stopped at today's AI budget,");
    expect(within(panel).getByTestId("chat-input")).toBeDisabled();
    expect(within(panel).getByTestId("chat-send")).toBeDisabled();
    expect(within(panel).getAllByTestId("chat-suggestion")[0]).toBeDisabled();
    const dock = screen.getByTestId("agent-dock");
    expect(within(dock).getByText(HALT_PLACEHOLDER)).toBeInTheDocument();
    expect(dock.querySelector("button.dc-send")).toBeDisabled();
    expect(within(dock).getByTestId("budget-tile")).toHaveAttribute("data-halted", "true");
    expect(within(dock).getByTestId("budget-tile")).toHaveTextContent("Your chat stopped at today's AI budget,");
    expect(within(dock).queryByText(/the agent stopped/)).toBeNull();
    expect(within(dock).getByRole("button", { name: "Request more tokens" })).toBeInTheDocument();
  });

  it("over the ceiling, Enter in the dock input sends nothing", async () => {
    const api = installApi({ "GET /api/spend": withSpend({ you: { operator: "fraud.analyst@demo-issuer.example", tokens: 200000, ceiling: 200000, usd: null } }) });
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    expect(await within(dock).findByTestId("budget-tile")).toHaveAttribute("data-halted", "true");
    const input = dock.querySelector("input.dc-dock-input") as HTMLInputElement;
    await userEvent.type(input, "What did the T4 run show?{enter}");
    expect(api.calls.filter((c) => c.path === "/api/chat")).toHaveLength(0);
  });

  it("a send the backend refuses with 429 shows the backend's reason", async () => {
    const reason = "The model budget for your sign-in is spent for today, so the model was not called. It resets at 00:00 UTC.";
    installApi({ "POST /api/chat": { status: 429, body: { error: "budget_spent", detail: reason } } });
    renderAt("/comparison");
    const panel = await screen.findByTestId("chat-panel");
    await userEvent.type(within(panel).getByTestId("chat-input"), "How many chargebacks in T3PXTRV?");
    await userEvent.click(within(panel).getByTestId("chat-send"));
    expect(await within(panel).findByTestId("chat-error")).toHaveTextContent(reason);
  });

  it("dollars show only from a sent figure, and the rate's source sits behind data sources", async () => {
    installApi({ "GET /api/spend": withSpend({ you: { operator: "fraud.analyst@demo-issuer.example", tokens: 12400, ceiling: 200000, usd: 0.37 },
      app_total_tokens: 15000, app_total_usd: 0.45, usd_per_1k_tokens: 0.03, usd_rate_source: "Pricing page, 2026-10-24" }) });
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    expect(await within(dock).findByTestId("budget-tile")).toHaveTextContent("$0.37");
    expect(within(dock).queryByTestId("spend-sources")).toBeNull();
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    const sources = await within(dock).findByTestId("spend-sources");
    expect(sources).toHaveTextContent("All people today: 15.0K tokens, $0.45.");
    expect(sources).toHaveTextContent("Pricing page, 2026-10-24");
  });
});

describe("Enter in the request-more reason (review finding 8)", () => {
  it("two Enters while the first request is pending send one request", async () => {
    const api = installApi({ "GET /api/spend": withSpend({ you: { operator: "fraud.analyst@demo-issuer.example", tokens: 200000, ceiling: 200000, usd: null } }) });
    // Hold the request open, so the second Enter lands while the first is still pending.
    const answer = globalThis.fetch as unknown as { getMockImplementation: () => (...a: unknown[]) => unknown; mockImplementation: (f: unknown) => void };
    const served = answer.getMockImplementation();
    answer.mockImplementation((input: unknown, init?: RequestInit) => {
      if (String(input).startsWith("/api/budget/requests") && init?.method === "POST") {
        api.calls.push({ method: "POST", path: "/api/budget/requests", body: JSON.parse(String(init.body)) });
        return new Promise(() => {});
      }
      return served(input, init);
    });
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    expect(await within(dock).findByTestId("budget-tile")).toHaveAttribute("data-halted", "true");
    await userEvent.click(within(dock).getByRole("button", { name: "Request more tokens" }));
    const form = await within(dock).findByTestId("spend-request");
    const reason = within(form).getByRole("textbox", { name: "Reason for the request" });
    await userEvent.type(reason, "Rehearsing the disputes demo{enter}{enter}");
    await waitFor(() => expect(api.calls.filter((c) => c.method === "POST" && c.path === "/api/budget/requests")).toHaveLength(1));
    expect(api.calls.filter((c) => c.method === "POST" && c.path === "/api/budget/requests")).toHaveLength(1);
  });
});
