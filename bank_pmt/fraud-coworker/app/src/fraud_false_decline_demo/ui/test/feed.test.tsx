import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { presenceLabel } from "@/components/fraud/parts";
import { DISCLAIMER, INTERCHANGE_NOTE, SOURCE_LABEL, segmentShort, timeOf } from "@/lib/contract";
import { HERO_ID, SNAP, installApi, renderAt } from "./harness";

const heroCode = (SNAP["GET /api/auth/hero"].body as { response: { segment_code: string } }).response.segment_code;

describe("authorization feed", () => {
  let api: ReturnType<typeof installApi>;
  beforeEach(() => {
    api = installApi();
  });

  it("starts the feed with its one primary action", async () => {
    renderAt("/");
    const primary = await screen.findByTestId("feed-primary");
    await waitFor(() => expect(primary).toBeEnabled());
    expect(primary).toHaveTextContent("Start the feed");
    expect(primary).toHaveClass("dc-btn", "dc-btn-primary");

    await userEvent.click(primary);
    expect(api.calls.some((c) => c.method === "POST" && c.path === "/api/feed/start")).toBe(true);
    await waitFor(() => expect(screen.getByTestId("feed-primary")).toHaveTextContent("Pause the feed"));
  });

  it("flags the declined good customer only when ground truth is shown", async () => {
    renderAt("/");
    const row = await screen.findByTestId(`feed-row-${HERO_ID}`);
    expect(row).not.toHaveAttribute("data-flag");
    expect(within(row).queryByText("Good customer, declined")).toBeNull();

    await userEvent.click(screen.getByTestId("truth-toggle"));
    expect(row).toHaveAttribute("data-flag", "check");
    expect(within(row).getByText("Good customer, declined")).toBeInTheDocument();
    // The flag is the screen's one amber moment: exactly one flagged row.
    expect(document.querySelectorAll('[data-flag="check"]')).toHaveLength(1);
  });

  it("names a segment with the same words in the feed and the detail", async () => {
    const { unmount } = renderAt("/");
    const row = await screen.findByTestId(`feed-row-${HERO_ID}`);
    const cell = within(row).getByTitle(heroCode);
    expect(cell).toHaveTextContent(segmentShort(heroCode));
    const words = segmentShort(heroCode).split(" · ");
    expect(words[0]).toBe("5+ years");
    unmount();

    renderAt(`/auth/${HERO_ID}`);
    // The screen's own copy, not the agent dock beside it (gate 3: every screen sits in the coworker shell).
    const head = await within(await screen.findByRole("main")).findByText(/with the issuer/);
    for (const w of words) expect(head.textContent?.toLowerCase()).toContain(w.toLowerCase());
    expect(document.body.textContent).not.toMatch(/\b5y\+|<1y|1-5y/);
  });

  it("keeps the beat 1 row findable with ground truth off, in navy, and spends amber once with it on", async () => {
    renderAt("/");
    const row = await screen.findByTestId(`feed-row-${HERO_ID}`);
    expect(document.querySelectorAll('[data-cohort="declined"]')).toHaveLength(1);
    expect(row).toHaveAttribute("data-cohort", "declined");
    expect(document.querySelectorAll("[data-flag]")).toHaveLength(0);
    const css = readFileSync(resolve(__dirname, "../styles/globals.css"), "utf8");
    const rule = css.split("\n").find((l) => l.includes('[data-cohort="declined"]')) ?? "";
    expect(rule).toContain("--dc-navy");
    expect(rule).not.toContain("amber");

    await userEvent.click(screen.getByTestId("truth-toggle"));
    expect(document.querySelectorAll('[data-flag="check"]')).toHaveLength(1);
  });

  it("names who decided with its routing version", async () => {
    renderAt("/");
    const row = await screen.findByTestId(`feed-row-${HERO_ID}`);
    // The routing version is behind Show data sources (density pass 10/27); the decider shows by default.
    expect(row).toHaveTextContent(SOURCE_LABEL.network_di_rules);
    expect(row).not.toHaveTextContent("routing v1");
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    expect(row).toHaveTextContent(`${SOURCE_LABEL.network_di_rules}, routing v1`);
    expect(row.textContent).not.toMatch(/score v1/);
  });

  it("gives every presence dot a visible hover label in the coworker-ds pattern", async () => {
    renderAt("/");
    await screen.findByTestId("feed-primary");
    const pips = await waitFor(() => {
      const found = [...document.querySelectorAll<HTMLElement>(".ffd-idchip .dc-idchip-pip")];
      expect(found).toHaveLength(3);
      return found;
    });
    expect(pips.map((p) => p.dataset.label)).toEqual(["Fleet: present", "You: present", "Auditor: not present"]);
    expect(pips.map((p) => p.dataset.present === "true")).toEqual([true, true, false]);
    expect(presenceLabel("auditor", false)).toBe("Auditor: not present");
    const css = readFileSync(resolve(__dirname, "../styles/globals.css"), "utf8");
    expect(css).toMatch(/\.dc-idchip-pip\[data-label\]:hover::after\s*\{[^}]*content: attr\(data-label\)/);
  });

  it("prints the server's ground-truth line, fetched only while shown", async () => {
    api = installApi({
      "GET /api/feed/summary": { status: 200, body: { cursor: 40, in_view: 40, declined_good: 7, interchange_lost: 1234.5, interchange_rate: 0.02 } },
    });
    renderAt("/");
    await screen.findByTestId(`feed-row-${HERO_ID}`);
    expect(api.calls.some((c) => c.path === "/api/feed/summary")).toBe(false);
    await userEvent.click(screen.getByTestId("truth-toggle"));
    // Figures from the summary record, not counted from the rows in view (the fixture has one false decline).
    const line = screen.getByTestId("feed-summary-truth");
    await waitFor(() => expect(line).toHaveTextContent("7 good customers declined in view"));
    expect(line).toHaveTextContent("$1,234.50 of interchange lost");
    expect(line).toHaveTextContent(INTERCHANGE_NOTE);
  });

  it("dates each row by when it arrived, so newest first reads in order (GAPS P1-13)", async () => {
    type Item = { request: { authorization_id: number; request_timestamp: string }; context: Record<string, unknown> };
    const feed = SNAP["GET /api/feed"].body as { items: Item[] };
    // An inserted row keeps its original request time (hours older); its arrival time is the newest.
    const items = feed.items.slice(0, 3).map((a, i) => ({ ...a, context: { ...a.context, received_at: `2026-10-22T21:59:5${8 - i}Z` } }));
    items[0] = { ...items[0], request: { ...items[0].request, request_timestamp: "2026-09-28T10:35:00Z" } };
    installApi({ "GET /api/feed": { status: 200, body: { ...feed, items } } });
    renderAt("/");
    const first = await screen.findByTestId(`feed-row-${items[0].request.authorization_id}`);
    const cell = first.querySelector("td")!;
    expect(cell).toHaveTextContent(timeOf("2026-10-22T21:59:58Z"));
    expect(cell.getAttribute("title")).toBe(`Requested ${timeOf("2026-09-28T10:35:00Z")} UTC`);
    expect(screen.getByRole("columnheader", { name: "Received (UTC)" })).toBeInTheDocument();
  });

  it("keeps table headers on one line and shows the signed-in email in full (GAPS P2-19)", async () => {
    renderAt("/");
    await screen.findByTestId("feed-table");
    const css = readFileSync(resolve(__dirname, "../styles/globals.css"), "utf8");
    expect(css.split("\n").find((l) => l.startsWith(".ffd-table th {")) ?? "").toContain("white-space: nowrap");
    expect(css).toMatch(/\.ffd-idchip \.dc-idchip-name \{ max-width: 280px; \}/);
    const email = (SNAP["GET /api/me"].body as { email: string }).email;
    await waitFor(() => expect(document.querySelector(`.ffd-idchip[title="${email}"]`)).not.toBeNull());
  });

  it("says the scoring is live and the traffic replayed, with more declines than the test window (Rev 3 §8)", async () => {
    installApi();
    renderAt("/");
    expect(await screen.findByText(/Scored live on replayed traffic\./)).toBeInTheDocument();
    expect(screen.getByTestId("feed-basis")).toHaveTextContent(
      "Time-ordered replay with more declines than the test window. Rates use the full window.");
  });

  it("carries the disclaimer footer", async () => {
    renderAt("/");
    expect(await screen.findByTestId("disclaimer")).toHaveTextContent(DISCLAIMER);
  });
});
