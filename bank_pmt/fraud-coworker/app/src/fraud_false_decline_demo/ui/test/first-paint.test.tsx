// GAPS perf 2026-10-24: the screens' first paint does not wait on the dock's and the queue's reads, and the Proposals
// list does not fan out one reconstruct request per earlier change before the rows are on screen.
import { act, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ProposalOut, ProposalsOut, ReconstructionOut } from "@/lib/api";
import { HERO_ID, SNAP, installApi, renderAt } from "./harness";

const approved = SNAP["GET /api/proposals approved"];
const rec = SNAP["GET /api/proposals/reconstruct"].body as ReconstructionOut;

/** Requests to these paths never answer: the stub stays pending, as a slow warehouse read does. */
function hangPaths(paths: RegExp[]) {
  const stub = globalThis.fetch as unknown as (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input), "http://localhost").pathname;
    if (paths.some((p) => p.test(path))) return new Promise<Response>(() => {});
    return stub(input, init);
  });
}

/** A stand-in IntersectionObserver the test drives: each observer reports when its target comes on screen. */
class FakeIntersectionObserver {
  static instances: FakeIntersectionObserver[] = [];
  targets: Element[] = [];
  constructor(private readonly callback: (entries: Array<{ isIntersecting: boolean; target: Element }>) => void) {
    FakeIntersectionObserver.instances.push(this);
  }
  observe(el: Element) {
    this.targets.push(el);
  }
  unobserve() {}
  disconnect() {
    this.targets = [];
  }
  takeRecords() {
    return [];
  }
  show() {
    act(() => this.callback(this.targets.map((target) => ({ isIntersecting: true, target }))));
  }
}

afterEach(() => {
  vi.unstubAllGlobals();
  FakeIntersectionObserver.instances = [];
});

describe("first paint", () => {
  it("paints the feed table while the queue, the standup and the spend have not answered", async () => {
    installApi();
    hangPaths([/^\/api\/queue$/, /^\/api\/standup$/, /^\/api\/spend$/]);
    renderAt("/");
    expect(await screen.findByTestId("feed-table")).toBeInTheDocument();
    expect(screen.getByTestId(`feed-row-${HERO_ID}`)).toBeInTheDocument();
    // The queue says it is checking; nothing is claimed as waiting or as clear.
    expect(screen.getByTestId("waiting-queue")).toHaveAttribute("data-state", "loading");
  });
});

describe("earlier changes", () => {
  function twoEarlier(): { api: ReturnType<typeof installApi>; older: ProposalOut; newer: ProposalOut } {
    const done = (approved.body as ProposalsOut).proposals[0];
    const cur = (SNAP["GET /api/proposals"].body as ProposalsOut).proposals[0];
    const earlier = (id: string, at: string, version: string): ProposalOut =>
      ({ ...done, proposal_id: id, applied_routing_version: version, approval: { ...done.approval!, proposal_id: id, approved_at: at } });
    const older = earlier("prop-20261022-1", "2026-10-23T00:55:00Z", "2");
    const newer = earlier("prop-20261023-3", "2026-10-23T22:10:00Z", "3");
    const api = installApi({
      "GET /api/proposals": { status: 200, body: { proposals: [cur, older, newer] } },
      [`GET /api/proposals/${newer.proposal_id}/reconstruct`]: { status: 200, body: { ...rec, proposal_id: newer.proposal_id } },
      [`GET /api/proposals/${older.proposal_id}/reconstruct`]: { status: 200, body: { ...rec, proposal_id: older.proposal_id } },
    });
    return { api, older, newer };
  }

  const reconstructs = (api: ReturnType<typeof installApi>) => api.calls.filter((c) => /\/reconstruct$/.test(c.path));

  it("reads no row's integrity until that row is on screen", async () => {
    const { api, newer } = twoEarlier();
    vi.stubGlobal("IntersectionObserver", FakeIntersectionObserver);
    renderAt("/proposals");
    const list = await screen.findByTestId("earlier-changes");
    const items = within(list).getAllByTestId("earlier-change");
    await waitFor(() => expect(FakeIntersectionObserver.instances.length).toBeGreaterThanOrEqual(2));
    expect(reconstructs(api)).toHaveLength(0);  // first paint of the list: no per-row reads yet

    const first = FakeIntersectionObserver.instances.find((io) => io.targets.some((t) => items[0].contains(t)));
    first!.show();
    await waitFor(() => expect(within(items[0]).getByTestId("earlier-change-integrity")).toHaveAttribute("data-integrity", "agree"));
    expect(reconstructs(api).map((c) => c.path)).toEqual([`/api/proposals/${newer.proposal_id}/reconstruct`]);
    expect(within(items[1]).queryByTestId("earlier-change-integrity")).toBeNull();
  });

  it("still reads each row's integrity without IntersectionObserver (nothing to wait for)", async () => {
    const { api } = twoEarlier();
    renderAt("/proposals");
    const list = await screen.findByTestId("earlier-changes");
    const items = within(list).getAllByTestId("earlier-change");
    await waitFor(() => expect(within(items[0]).getByTestId("earlier-change-integrity")).toBeInTheDocument());
    await waitFor(() => expect(within(items[1]).getByTestId("earlier-change-integrity")).toBeInTheDocument());
    expect(reconstructs(api)).toHaveLength(2);
  });
});
