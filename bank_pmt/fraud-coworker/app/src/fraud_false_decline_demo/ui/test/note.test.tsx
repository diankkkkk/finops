import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { SYNTHETIC_NOTE } from "@/components/fraud/ask";
import { NOTE_ERROR, NOTE_FALLBACK } from "@/components/fraud/note";
import type { CaseNoteOut } from "@/lib/api";
import { HERO_ID, SNAP, installApi, renderAt } from "./harness";

const recorded = SNAP["GET /api/auth/hero/note"].body as CaseNoteOut;
const KEY = `GET /api/auth/${HERO_ID}/note`;

async function openNote() {
  renderAt(`/auth/${HERO_ID}`);
  const panel = await screen.findByTestId("note-panel");
  await userEvent.click(within(panel).getByTestId("note-ask"));
  return panel;
}

describe("Explain this decline (G2)", () => {
  it("asks only on click, then shows the recorded note labeled mock", async () => {
    const api = installApi();
    renderAt(`/auth/${HERO_ID}`);
    const panel = await screen.findByTestId("note-panel");
    expect(panel).toHaveTextContent("Explain this decline");
    expect(api.calls.some((c) => c.path.endsWith("/note"))).toBe(false);
    await userEvent.click(within(panel).getByTestId("note-ask"));
    const note = await within(panel).findByTestId("note");
    expect(within(note).getByTestId("note-text")).toHaveTextContent(recorded.text);
    expect(within(note).getByTestId("note-mock")).toHaveTextContent("mock numbers");
    expect(note).toHaveTextContent(SYNTHETIC_NOTE);
    expect(within(note).queryByTestId("note-fallback")).toBeNull();
    expect(api.calls.filter((c) => c.path === `/api/auth/${HERO_ID}/note`)).toHaveLength(1);
  });

  it("keeps each number's response field behind Show data sources", async () => {
    installApi();
    const panel = await openNote();
    await within(panel).findByTestId("note");
    expect(within(panel).queryByTestId("note-cites")).toBeNull();
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    const rows = within(await within(panel).findByTestId("note-cites")).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual(recorded.citations.map((c) => `${c.number}${c.field}`));
  });

  it("a rejected note shows the response-only text, why, and the numbers it named", async () => {
    const rejected: CaseNoteOut = {
      ...recorded, source: "response only", fallback_reason: "rejected", rejected_numbers: ["81"],
      text: "Declined on the network score plus static rules.",
    };
    installApi({ [KEY]: { status: 200, body: rejected } });
    const panel = await openNote();
    const note = await within(panel).findByTestId("note");
    expect(within(note).getByTestId("note-fallback")).toHaveTextContent(NOTE_FALLBACK.rejected);
    expect(within(note).getByTestId("note-text")).toHaveTextContent(rejected.text);
    expect(within(note).queryByTestId("note-mock")).toBeNull();
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    expect(await within(note).findByTestId("note-rejected")).toHaveTextContent("81");
  });

  it("a spent model budget says so in plain words (G9)", async () => {
    const spent: CaseNoteOut = {
      ...recorded, source: "response only", fallback_reason: "budget_spent", rejected_numbers: [], citations: [],
      text: "Declined on the network score plus static rules.",
    };
    installApi({ [KEY]: { status: 200, body: spent } });
    const panel = await openNote();
    const note = await within(panel).findByTestId("note");
    expect(within(note).getByTestId("note-fallback")).toHaveTextContent(
      "Your model budget is spent, so no note was drafted. Showing the response only.");
    expect(within(note).getByTestId("note-text")).toHaveTextContent(spent.text);
    expect(NOTE_FALLBACK.budget_spent).not.toContain(String.fromCharCode(0x2014));
  });

  it("a failed request shows a plain error", async () => {
    installApi({ [KEY]: { status: 500, body: { error: "internal" } } });
    const panel = await openNote();
    expect(await within(panel).findByTestId("note-error")).toHaveTextContent(NOTE_ERROR);
  });
});
