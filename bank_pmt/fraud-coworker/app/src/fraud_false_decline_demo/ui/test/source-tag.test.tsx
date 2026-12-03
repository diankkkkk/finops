// The Source tag while /api/me answers (review finding 8, part 2): the kit's delayed skeleton (InlineSlot, nothing for the first
// 300 ms), and a neutral "Source unavailable" when /api/me fails, never a skeleton that stays forever.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RevealProvider, RevealToggle, Source } from "@/components/fraud/reveal";

function mountSource(meReply: () => Response | Promise<Response>) {
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    if (String(input).includes("/api/me")) return meReply();
    return new Response("{}", { status: 404, headers: { "Content-Type": "application/json" } });
  }));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <RevealProvider>
        <RevealToggle />
        <Source source="Feed" object="authorizations" />
      </RevealProvider>
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByTestId("reveal-toggle"));
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("the Source tag while the identity answers", () => {
  it("waits 300 ms before its skeleton shows, using the kit's inline slot", async () => {
    mountSource(() => new Promise<Response>(() => {})); // /api/me never answers
    expect(document.querySelector(".dc-skeleton, .dc-skel-box")).toBeNull(); // nothing in the first 300 ms
    await waitFor(() => expect(document.querySelector(".dc-skel-box")).not.toBeNull(), { timeout: 1500 });
  });

  it("shows a neutral 'Source unavailable' when /api/me fails, and no skeleton stays", async () => {
    mountSource(() => new Response(JSON.stringify({ error: "internal_error" }), { status: 500, headers: { "Content-Type": "application/json" } }));
    expect(await screen.findByText("Source unavailable", undefined, { timeout: 1500 })).toBeInTheDocument();
    expect(document.querySelector(".dc-skel-box, .dc-skeleton")).toBeNull();
  });
});
