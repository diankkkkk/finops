// The cold-start status in the top bar and the page bar's progress (plan decision 19). Shown only on a cold start, only after
// the page has waited two seconds, advanced by the server's stages, failed at the 30 s limit with Retry, gone when done.
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SNAP, renderAt } from "./harness";

type Wake = { started_at: string | null; cold: boolean; stages: { key: string; state: string; ms: number | null }[] };
const wake = (cold: boolean, compute: string, data: string, desk = "active"): Wake => ({
  started_at: "2026-11-06T14:00:00Z",
  cold,
  stages: [{ key: "compute", state: compute, ms: null }, { key: "data", state: data, ms: null }, { key: "desk", state: desk, ms: null }],
});

/** One scripted server: GET /api/warm answers `status`, POST counts the wakes, the feed holds unless `feedAnswers`. */
function scripted(feedAnswers: boolean) {
  const s = { status: wake(false, "done", "done"), posts: 0, gets: 0 };
  const answer = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    if (url.pathname === "/api/warm" && method === "POST") { s.posts += 1; return answer(s.status, 202); }
    if (url.pathname === "/api/warm") { s.gets += 1; return answer(s.status); }
    const snap = SNAP[`GET ${url.pathname}`];
    if (snap && (feedAnswers || url.pathname === "/api/me")) return answer(snap.body, snap.status);
    if (url.pathname === "/api/me") return answer((SNAP["GET /api/me"]).body);
    if (feedAnswers) return answer({ error: "not_found" }, 404); // settles: an error is not waiting
    return new Promise<Response>(() => {}); // held: the page waits
  }));
  return s;
}

beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: true }); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

async function advance(ms: number) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
}

describe("the cold-start status", () => {
  it("is hidden on a warm load, even after the page has waited", async () => {
    const s = scripted(false);
    s.status = wake(false, "active", "pending");
    renderAt("/");
    await advance(4000);
    expect(screen.queryByText("Starting compute")).toBeNull();
    expect(document.querySelector(".dc-staged")).toBeNull();
  });

  it("is hidden before the page has waited two seconds, even on a cold start", async () => {
    const s = scripted(false);
    s.status = wake(true, "active", "pending");
    renderAt("/");
    await advance(1500);
    expect(screen.queryByText("Starting compute")).toBeNull();
  });

  it("shows after two seconds on a cold start, and advances as the server's stages complete", async () => {
    const s = scripted(false);
    s.status = wake(true, "active", "pending");
    renderAt("/");
    await advance(2600);
    await waitFor(() => expect(screen.getAllByText("Starting compute").length).toBeGreaterThan(0));
    s.status = wake(true, "done", "active");
    await advance(1000);
    await waitFor(() => expect(screen.getAllByText("Connecting data").length).toBeGreaterThan(0));
    expect(document.querySelector(".dc-staged-tick[data-state='done']")).not.toBeNull();
  });

  it("is fed by the page bar: a determinate bar shows the completed stages while the status shows", async () => {
    const s = scripted(false);
    s.status = wake(true, "done", "active");
    renderAt("/");
    await advance(2600);
    await waitFor(() => expect(screen.getAllByText("Connecting data").length).toBeGreaterThan(0));
    const bar = await waitFor(() => {
      const el = document.querySelector(".dc-pagebar-determinate .dc-pagebar-fill") as HTMLElement | null;
      expect(el).not.toBeNull();
      return el as HTMLElement;
    });
    expect(bar.style.width).toBe(`${(1 / 3) * 100}%`);
  });

  it("at the 30 s limit the open stage fails: the kit's text and a Retry that wakes again", async () => {
    const s = scripted(false);
    s.status = wake(true, "active", "pending");
    renderAt("/");
    await advance(2600);
    await waitFor(() => expect(screen.getAllByText("Starting compute").length).toBeGreaterThan(0));
    // the 30 s clock runs from mount: 2.6 s so far, so 27 s more is still inside the limit
    await advance(27_000);
    expect(screen.queryByText("Couldn't reach the data.")).toBeNull();
    await advance(1_500);
    const failed = await waitFor(() => screen.getAllByText("Couldn't reach the data.")[0]);
    const staged = failed.closest(".dc-staged") as HTMLElement;
    const before = s.posts;
    fireEvent.click(within(staged).getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(s.posts).toBe(before + 1));
  });

  it("a first load that errors on a cold start shows the failure text and Retry, after the two seconds", async () => {
    const s = scripted(true);
    s.status = wake(true, "active", "pending");
    const answer = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/warm" && (init?.method ?? "GET").toUpperCase() === "POST") return answer(s.status, 202);
      if (url.pathname === "/api/warm") return answer(s.status);
      if (url.pathname === "/api/me") return answer(SNAP["GET /api/me"].body);
      return answer({ detail: "boom" }, 500); // the page's first reads fail: nothing waits, something errored
    }));
    renderAt("/");
    await advance(1500);
    expect(screen.queryByText("Couldn't reach the data.")).toBeNull(); // still inside the two seconds
    await advance(1500);
    const failed = await waitFor(() => screen.getAllByText("Couldn't reach the data.")[0]);
    expect(within(failed.closest(".dc-staged") as HTMLElement).getByRole("button", { name: "Retry" })).toBeTruthy();
  });

  it("is gone once every stage is done (the page's first data lands and the wake finished)", async () => {
    const s = scripted(true);
    s.status = wake(true, "done", "done", "active");
    renderAt("/");
    await advance(2600);
    await advance(2000);
    await waitFor(() => expect(document.querySelector(".dc-staged")).toBeNull(), { timeout: 4000 });
  });
});
