import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { SYNTHETIC_NOTE } from "@/components/fraud/ask";
import { CHAT_ERROR } from "@/components/fraud/chat";
import type { ChatAnswerOut, ChatSuggestionsOut } from "@/lib/api";
import { chatContext } from "@/lib/shell-api";
import { CHAT_REFUSAL_Q, HERO_ID, SNAP, installApi, renderAt } from "./harness";

const suggestions = (SNAP["GET /api/chat/suggestions"].body as ChatSuggestionsOut).suggestions;
const recorded = (i: number) => SNAP[`POST /api/chat ${i}`].body as ChatAnswerOut;

async function openChat() {
  renderAt("/comparison");
  return screen.findByTestId("chat-panel");
}

async function askIn(panel: HTMLElement, q: string) {
  await userEvent.type(within(panel).getByTestId("chat-input"), q);
  await userEvent.click(within(panel).getByTestId("chat-send"));
}

describe("Analyst chat (G3)", () => {
  it("says what it can read and that it cannot write", async () => {
    installApi();
    const panel = await openChat();
    expect(panel).toHaveTextContent("read-only tools over this demo");
    expect(panel).toHaveTextContent("It cannot change routing.");
    expect(await within(panel).findAllByTestId("chat-suggestion")).toHaveLength(suggestions.length);
    for (const chip of within(panel).getAllByTestId("chat-suggestion")) expect(chip).toHaveClass("dc-btn-secondary");
  });

  it("answers a suggestion with the recorded answer, labeled mock, sources behind the toggle", async () => {
    const api = installApi();
    const panel = await openChat();
    const [first] = await within(panel).findAllByTestId("chat-suggestion");
    await userEvent.click(first);
    const turn = await within(panel).findByTestId("chat-turn");
    expect(within(turn).getByTestId("chat-text")).toHaveTextContent(recorded(0).text);
    expect(within(turn).getByTestId("chat-mock")).toHaveTextContent("mock numbers");
    expect(turn).toHaveTextContent(SYNTHETIC_NOTE);
    expect(api.calls.filter((c) => c.path === "/api/chat")).toHaveLength(1);
    expect(api.calls.find((c) => c.path === "/api/chat")?.body).toEqual({
      question: suggestions[0], history: [], context: { route: "/comparison" },
    });

    expect(within(turn).queryByTestId("chat-cites")).toBeNull();
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    const cites = within(turn).getByTestId("chat-cites");
    for (const c of recorded(0).citations) expect(cites).toHaveTextContent(c.number);
    expect(within(turn).getAllByTestId("chat-call").map((e) => e.dataset.tool))
      .toEqual(recorded(0).tool_calls.map((c) => c.name));
  });

  it("sends earlier answered turns back as text history", async () => {
    const api = installApi();
    const panel = await openChat();
    await userEvent.click((await within(panel).findAllByTestId("chat-suggestion"))[1]);
    await within(panel).findByTestId("chat-turn");
    await userEvent.click(within(panel).getAllByTestId("chat-suggestion")[2]);
    expect(await within(panel).findAllByTestId("chat-turn")).toHaveLength(2);
    const second = api.calls.filter((c) => c.path === "/api/chat")[1].body as { history: unknown[] };
    expect(second.history).toEqual([{ role: "user", content: suggestions[1] }, { role: "assistant", content: recorded(1).text }]);
  });

  it("shows a refusal as a refusal, with no tool calls", async () => {
    installApi();
    const panel = await openChat();
    await askIn(panel, CHAT_REFUSAL_Q);
    const turn = await within(panel).findByTestId("chat-turn");
    expect(turn.dataset.refused).toBe("true");
    expect(within(turn).getByTestId("chat-refused")).toHaveTextContent("refused");
    expect(within(turn).getByTestId("chat-text")).toHaveTextContent("I can't answer that from the data I can read.");
    expect(within(turn).queryAllByTestId("chat-call")).toHaveLength(0);
  });

  it("shows a rejected answer's numbers and keeps the tool results", async () => {
    const rejected: ChatAnswerOut = { ...recorded(1), text: "That answer named a number no tool returned, so it is not shown. The tool results are under Show data sources.",
      source: "no answer", citations: [], rejected_numbers: ["51"], fallback_reason: "rejected" };
    installApi({ "POST /api/chat": { status: 200, body: rejected } });
    const panel = await openChat();
    await askIn(panel, "Anything");
    const turn = await within(panel).findByTestId("chat-turn");
    expect(within(turn).queryByTestId("chat-mock")).toBeNull();
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    expect(within(turn).getByTestId("chat-rejected")).toHaveTextContent("51");
    expect(within(turn).getAllByTestId("chat-call")).toHaveLength(rejected.tool_calls.length);
  });

  it("shows a plain error state when the route fails", async () => {
    installApi({ "POST /api/chat": { status: 500, body: { error: "internal" } } });
    const panel = await openChat();
    await askIn(panel, "Anything");
    expect(await within(panel).findByTestId("chat-error")).toHaveTextContent(CHAT_ERROR);
  });

  it("sends the authorization on the detail screen with the question, from the dock", async () => {
    const api = installApi();
    renderAt(`/auth/${HERO_ID}`);
    const dock = await screen.findByTestId("agent-dock");
    await userEvent.type(await within(dock).findByLabelText("Ask or instruct the agent"), "Why was it declined?");
    await userEvent.keyboard("{Enter}");
    await within(dock).findByTestId("dock-answer");
    expect(api.calls.find((c) => c.path === "/api/console/ask")?.body).toEqual({
      question: "Why was it declined?", context: { route: `/auth/${HERO_ID}`, authorization_id: HERO_ID },
    });
  });
});

it("sends the proposal the Proposals screen shows, from the dock", async () => {
  const api = installApi();
  const proposalId = (SNAP["GET /api/proposals"].body as { proposals: { proposal_id: string }[] }).proposals[0].proposal_id;
  renderAt("/proposals");
  const dock = await screen.findByTestId("agent-dock");
  await userEvent.type(await within(dock).findByLabelText("Ask or instruct the agent"), "What does the proposal change?");
  await userEvent.keyboard("{Enter}");
  await within(dock).findByTestId("dock-answer");
  expect(api.calls.find((c) => c.path === "/api/console/ask")?.body).toEqual({
    question: "What does the proposal change?", context: { route: "/proposals", proposal_id: proposalId },
  });
});

describe("the screen the question carries", () => {
  it("names the route, and the authorization only on a detail page", () => {
    expect(chatContext("/", null)).toEqual({ route: "/" });
    expect(chatContext("/auth/174200072492")).toEqual({ route: "/auth/174200072492", authorization_id: 174200072492 });
    expect(chatContext("/auth/174200072492/note")).toEqual({ route: "/auth/174200072492/note" });
  });

  it("names the proposal only on Proposals, and only the one the screen shows", () => {
    expect(chatContext("/proposals", "prop-0001")).toEqual({ route: "/proposals", proposal_id: "prop-0001" });
    expect(chatContext("/comparison", "prop-0001")).toEqual({ route: "/comparison" });
    expect(chatContext("/proposals", null)).toEqual({ route: "/proposals" });
  });
});

it("pins the dock to the newest turn when the analyst sends, so the answer comes into view (live 10/24)", async () => {
  installApi();
  renderAt("/");
  const dock = await screen.findByTestId("agent-dock");
  const stream = dock.querySelector<HTMLElement>(".dc-dock-stream")!;
  Object.defineProperty(stream, "scrollHeight", { configurable: true, value: 2400 });
  Object.defineProperty(stream, "clientHeight", { configurable: true, value: 600 });
  stream.scrollTop = 0; // the analyst is reading the brief at the top
  await userEvent.type(await within(dock).findByLabelText("Ask or instruct the agent"), "Why was it declined?");
  await userEvent.keyboard("{Enter}");
  await within(dock).findByTestId("dock-answer");
  await new Promise((r) => requestAnimationFrame(() => r(null)));
  expect(stream.scrollTop).toBe(2400);
});
