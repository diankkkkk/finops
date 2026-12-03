import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { ASK_ERROR, SYNTHETIC_NOTE } from "@/components/fraud/ask";
import type { GenieAnswerOut, GenieSpaceOut } from "@/lib/api";
import { HERO_ID, SNAP, installApi, renderAt } from "./harness";

const space = SNAP["GET /api/genie/space"].body as GenieSpaceOut;
const recorded = SNAP["POST /api/genie/ask"].body as GenieAnswerOut;
const CLOSING = "Which approved transactions came back as fraud chargebacks, and which score source would have caught them?";

describe("Ask about this (G1)", () => {
  let api: ReturnType<typeof installApi>;
  beforeEach(() => {
    api = installApi();
  });

  it.each(["/comparison", `/auth/${HERO_ID}`])("is on %s with the space link and the closing question", async (path) => {
    renderAt(path);
    const panel = await screen.findByTestId("ask-panel");
    const link = await within(panel).findByTestId("ask-space-link");
    expect(link).toHaveAttribute("href", space.space_url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(space.space_url).toContain("/genie/rooms/01f1d70a094a1c72a68eaf8793d9f7fe");
    expect(within(panel).getAllByTestId("ask-suggestion")[0]).toHaveTextContent(CLOSING);
    // Suggestions are hairline chips, never a lava fill.
    for (const chip of within(panel).getAllByTestId("ask-suggestion")) expect(chip).toHaveClass("dc-btn-secondary");
  });

  it("asks the closing question in one click and shows Genie's text, labeled mock", async () => {
    renderAt("/comparison");
    const panel = await screen.findByTestId("ask-panel");
    await userEvent.click((await within(panel).findAllByTestId("ask-suggestion"))[0]);
    const answer = await within(panel).findByTestId("ask-answer");
    expect(answer).toHaveTextContent(recorded.text!);
    expect(within(answer).getByTestId("ask-mock")).toHaveTextContent("mock numbers");
    expect(answer).toHaveTextContent(SYNTHETIC_NOTE);
    const ask = api.calls.filter((c) => c.path === "/api/genie/ask");
    // The question only. The token is the request header's, never the body's.
    expect(ask).toHaveLength(1);
    expect(ask[0].body).toEqual({ question: CLOSING, conversation_id: null });
    expect(JSON.stringify(ask[0].body)).not.toMatch(/token/i);
  });

  it("keeps the SQL and rows behind Show data sources", async () => {
    renderAt("/comparison");
    const panel = await screen.findByTestId("ask-panel");
    await userEvent.click((await within(panel).findAllByTestId("ask-suggestion"))[0]);
    await within(panel).findByTestId("ask-answer");
    expect(within(panel).queryByTestId("ask-sql")).toBeNull();
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    const sql = await within(panel).findByTestId("ask-sql");
    expect(sql).toHaveTextContent("fraud_ops.t4_source_matrix");
    expect(sql).toHaveTextContent("plant = 'none'");
    const rows = within(within(sql).getByTestId("ask-rows")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(recorded.queries[0].rows.length);
    expect(rows[0]).toHaveTextContent(recorded.queries[0].rows[0].join(""));
  });

  it("a typed question the mock has no record for shows the mock note and no numbers", async () => {
    renderAt("/comparison");
    const panel = await screen.findByTestId("ask-panel");
    await userEvent.type(within(panel).getByTestId("ask-input"), "What is the weather?");
    await userEvent.click(within(panel).getByTestId("ask-send"));
    const answer = await within(panel).findByTestId("ask-answer");
    expect(answer.querySelector(".ffd-ask-text")!.textContent).not.toMatch(/\d/);
  });

  it("a Genie error is a plain error state", async () => {
    installApi({ "POST /api/genie/ask": { status: 502, body: { error: "genie_error" } } });
    renderAt("/comparison");
    const panel = await screen.findByTestId("ask-panel");
    await userEvent.click((await within(panel).findAllByTestId("ask-suggestion"))[0]);
    const err = await within(panel).findByTestId("ask-error");
    expect(err).toHaveAttribute("role", "alert");
    expect(err).toHaveTextContent(ASK_ERROR);
    expect(within(panel).queryByTestId("ask-answer")).toBeNull();
    await waitFor(() => expect(within(panel).getAllByTestId("ask-suggestion")[0]).not.toBeDisabled());
  });
});
