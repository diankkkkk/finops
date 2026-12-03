// The wake's progress hook (lib/wake.ts, plan decision 19): polled every 500 ms only while a stage is open, stopped when
// every stage is done or failed, timed out at 30 s, and retry() wakes again and refetches. Fake timers throughout.
import { act, renderHook } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useWakeStatus, type WakeStatus } from "@/lib/wake";

const stat = (states: [string, string, number?][], cold = false): WakeStatus => ({
  started_at: "2026-11-06T14:00:00Z",
  cold,
  stages: states.map(([key, state, ms]) => ({ key, state, ms: ms ?? null })) as WakeStatus["stages"],
});
const ALL_DONE = stat([["compute", "done", 900], ["data", "done", 120], ["desk", "active"]]);
const OPEN = stat([["compute", "active"], ["data", "active"], ["desk", "active"]], true);

/** Answers GET /api/warm from `reads` in order (the last one repeats) and counts the wake POSTs. */
function stubWake(reads: WakeStatus[]) {
  const counts = { gets: 0, posts: 0, lastPostUrl: "" };
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.startsWith("/api/warm") && (init?.method ?? "GET") === "POST") {
      counts.posts += 1;
      counts.lastPostUrl = url;
      return new Response(JSON.stringify(OPEN), { status: 202, headers: { "Content-Type": "application/json" } });
    }
    const i = Math.min(counts.gets, reads.length - 1);
    counts.gets += 1;
    return new Response(JSON.stringify(reads[i]), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return counts;
}

function mount(deskLanded = false) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: React.ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  const hook = renderHook(() => useWakeStatus(deskLanded), { wrapper });
  return { ...hook, client };
}

beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: false }); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("the wake's progress hook", () => {
  it("polls every 500 ms while compute or data is open, and stops once they are done and the page has landed", async () => {
    const counts = stubWake([OPEN, OPEN, ALL_DONE]);
    const { result } = mount(true);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(counts.gets).toBe(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(500); });
    expect(counts.gets).toBe(2);
    await act(async () => { await vi.advanceTimersByTimeAsync(500); });
    expect(counts.gets).toBe(3);
    for (let i = 0; i < 10 && result.current.stages[0]?.state !== "done"; i++) {
      await act(async () => { await vi.advanceTimersByTimeAsync(10); });
    }
    expect(result.current.stages.map((s) => s.state)).toEqual(["done", "done", "done"]);
    await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
    expect(counts.gets).toBe(3);
  });

  it("a desk still open at 30 s (the page never landed) times out like any stage", async () => {
    stubWake([ALL_DONE]);
    const { result } = mount(false);
    await act(async () => { await vi.advanceTimersByTimeAsync(30_500); });
    expect(result.current.timedOut).toBe(true);
  });

  it("reports cold from the server, and nothing is timed out before 30 s", async () => {
    stubWake([OPEN]);
    const { result } = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(result.current.cold).toBe(true);
    expect(result.current.timedOut).toBe(false);
  });

  it("times out at 30 s while a stage is still open, then stops polling", async () => {
    const counts = stubWake([OPEN]);
    const { result } = mount();
    await act(async () => { await vi.advanceTimersByTimeAsync(29_000); });
    expect(result.current.timedOut).toBe(false);
    await act(async () => { await vi.advanceTimersByTimeAsync(1_500); });
    expect(result.current.timedOut).toBe(true);
    const at = counts.gets;
    await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
    expect(counts.gets).toBe(at);
  });

  it("is not timed out when every stage finished before 30 s", async () => {
    stubWake([ALL_DONE]);
    const { result } = mount(true);
    await act(async () => { await vi.advanceTimersByTimeAsync(40_000); });
    expect(result.current.timedOut).toBe(false);
  });

  it("retry wakes again, restarts the clock and polling, and refetches the page's queries", async () => {
    const counts = stubWake([OPEN]);
    const { result, client } = mount();
    const invalidate = vi.spyOn(client, "invalidateQueries");
    await act(async () => { await vi.advanceTimersByTimeAsync(30_500); });
    expect(result.current.timedOut).toBe(true);
    await act(async () => { await result.current.retry(); });
    expect(counts.posts).toBe(1);
    expect(counts.lastPostUrl).toBe("/api/warm?force=true"); // an explicit retry bypasses the server's window
    expect(invalidate).toHaveBeenCalled();
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(result.current.timedOut).toBe(false);
    const before = counts.gets;
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(counts.gets).toBeGreaterThan(before); // polling again
  });
});
