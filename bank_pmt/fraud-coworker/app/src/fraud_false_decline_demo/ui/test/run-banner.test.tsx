// The run banner (review finding 7): a join's banner shows from the join lookup even when the run lookup errors, and runs-off
// pages send no /api/runs/join at all (the join lookup waits for /api/me's runs_on).
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RunChip } from "@/components/fraud/runs";
import { SNAP } from "./harness";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const JOINED = { state: "joined", run_name: "run-1711f4ac", hat: "viewer", expires_at: "2026-11-09T20:00:00Z" };

/** Answers by path: `mine` for /api/runs/mine (an error when it is an Error), `join` for /api/runs/join, runs_on from /api/me. */
function stub(runsOn: boolean, mine: unknown, join: unknown) {
  const paths: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const path = new URL(String(input), "http://localhost").pathname;
    paths.push(path);
    if (path === "/api/me") return json({ ...(SNAP["GET /api/me"].body as object), runs_on: runsOn });
    if (path === "/api/runs/mine") return mine instanceof Error ? json({ detail: "boom" }, 500) : json(mine);
    if (path === "/api/runs/join") return json(join);
    return json({ error: "not_found" }, 404);
  }));
  return paths;
}

function wrap(): React.FC<{ children: React.ReactNode }> {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

afterEach(() => { vi.unstubAllGlobals(); });

describe("the run banner", () => {
  it("shows a join's banner when the run lookup errors", async () => {
    stub(true, new Error("run lookup failed"), JOINED);
    render(<RunChip />, { wrapper: wrap() });
    await waitFor(() => expect(screen.getByTestId("run-chip")).toHaveTextContent("Viewer · run-1711f4ac · Ends"));
  });

  it("sends no /api/runs/join while runs are off", async () => {
    const paths = stub(false, "off", JOINED);
    render(<RunChip />, { wrapper: wrap() });
    await waitFor(() => expect(paths).toContain("/api/me"));
    await new Promise((r) => setTimeout(r, 30));
    expect(paths).not.toContain("/api/runs/join");
    expect(screen.queryByTestId("run-chip")).toBeNull();
  });
});
