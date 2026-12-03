import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { DISCLAIMER, NO_FRAUD_IN_WINDOW, matrixCatchText, pct, sentence } from "@/lib/contract";
import type { CohortOut, SourceMatrixOut } from "@/lib/api";
import { ROUTE_BY_SEGMENT } from "@/routes/comparison";
import { SNAP, installApi, renderAt } from "./harness";

const comparison = SNAP["GET /api/comparison"].body as { hero_segments: string[] };
const matrix = SNAP["GET /api/source-matrix"].body as SourceMatrixOut;
const matrixSegments = [...new Set(matrix.rows.map((r) => r.segment_code))];

describe("comparison view", () => {
  beforeEach(() => {
    installApi();
  });

  it("highlights the hero cohort and lists every segment", async () => {
    renderAt("/comparison");
    const cohort = await screen.findByTestId("hero-cohort");
    // Segment codes sit behind "Show data sources"; the cohort is named in desk words.
    expect(cohort).toHaveTextContent("5+ year cardholders on cross-border travel");
    expect(comparison.hero_segments).toEqual(["T3PXTRV", "T3OXTRV", "T3MXTRV"]);
    const rows = within(screen.getByTestId("comparison-table")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(matrixSegments.length);
    const n = comparison.hero_segments.length;
    expect(rows.slice(0, n).every((r) => r.hasAttribute("data-hero"))).toBe(true);
    expect(rows[n].hasAttribute("data-hero")).toBe(false);
    expect(screen.getByTestId("disclaimer")).toHaveTextContent(DISCLAIMER);
  });

  it("prints the cohort tiles from the server's pooled record", async () => {
    const cohort = SNAP["GET /api/comparison/cohort"].body as CohortOut;
    const tile = (t: CohortOut["sources"][number], fdr: number, fc: number) => ({ ...t, false_decline_rate: fdr, fraud_catch: fc });
    // Live-shaped: rates that the comparison rows would not pool to, so a browser recomputation would show.
    installApi({ "GET /api/comparison/cohort": { status: 200, body: { ...cohort, source: "fraud_ops.t4_source_matrix",
      sources: cohort.sources.map((t, i) => tile(t, 0.1111 * (i + 1), 0.5 + 0.1 * i)) } } });
    renderAt("/comparison");
    const box = await screen.findByTestId("hero-cohort");
    const tiles = box.querySelectorAll(".ffd-tile");
    expect([...tiles].map((t) => t.getAttribute("data-source"))).toEqual(cohort.sources.map((t) => t.score_source));
    expect(tiles[0]).toHaveTextContent("11.1%");
    expect(tiles[0]).toHaveTextContent("catching 50.0% of fraud");
    expect(tiles[3]).toHaveTextContent("44.4%");
  });

  it("states one basis for the tiles and the matrix, from the records (GAPS P0-2)", async () => {
    const cohort = SNAP["GET /api/comparison/cohort"].body as CohortOut;
    const matrix = SNAP["GET /api/source-matrix"].body as SourceMatrixOut;
    renderAt("/comparison");
    // The basis sentence sits behind Show data sources (density pass 10/27); the cohort label and matrix line show by default.
    await userEvent.click(await screen.findByTestId("reveal-toggle"));
    const basis = await screen.findByTestId("comparison-basis");
    expect(basis).toHaveTextContent(`Each source at ${pct(cohort.matrix_catch, 0)} fraud catch on validation, segment by segment`);
    expect(basis).toHaveTextContent("The tiles are the hero segments' rows of the table below, summed.");
    // Same T4 run and catch as the matrix, so the tiles cannot be on a different operating point.
    expect(cohort.t4_run_id).toBe(matrix.t4_run_id);
    expect(cohort.matrix_catch).toBe(matrix.matrix_catch);
    expect(screen.queryByText(/routing version 1 for the network score/)).toBeNull();
  });

  it("names the tiles' basis in the tiles' own label, and the intro claims only rates (GAPS 2026-10-24 P1-3)", async () => {
    const cohort = SNAP["GET /api/comparison/cohort"].body as CohortOut;
    renderAt("/comparison");
    const label = await screen.findByTestId("cohort-basis");
    expect(label).toHaveTextContent(`each source alone at ${pct(cohort.matrix_catch, 0)} fraud catch on validation, measured on ${cohort.window}`);
    expect(screen.getByTestId("hero-cohort")).toContainElement(label);
    // Rev 3 §4: the intro names both bases it shows, never "one basis". The intro's second sentence is behind Show data sources.
    expect(screen.queryByText(/The headline is the three routing segments over the last 15 days; the tiles and the table hold each source alone/)).toBeNull();
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    expect(screen.getByText(/The headline is the three routing segments over the last 15 days; the tiles and the table hold each source alone/)).toBeInTheDocument();
    expect(screen.queryByText(/one basis/)).toBeNull();
    expect(screen.queryByText(/Every figure on this screen/)).toBeNull();
  });

  it("marks the winner with a chip and names each segment's live routing version (GAPS P2-17)", async () => {
    type Routing = { routing_version: string; rows: { segment_code: string; deciding_source: string; version_number: string }[] };
    const routing = SNAP["GET /api/routing"].body as Routing;
    const hero = (SNAP["GET /api/source-matrix"].body as SourceMatrixOut).hero_segments;
    // Two hero segments approved onto version 2, the rest still on version 1.
    const rows = routing.rows.map((r) => (hero.slice(0, 2).includes(r.segment_code) ? { ...r, deciding_source: "issuer_inhouse", version_number: "2" } : r));
    installApi({ "GET /api/routing": { status: 200, body: { ...routing, routing_version: "2", rows } } });
    renderAt("/comparison");
    const table = await screen.findByTestId("comparison-table");
    const versions = [...table.querySelectorAll("[data-testid=live-routing]")].map((td) => td.getAttribute("data-version"));
    expect(versions.slice(0, 3)).toEqual(["2", "2", "1"]);
    expect(table.querySelector("[data-testid=live-routing]")).toHaveTextContent("Issuer model, v2");
    for (const td of table.querySelectorAll("td[data-winner]")) expect(td.querySelector(".ffd-win")).not.toBeNull();
    expect(screen.queryByText(/routing version 1 for the network score/)).toBeNull();
    const css = readFileSync(resolve(__dirname, "../styles/globals.css"), "utf8");
    const rule = css.split("\n").find((l) => l.startsWith(".ffd-compare td[data-winner]")) ?? "";
    expect(rule).not.toContain("box-shadow");
  });

  it("primary action opens the agent's proposal", async () => {
    const { router } = renderAt("/comparison");
    const primary = await screen.findByTestId("comparison-primary");
    expect(primary).toHaveClass("dc-btn-primary");
    await userEvent.click(primary);
    await waitFor(() => expect(router.state.location.pathname).toBe("/proposals"));
  });

  it("marks the T4 winner per segment and says no single source wins", async () => {
    renderAt("/comparison");
    const table = await screen.findByTestId("comparison-table");
    expect(screen.getByTestId("route-by-segment")).toHaveTextContent(ROUTE_BY_SEGMENT);
    expect(screen.getByTestId("matrix-mock")).toHaveTextContent("mock numbers");
    const rows = within(table).getAllByRole("row").slice(1);
    // Every marked cell is a row the T4 job flagged is_lowest_fdr, and nothing else is marked.
    rows.forEach((tr, i) => {
      const seg = matrixSegments[i];
      const flagged = matrix.rows.filter((r) => r.segment_code === seg && r.is_lowest_fdr).map((r) => r.source);
      const marked = [...tr.querySelectorAll("td[data-winner]")].map((td) => td.getAttribute("data-source"));
      expect(marked).toEqual(flagged);
    });
    // The hero segments are won by the issuer model in the fixture, as on the gate 1 run.
    for (const tr of rows.slice(0, 2)) {
      expect([...tr.querySelectorAll("td[data-winner]")].map((td) => td.getAttribute("data-source"))).toEqual(["issuer_inhouse"]);
    }
    // Fraud catch view: same cells, the matrix catch values.
    await userEvent.click(screen.getByRole("button", { name: "Fraud catch" }));
    const first = matrix.rows.find((r) => r.segment_code === matrixSegments[0] && r.source === "plaid")!;
    expect(within(table).getAllByRole("row")[1].querySelector('td[data-source="plaid"]')).toHaveTextContent(
      `${(first.catch! * 100).toFixed(1)}%`);
  });

  it("live-shaped matrix with one winner everywhere: no claim, no mock tag", async () => {
    const live: SourceMatrixOut = {
      ...matrix,
      source: "fraud_ops.t4_source_matrix",
      t4_run_id: "t4-run-7",
      rows: matrix.rows.map((r) => ({ ...r, is_lowest_fdr: r.source === "issuer_inhouse" })),
    };
    installApi({ "GET /api/source-matrix": { status: 200, body: live } });
    renderAt("/comparison");
    const table = await screen.findByTestId("comparison-table");
    expect(table).toHaveAttribute("data-run", "t4-run-7");
    // The marks follow the payload's flags even where another source shows the lower rate.
    const marked = [...table.querySelectorAll("td[data-winner]")].map((td) => td.getAttribute("data-source"));
    expect(marked).toHaveLength(matrixSegments.length);
    expect(new Set(marked)).toEqual(new Set(["issuer_inhouse"]));
    expect(screen.queryByTestId("route-by-segment")).toBeNull();
    expect(screen.queryByTestId("matrix-mock")).toBeNull();
  });

  it("keeps the mock numbers chip on one line at the end of the method sentence", async () => {
    renderAt("/comparison");
    const chip = await screen.findByTestId("matrix-mock");
    // The pill holds the words only; the space before it sits in the sentence.
    expect(chip.textContent).toBe("mock numbers");
    const sentence = chip.parentElement as HTMLElement;
    expect(sentence.lastElementChild).toBe(chip);
    expect(sentence.textContent?.endsWith(" mock numbers")).toBe(true);
    const css = readFileSync(resolve(__dirname, "../styles/globals.css"), "utf8");
    const rule = css.split("\n").find((l) => l.startsWith(".ffd-mode {")) ?? "";
    expect(rule).toContain("white-space: nowrap");
  });
  it("labels the matrix rule from its record: each source at the matrix catch on validation", async () => {
    renderAt("/comparison");
    const line = await screen.findByTestId("matrix-catch");
    expect(matrix.matrix_catch).toBe(0.8);
    expect(line).toHaveTextContent(sentence(matrixCatchText(matrix.matrix_catch)));
    expect(line.textContent?.toLowerCase()).toBe("each source at 80% fraud catch on validation");
  });

  it("shows 'no fraud in window' where a catch is undefined, never 0% or n/a", async () => {
    const cohort = SNAP["GET /api/comparison/cohort"].body as CohortOut;
    const [first, ...rest] = cohort.sources;
    const seg = matrix.rows[0].segment_code;
    const rows = matrix.rows.map((r) => (r.segment_code === seg && r.source === "plaid" ? { ...r, n_fraud: 0, catch: null } : r));
    installApi({
      "GET /api/comparison/cohort": { status: 200, body: { ...cohort, sources: [{ ...first, n_fraud: 0, declined_fraud: 0, fraud_catch: null }, ...rest] } },
      "GET /api/source-matrix": { status: 200, body: { ...matrix, rows } },
    });
    renderAt("/comparison");
    const tile = (await screen.findByTestId("hero-cohort")).querySelector(`[data-source="${first.score_source}"]`) as HTMLElement;
    expect(tile).toHaveTextContent(`false declines, ${NO_FRAUD_IN_WINDOW}`);
    expect(tile).not.toHaveTextContent("catching");
    await userEvent.click(screen.getByRole("button", { name: "Fraud catch" }));
    const row = within(screen.getByTestId("comparison-table")).getAllByRole("row")[1];
    expect(row.querySelector('[data-source="plaid"]')).toHaveTextContent(NO_FRAUD_IN_WINDOW);
  });
});

describe("the headline leads with the PRD population; T4 is the gate (Demo PRD Rev 3 §4)", () => {
  const POP = { t4_run_id: "t4-live-test", source: "fraud_ops.t4_offline_result", window: "the last 15 days",
    segment_codes: ["T3PXTRV", "T3OXTRV", "T3MXTRV"], rows: [], n_good: 33669, n_fraud: 800,
    fdr_baseline: 0.12171, fdr_inhouse: 0.05931, relative_reduction: 0.51270, catch_baseline: 0.83375, catch_inhouse: 0.85875,
    t_star: 696.68 };
  const T4 = { run_id: "t4-live-test", run_ts: "2026-10-22T12:00:00Z", source: "fraud_ops.gate_run",
    false_decline_baseline: 0.1277, false_decline_inhouse: 0.0731, relative_reduction: 0.4270,
    catch_baseline: 0.8316, catch_inhouse: 0.8634 };

  it("prints the routing-segment population first, with the server's own 'fewer' figure", async () => {
    installApi({ "GET /api/cases/T3PXTRV": { status: 200, body: POP }, "GET /api/comparison/t4": { status: 200, body: T4 } });
    renderAt("/comparison");
    const line = await screen.findByTestId("t4-headline");
    expect(line).toHaveTextContent("Three routing segments, the last 15 days");
    expect(line).toHaveTextContent("12.2% to 5.9%");
    expect(line).toHaveTextContent("51% fewer");
    expect(line).toHaveTextContent("fraud catch 83.4% to 85.9%");
    expect(line).not.toHaveTextContent("12.8%");
    expect(screen.queryByTestId("t4-gate")).toBeNull();  // the gate is a data-source detail
  });

  it("shows the T4 gate cohort and both run ids only with Show data sources", async () => {
    installApi({ "GET /api/cases/T3PXTRV": { status: 200, body: POP }, "GET /api/comparison/t4": { status: 200, body: T4 } });
    renderAt("/comparison");
    const line = await screen.findByTestId("t4-headline");
    expect(line).not.toHaveTextContent("t4-live-test");
    await userEvent.click(screen.getByText("Show data sources", { selector: "button" }));
    expect(await within(line).findByText(/fraud_ops\.t4_offline_result/)).toBeInTheDocument();
    const gate = await screen.findByTestId("t4-gate");
    expect(gate).toHaveTextContent("12.8% to 7.3%, 42.7% fewer");
    expect(gate).toHaveTextContent("fraud catch 83.2% to 86.3%");
  });
});

/** Holds one GET until the test releases it, so the pending state can be seen. */
function holdPath(path: string) {
  const inner = globalThis.fetch as unknown as (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    if (new URL(String(input), "http://localhost").pathname === path) return new Promise<Response>(() => {});
    return inner(input, init);
  }));
}

describe("the T4 headline's three states (review finding 5)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("pending: a two-line skeleton holds the place", async () => {
    installApi();
    holdPath("/api/cases/T3PXTRV");
    renderAt("/comparison");
    expect(await screen.findByTestId("t4-skeleton")).toBeInTheDocument();
    expect(screen.queryByTestId("t4-unavailable")).toBeNull();
  });

  it("not connected (404): no skeleton and no headline, and the rest of the page still loads", async () => {
    installApi({ "GET /api/cases/T3PXTRV": { status: 404, body: { error: "not_found" } } });
    renderAt("/comparison");
    await screen.findByTestId("comparison-table");
    expect(screen.queryByTestId("t4-skeleton")).toBeNull();
    expect(screen.queryByTestId("t4-headline")).toBeNull();
    expect(screen.queryByTestId("t4-unavailable")).toBeNull();
  });

  it("errored (500): one neutral line in place of the skeleton", async () => {
    installApi({ "GET /api/cases/T3PXTRV": { status: 500, body: { error: "internal_error" } } });
    renderAt("/comparison");
    expect(await screen.findByTestId("t4-unavailable")).toHaveTextContent("The routing headline is unavailable.");
    expect(screen.queryByTestId("t4-skeleton")).toBeNull();
  });
});
