// Skeleton shapes (certify 2, first load): the placeholders hold the space of the content they stand for, so the loaded
// page does not move. The feed's count placeholder stays inline, the feed reserves eight rows, and the comparison's
// skeleton is the summary card (four figure columns) with the table beneath it.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { describe, expect, it } from "vitest";

import { ComparisonSkeleton, FeedSkeleton } from "@/components/fraud/skeletons";
import { renderAt } from "./harness";

const CSS = readFileSync(resolve(__dirname, "../styles/globals.css"), "utf8");
const ROW_H = 38;

describe("comparison skeleton", () => {
  it("is one summary card with four figure columns, then the table skeleton", () => {
    const { container } = render(<ComparisonSkeleton />);
    const cards = container.querySelectorAll(".ffd-card");
    expect(cards.length).toBe(2);
    const summary = cards[0] as HTMLElement;
    expect(container.querySelector(".ffd-skel-tiles")).toBeNull();
    expect(summary.querySelectorAll(".ffd-skel-fig").length).toBe(4);
    // Four columns in one row, the same grid as the loaded tiles.
    expect(CSS).toMatch(/\.ffd-skel-fig-row\s*\{[^}]*grid-template-columns:\s*repeat\(4,/);
    // The table beneath: a header row and five body rows.
    const table = cards[1] as HTMLElement;
    expect(table.querySelectorAll(".ffd-skel-tr").length).toBe(6);
    expect(table.querySelector(".ffd-skel-th")).not.toBeNull();
  });
});

describe("feed skeleton", () => {
  it("reserves eight body rows", () => {
    const { container } = render(<FeedSkeleton />);
    expect(container.querySelectorAll(".ffd-skel-tr:not(.ffd-skel-th)").length).toBe(8);
  });

  it("the feed card's minimum height is eight rows while the feed loads", async () => {
    // Hold the feed read itself: the card shows the skeleton, and only the skeleton, while it waits.
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
    const { container } = renderAt("/");
    const card = await waitFor(() => {
      const el = container.querySelector(".ffd-feed") as HTMLElement | null;
      expect(el).not.toBeNull();
      return el as HTMLElement;
    });
    expect(card.style.minHeight).toBe(`${ROW_H * 8}px`);
  });

  it("the count placeholder sits inline in the summary line, not on a line of its own", async () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
    const { container } = renderAt("/");
    const slot = await waitFor(() => {
      const el = container.querySelector(".ffd-summary .ffd-inline-slot");
      expect(el).not.toBeNull();
      return el as HTMLElement;
    });
    // The kit's .dc-skel-box is display:block, so the inline class has to beat it on specificity: a .dc-root-scoped rule.
    expect(CSS).toMatch(/\.dc-root\s+\.dc-skel-box\.ffd-inline-slot\s*\{[^}]*display:\s*inline-block/);
    expect(slot.parentElement?.tagName).toBe("SPAN");
    expect(screen.getByText(/authorizations so far/)).toBeInTheDocument();
  });
});

describe("busy button", () => {
  it("the spinner clears its label on primary and secondary buttons too (the kit's busy rule widens only the tertiary)", () => {
    // Measured in the browser 2026-11-08: the spinner ends 1.7 px before "Approving..." at the kit's 16 px leading padding.
    expect(CSS).toMatch(/\.dc-root \.dc-btn-busy:not\(\.dc-btn-tertiary\)\s*\{[^}]*padding-left:\s*18px/);
  });
});
