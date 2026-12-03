// Wake on arrival (CERTIFY 1, 2026-11-06): the shell asks the server to wake its cold dependencies once, on mount, with no
// retry and no UI of its own. Its own file, so the once-per-page-load guard starts fresh.
import { waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { installApi, renderAt } from "./harness";

describe("wake on arrival", () => {
  it("the shell asks for the wake once on mount, and nothing else", async () => {
    const api = installApi();
    renderAt("/");
    await waitFor(() => expect(api.calls.filter((c) => c.method === "POST" && c.path === "/api/warm")).toHaveLength(1));
    await new Promise((r) => setTimeout(r, 20));
    expect(api.calls.filter((c) => c.method === "POST" && c.path === "/api/warm")).toHaveLength(1);
  });
});
