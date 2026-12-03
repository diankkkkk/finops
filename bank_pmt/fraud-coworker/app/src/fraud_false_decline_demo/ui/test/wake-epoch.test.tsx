// The wake's epoch (review finding 4): the page follows the wake its own POST answered, and a GET snapshot from an older
// wake is never shown. A reload inside the server's window shows no cold status for a wake that is already done, and a
// real cold wake (the warehouse stopped) is polled and shown. Fake timers throughout.
import { act, renderHook } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useWakeStatus, type WakeStatus } from "@/lib/wake";
import { wakeOnArrival } from "@/lib/shell-api";

const snap = (epoch: number, cold: boolean, compute: string, data: string, desk = "active"): WakeStatus => ({
  epoch,
  started_at: "2026-11-08T13:00:00Z",
  cold,
  stages: [
    { key: "compute", state: compute, ms: compute === "done" ? 900 : null },
    { key: "data", state: data, ms: data === "done" ? 120 : null },
    { key: "desk", state: desk, ms: null },
  ] as WakeStatus["stages"],
});

/** Answers GET /api/warm from `reads` in order (the last one repeats), and the page's POST with `posted`. */
function stubReads(reads: WakeStatus[], posted?: WakeStatus) {
  const counts = { gets: 0, posts: 0 };
  vi.stubGlobal("fetch", vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
    if ((init?.method ?? "GET") === "POST") {
      counts.posts += 1;
      return new Response(JSON.stringify(posted), { status: 202, headers: { "Content-Type": "application/json" } });
    }
    const i = Math.min(counts.gets, reads.length - 1);
    counts.gets += 1;
    return new Response(JSON.stringify(reads[i]), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return counts;
}

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: React.ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  return renderHook(() => useWakeStatus(false), { wrapper });
}

/** Advances the clock, then lets the answers that came back land (a body read is not a fake timer). */
async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
    for (let i = 0; i < 20; i++) await vi.advanceTimersByTimeAsync(10);
  });
}

beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: false }); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("the wake's epoch", () => {
  it("a snapshot from an older wake than the one the page's POST answered is not shown", async () => {
    // The page's POST answers epoch 2 (a fresh wake); the GET races it and first answers the previous wake (epoch 1).
    const counts = stubReads([snap(1, true, "done", "done", "done"), snap(2, false, "active", "pending")], snap(2, false, "active", "pending"));
    wakeOnArrival();
    const { result } = mount();
    await tick(0);
    expect(result.current.cold).toBe(false);
    expect(result.current.stages.some((s) => s.state === "done")).toBe(false);
    await tick(500);
    expect(result.current.stages[0]?.state).toBe("active"); // the followed wake's own snapshot lands
    expect(counts.posts).toBe(1);
  });

  it("a reload inside the server's window shows no cold status for a wake that is already done", async () => {
    stubReads([snap(3, true, "done", "done")]);
    const { result } = mount();
    await tick(1000);
    expect(result.current.cold).toBe(false);
    expect(result.current.stages.map((s) => s.state)).toEqual(["done", "done", "active"]);
  });

  it("a real cold wake after the warehouse stopped is polled, and its cold status is shown", async () => {
    const counts = stubReads([snap(4, false, "active", "pending"), snap(4, true, "active", "pending"), snap(4, true, "done", "active")]);
    const { result } = mount();
    await tick(0);
    expect(result.current.cold).toBe(false);
    await tick(500);
    expect(result.current.cold).toBe(true);
    await tick(500);
    expect(result.current.stages.map((s) => s.state)).toEqual(["done", "active", "active"]);
    expect(counts.gets).toBeGreaterThanOrEqual(3);
  });
});
