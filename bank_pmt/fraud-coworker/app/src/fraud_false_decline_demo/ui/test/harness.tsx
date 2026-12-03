// Renders the real route tree against recorded mock-mode API responses.
// test/api-snapshot.json is written by scripts/dump_ui_snapshot.py from the FastAPI routes, so the
// screens are exercised on exactly the shapes the backend serves (the gate 1 Interface).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { routeTree } from "@/types/routeTree.gen";
import snapshot from "./api-snapshot.json";

type Recorded = { status: number; body: unknown };
const snap = snapshot as unknown as Record<string, Recorded> & { hero_authorization_id: number };

export const HERO_ID = snap.hero_authorization_id;
export const SNAP = snap;
export const CHAT_REFUSAL_Q = "Switch T3PXTRV to the Plaid score.";
// The served asset map on mock data: no workspace host, so no chip links (asset-links.test.tsx serves one for live chips).
export const ASSETS_MOCK: Recorded = {
  status: 200,
  body: { workspace_host: null, catalog: "fraud_test_catalog", scoring_endpoint: "fraud-demo-scoring", genie_space_id: "01genie", lakebase_project_id: "p-test", job_ids: {} },
};

/** The mock /api/me with per-presenter runs on (the server's setting, MeOut.runs_on): for the runs-on surfaces. */
export const RUNS_ON = {
  "GET /api/me": { status: 200, body: { ...(SNAP["GET /api/me"].body as object), runs_on: true } },
} as const;

export interface ApiCall {
  method: string;
  path: string;
  body: unknown;
}

/** A stateful stub over the snapshot: the feed toggles, an approval flips the proposal. */
export function installApi(overrides: Record<string, Recorded> = {}) {
  const calls: ApiCall[] = [];
  const state = { streaming: false, approved: false, stepsDone: true };

  const consoleReply = (q: string): Response => {
    const suggestions = (snap["GET /api/chat/suggestions"].body as { suggestions: string[] }).suggestions;
    const i = suggestions.indexOf(q);
    const a = (i >= 0 ? snap[`POST /api/chat ${i}`] : snap[q === CHAT_REFUSAL_Q ? "POST /api/chat refusal" : "POST /api/chat miss"]).body as {
      text: string; source: string; refused: boolean; fallback_reason: string | null; tool_calls: { call_id: string; name: string; ok: boolean; source: string; arguments: unknown; result: unknown }[];
      citations: unknown[]; rejected_numbers: string[]; tokens: number;
    };
    const sse = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
    const frames: string[] = [];
    a.tool_calls.forEach((c, n) => {
      frames.push(sse("plan_step", { call_id: c.call_id, tool: c.name, phase: "running", seq: n + 1 }));
      frames.push(sse("plan_step", { call_id: c.call_id, phase: "done" }));
    });
    if (a.source !== "no answer") for (const delta of a.text.split(/(?<=\s)/)) frames.push(sse("token", { delta }));
    frames.push(sse("done", {
      answer: a.text, source: a.source, refused: a.refused, fallback_reason: a.fallback_reason,
      tool_calls: a.tool_calls.map((c) => ({ ...c, effect: "read", refused: false })),
      citations: a.citations, rejected_numbers: a.rejected_numbers, proposals: [], tokens: a.tokens,
    }));
    return new Response(frames.join(""), { status: 200, headers: { "Content-Type": "text/event-stream" } });
  };

  const reply = (r: Recorded) =>
    new Response(JSON.stringify(r.body), { status: r.status, headers: { "Content-Type": "application/json" } });

  const route = (method: string, path: string, body?: { question?: string }): Recorded => {
    const key = `${method} ${path.replace(/\/\d+$/, "")}`;
    if (overrides[key]) return overrides[key];
    if (method === "GET" && path === "/api/me") return snap["GET /api/me"];
    if (method === "GET" && path === "/api/feed") return snap[state.streaming ? "GET /api/feed streaming" : "GET /api/feed"];
    if (method === "GET" && path === "/api/feed/summary") return snap[state.streaming ? "GET /api/feed/summary streaming" : "GET /api/feed/summary"];
    if (method === "POST" && path === "/api/feed/start") { state.streaming = true; return snap["POST /api/feed/start"]; }
    if (method === "POST" && path === "/api/feed/stop") { state.streaming = false; return snap["POST /api/feed/stop"]; }
    if (method === "GET" && path === `/api/auth/${HERO_ID}`) return snap["GET /api/auth/hero"];
    if (method === "GET" && path === `/api/auth/${HERO_ID}/note`) return snap["GET /api/auth/hero/note"];
    if (method === "GET" && path === `/api/cases/${(snap["GET /api/auth/hero"].body as { response: { segment_code: string } }).response.segment_code}`) return snap["GET /api/cases hero"];
    if (method === "GET" && path === "/api/comparison") return snap["GET /api/comparison"];
    if (method === "GET" && path === "/api/comparison/cohort") return snap["GET /api/comparison/cohort"];
    if (method === "GET" && path === "/api/comparison/t4") return snap["GET /api/comparison/t4"];
    if (method === "GET" && path === "/api/source-matrix") return snap["GET /api/source-matrix"];
    if (method === "GET" && path === "/api/routing") return snap["GET /api/routing"];
    if (method === "GET" && path === "/api/proposals") return snap[state.approved ? "GET /api/proposals approved" : "GET /api/proposals"];
    if (method === "POST" && /^\/api\/proposals\/[^/]+\/approve$/.test(path)) { state.approved = true; return snap["POST /api/proposals/approve"]; }
    if (method === "POST" && path === "/api/routing") return snap["POST /api/routing"];
    if (method === "POST" && path === "/api/feed/inject-next" && state.approved) return snap["POST /api/feed/inject-next approved"];
    if (method === "POST" && path === "/api/agent/run") return snap["POST /api/agent/run"];
    if (method === "GET" && path === "/api/agent/runs/latest") return snap["GET /api/agent/runs/latest"];
    if (method === "POST" && path === "/api/routing/agent-attempt") return snap["POST /api/routing/agent-attempt"];
    if (method === "GET" && /^\/api\/routing\/agent-attempt\/\d+$/.test(path)) return snap["GET /api/routing/agent-attempt"];
    // Gate 3 shell routes, served by the mock backend and recorded in the snapshot.
    if (method === "GET" && path === "/api/queue") return snap["GET /api/queue"];
    if (method === "GET" && path === "/api/spend") return snap["GET /api/spend"];
    if (method === "GET" && /^\/api\/agent\/runs\/\d+\/steps$/.test(path)) return snap[state.stepsDone ? "GET /api/agent/runs/steps done" : "GET /api/agent/runs/steps running"];
    if (method === "GET" && /^\/api\/proposals\/[^/]+\/reconstruct$/.test(path)) return snap["GET /api/proposals/reconstruct"];
    if (method === "GET" && path === "/api/genie/space") return snap["GET /api/genie/space"];
    if (method === "POST" && path === "/api/genie/ask") {
      const closing = (snap["GET /api/genie/space"].body as { suggestions: string[] }).suggestions[0];
      return snap[body?.question === closing ? "POST /api/genie/ask" : "POST /api/genie/ask miss"];
    }
    if (method === "GET" && path === "/api/chat/suggestions") return snap["GET /api/chat/suggestions"];
    if (method === "POST" && path === "/api/chat") {
      const i = (snap["GET /api/chat/suggestions"].body as { suggestions: string[] }).suggestions.indexOf(body?.question ?? "");
      if (i >= 0) return snap[`POST /api/chat ${i}`];
      return snap[body?.question === CHAT_REFUSAL_Q ? "POST /api/chat refusal" : "POST /api/chat miss"];
    }
    if (method === "GET" && path === "/api/assets") return ASSETS_MOCK;
    return { status: 404, body: { error: "not_found", detail: `${method} ${path} is not in the snapshot` } };
  };

  const fetchStub = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    if (url.pathname === "/api/console/ask") {
      // The dock's streamed turn: the recorded /api/chat answer for the question, as the console's SSE frames.
      const q = url.searchParams.get("q") ?? "";
      const context = JSON.parse(url.searchParams.get("context") || "{}") as Record<string, unknown>;
      calls.push({ method: "GET", path: url.pathname, body: { question: q, context } });
      return consoleReply(q);
    }
    const method = (init?.method ?? "GET").toUpperCase();
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path: url.pathname, body });
    return reply(route(method, url.pathname, body));
  });
  vi.stubGlobal("fetch", fetchStub);
  return { calls, state };
}

/** retry: pass the app's retryQuery to render with the production retry policy (default: no retries). */
export function renderAt(path: string, { retry = false }: { retry?: boolean | ((n: number, e: unknown) => boolean) } = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry } } });
  const router = createRouter({
    routeTree,
    context: { queryClient },
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  const view = render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { ...view, router, queryClient };
}


/** Approve through the kit's checkpoint card: the card's primary action, then the confirm dialog's. */
export async function approveViaCard() {
  const card = await screen.findByTestId("checkpoint-card");
  await userEvent.click(within(card).getByRole("button", { name: "Approve routing change" }));
  const dialog = await screen.findByRole("dialog", { name: "Approve this routing change?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Approve routing change" }));
}
