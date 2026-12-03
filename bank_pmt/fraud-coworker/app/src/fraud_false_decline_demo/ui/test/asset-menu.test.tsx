// The account menu lists the Databricks pages the demo runs on (Gateway: links_to_assets, the suggested "Demo links to its
// underlying Databricks assets"). One quiet item opens a short list of external links; with no host, or on mock data, the
// item is not there at all.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { installApi, renderAt, SNAP } from "./harness";

const HOST = "https://fraud-test-workspace.example";
const LINKS = [
  { label: "Genie space", kind: "genie", url: `${HOST}/genie/rooms/01genie` },
  { label: "Scoring endpoint", kind: "serving_endpoint", url: `${HOST}/ml/endpoints/fraud-demo-scoring` },
  { label: "Feed simulator job", kind: "job", url: `${HOST}/jobs/4242` },
];
const LIVE_ME = { status: 200, body: { ...(SNAP["GET /api/me"].body as object), data_mode: "live" } };

async function openAccount() {
  const btn = await screen.findByRole("button", { name: "Account" });
  fireEvent.click(btn);
  return btn;
}

describe("Databricks assets in the account menu", () => {
  it("offers the item on live data and lists each page as an external link", async () => {
    installApi({
      "GET /api/me": LIVE_ME,
      "GET /api/assets": { status: 200, body: { workspace_host: HOST, catalog: "c", job_ids: {}, links: LINKS } },
    });
    renderAt("/");
    await openAccount();
    const item = await screen.findByRole("menuitem", { name: "Databricks assets" });
    expect(item).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("menuitem", { name: "Genie space" })).toBeNull();

    fireEvent.click(item);
    expect(item).toHaveAttribute("aria-expanded", "true");
    for (const link of LINKS) {
      const a = screen.getByRole("menuitem", { name: link.label });
      expect(a.tagName).toBe("A");
      expect(a).toHaveAttribute("href", link.url);
      expect(a).toHaveAttribute("target", "_blank");
      expect(a).toHaveAttribute("rel", "noopener noreferrer");
    }
  });

  it("closes the menu when a link is chosen", async () => {
    installApi({
      "GET /api/me": LIVE_ME,
      "GET /api/assets": { status: 200, body: { workspace_host: HOST, catalog: "c", job_ids: {}, links: LINKS } },
    });
    renderAt("/");
    await openAccount();
    fireEvent.click(await screen.findByRole("menuitem", { name: "Databricks assets" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Genie space" }));
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
  });

  it("is not in the menu when no links are served (mock data, or no host)", async () => {
    installApi({
      "GET /api/me": LIVE_ME,
      "GET /api/assets": { status: 200, body: { workspace_host: null, catalog: "c", job_ids: {}, links: [] } },
    });
    renderAt("/");
    await openAccount();
    await screen.findByRole("menu");
    expect(screen.queryByRole("menuitem", { name: "Databricks assets" })).toBeNull();
  });

  it("is not in the menu on mock data, where the served map has no links", async () => {
    installApi();
    renderAt("/");
    await openAccount();
    await screen.findByRole("menu");
    expect(screen.queryByRole("menuitem", { name: "Databricks assets" })).toBeNull();
  });
});
