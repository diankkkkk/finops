import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SNAP, installApi, renderAt } from "./harness";

const queue = SNAP["GET /api/queue"].body as { items: { kind: string; title: string; action_href: string }[] };

describe("waiting on you", () => {
  it("lists the queue from /api/queue in the case workspace, one action each", async () => {
    installApi();
    renderAt("/");
    const q = await screen.findByTestId("waiting-queue");
    expect(q.closest("[data-extension]")).toHaveAttribute("data-region", "case-workspace");
    const proposal = queue.items.find((i) => i.kind === "proposal")!;
    const decline = queue.items.find((i) => i.kind === "false_decline")!;
    await waitFor(() => expect(q).toHaveTextContent(proposal.title));
    expect(q).toHaveTextContent(decline.title);
    expect(q).toHaveTextContent("Waiting on you");
    await userEvent.click(within(q).getByTestId("queue-proposal"));
    expect(await screen.findByTestId("checkpoint-card")).toBeInTheDocument();
  });

  it("falls back to the proposals and the feed, and says so, when the queue does not answer", async () => {
    installApi({ "GET /api/queue": { status: 404, body: { error: "not_found" } } });
    renderAt("/");
    const q = await screen.findByTestId("waiting-queue");
    await waitFor(() => expect(within(q).getByTestId("queue-proposal")).toBeInTheDocument());
    await userEvent.click(screen.getByTestId("reveal-toggle"));
    expect(await within(q).findByTestId("queue-basis")).toHaveTextContent("The queue service did not answer.");
  });

  it("shows a loading state, not an empty queue, while a delayed queue request is in flight (GAPS 2026-10-24 P1-2)", async () => {
    const api = installApi();
    let release!: () => void;
    const held = new Promise<void>((r) => { release = r; });
    const send = globalThis.fetch;
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      String(input) === "/api/queue" ? held.then(() => send(input, init)) : send(input, init));
    renderAt("/");
    await userEvent.click(await screen.findByTestId("reveal-toggle"));
    const q = await screen.findByTestId("waiting-queue");
    expect(q).toHaveAttribute("data-state", "loading");
    expect(q).toHaveTextContent("Checking what is waiting on you.");
    expect(q).not.toHaveTextContent("Nothing is waiting on you");
    expect(q).not.toHaveTextContent("changes to approve");
    expect(q).not.toHaveTextContent("did not answer");
    expect(within(q).queryByTestId("queue-proposal")).toBeNull();

    release();
    await waitFor(() => expect(q).toHaveAttribute("data-state", "answered"));
    expect(within(q).getByTestId("queue-proposal")).toBeInTheDocument();
    expect(q).toHaveTextContent("1 change to approve");
    expect(within(q).queryByTestId("queue-basis")).toBeNull();
    expect(api.calls.some((c) => c.path === "/api/queue")).toBe(true);
  });

  it("says the queue did not answer only after the reads actually fail", async () => {
    installApi({
      "GET /api/queue": { status: 500, body: { detail: "queue down" } },
      "GET /api/proposals": { status: 500, body: { detail: "proposals down" } },
    });
    renderAt("/");
    const q = await screen.findByTestId("waiting-queue");
    await waitFor(() => expect(q).toHaveAttribute("data-state", "failed"));
    expect(q).toHaveTextContent("The queue service did not answer.");
    expect(q).not.toHaveTextContent("Nothing is waiting on you");
  });
});
