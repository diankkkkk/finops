// First load: a route's reads start together, not in a chain (certify 2). Each reader is held open (its response is not
// released), so a chain can never get past its first link: every read the route needs must already have been issued
// while the first ones are still waiting. Pre-change, comparison and proposals issue one read at a time.
import { screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import { describe, expect, it } from "vitest";

import { HERO_ID, SNAP, installApi, renderAt } from "./harness";

type Recorded = { status: number; body: unknown };

/** Wraps the harness's fetch stub: the paths matched by `held` get a response only when released; the rest reach the stub. */
function holdReads(held: (path: string) => boolean) {
  const seen: string[] = [];
  const releases = new Map<string, (r: Response) => void>();
  const inner = globalThis.fetch as unknown as (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    seen.push(`${method} ${url.pathname}`);
    if (method === "GET" && held(url.pathname)) {
      return new Promise<Response>((resolve) => releases.set(url.pathname, resolve));
    }
    return inner(input, init);
  }));
  const release = (path: string, r: Recorded) => {
    const resolve = releases.get(path);
    if (!resolve) throw new Error(`no held read for ${path}`);
    resolve(new Response(JSON.stringify(r.body), { status: r.status, headers: { "Content-Type": "application/json" } }));
  };
  return { seen, release };
}

const HELD_COMPARISON = ["/api/comparison/cohort", "/api/source-matrix", "/api/routing", "/api/cases/T3PXTRV", "/api/comparison/t4"];
const HELD_PROPOSALS = ["/api/proposals", "/api/overrides", "/api/routing"];
const HERO_SEGMENT = (SNAP["GET /api/auth/hero"].body as { response: { segment_code: string } }).response.segment_code;

describe("first load: the route's reads start together", () => {
  it("comparison issues its cohort, source-matrix, routing and T4 reads before any of them returns", async () => {
    installApi();
    const { seen } = holdReads((p) => HELD_COMPARISON.includes(p));
    renderAt("/comparison");
    await waitFor(() => {
      for (const p of HELD_COMPARISON) expect(seen).toContain(`GET ${p}`);
    }, { timeout: 1000 });
  });

  it("the comparison's T4 headline is a two-line skeleton while its reads are held, not nothing", async () => {
    installApi();
    // Only the T4 reads are held: the tables and tiles load, and the headline waits on its own reads.
    holdReads((p) => p === "/api/cases/T3PXTRV" || p === "/api/comparison/t4");
    const { container } = renderAt("/comparison");
    const skel = await waitFor(() => {
      const el = container.querySelector("[data-testid='t4-skeleton']");
      expect(el).not.toBeNull();
      return el as HTMLElement;
    }, { timeout: 1000 });
    expect(skel.querySelectorAll(".dc-skel-box").length).toBe(2);
    expect(container.querySelector("[data-testid='t4-headline']")).toBeNull();
  });

  it("proposals issues the proposals, overrides and routing reads together, and shows Run now while the proposal waits", async () => {
    installApi();
    const { seen } = holdReads((p) => HELD_PROPOSALS.includes(p));
    renderAt("/proposals");
    await waitFor(() => {
      for (const p of HELD_PROPOSALS) expect(seen).toContain(`GET ${p}`);
    }, { timeout: 1000 });
    expect(await screen.findByTestId("run-now", {}, { timeout: 1000 })).toBeInTheDocument();
  });

  it("auth shows the authorization while its cases read is held, and the cases read starts as soon as the segment is known", async () => {
    installApi();
    const held = holdReads((p) => p === `/api/auth/${HERO_ID}` || p === `/api/cases/${HERO_SEGMENT}`);
    renderAt(`/auth/${HERO_ID}`);
    await waitFor(() => expect(held.seen).toContain(`GET /api/auth/${HERO_ID}`), { timeout: 1000 });
    expect(held.seen).not.toContain(`GET /api/cases/${HERO_SEGMENT}`);
    held.release(`/api/auth/${HERO_ID}`, SNAP["GET /api/auth/hero"] as Recorded);
    await waitFor(() => expect(held.seen).toContain(`GET /api/cases/${HERO_SEGMENT}`), { timeout: 1000 });
    expect(await screen.findByRole("heading", { name: `Authorization ${HERO_ID}` }, { timeout: 1000 })).toBeInTheDocument();
    expect(screen.getByTestId("case-card")).toBeInTheDocument();
  });
});
