// Yellow 1 (FINS Demo Gateway links_to_assets): the existing "Show data sources" chips link to the real asset. The href is
// built from the host the backend serves at /api/assets and the served catalog; with no host, or on mock data, no chip links.
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { assetHref } from "@/lib/assets";
import { HERO_ID, SNAP, installApi, renderAt } from "./harness";

const HOST = "https://fraud-test-workspace.example";
const CATALOG = "fraud_test_catalog";
const SERVED = {
  workspace_host: HOST,
  catalog: CATALOG,
  scoring_endpoint: "fraud-demo-scoring",
  genie_space_id: "01genie",
  lakebase_project_id: "p-test",
  job_ids: {},
};

const LIVE_ME = { status: 200, body: { ...(SNAP["GET /api/me"].body as object), data_mode: "live" } };

function toggle(): HTMLElement {
  return screen.getByText("Show data sources", { selector: "button" });
}

async function showSources() {
  await userEvent.click(toggle());
  await waitFor(() => expect(toggle()).toHaveAttribute("aria-pressed", "true"));
}

function linkHrefs(): string[] {
  return [...document.querySelectorAll<HTMLAnchorElement>(".src-tag a.src-tag-link")].map((a) => a.getAttribute("href") ?? "");
}

describe("assetHref", () => {
  it("builds the Catalog Explorer path from the served host and catalog", () => {
    expect(assetHref({ workspace_host: HOST, catalog: CATALOG }, { kind: "table", name: "fraud_ops.t4_source_matrix" }))
      .toBe(`${HOST}/explore/data/${CATALOG}/fraud_ops/t4_source_matrix`);
  });

  it("builds the endpoint, Genie and Lakebase links from their served ids", () => {
    expect(assetHref(SERVED, { kind: "endpoint" })).toBe(`${HOST}/ml/endpoints/fraud-demo-scoring`);
    expect(assetHref(SERVED, { kind: "genie" })).toBe(`${HOST}/genie/rooms/01genie`);
    expect(assetHref(SERVED, { kind: "lakebase" })).toBe(`${HOST}/lakebase/projects/p-test`);
  });

  it("gives no link when the host is unknown, the catalog is missing, or the name is not schema.table", () => {
    const noHost = { ...SERVED, workspace_host: null };
    expect(assetHref(noHost, { kind: "table", name: "fraud_ops.t4_source_matrix" })).toBeUndefined();
    expect(assetHref(undefined, { kind: "genie" })).toBeUndefined();
    expect(assetHref({ ...SERVED, catalog: null }, { kind: "table", name: "fraud_ops.t4_source_matrix" })).toBeUndefined();
    expect(assetHref(SERVED, { kind: "table", name: "ops" })).toBeUndefined();
    expect(assetHref(SERVED, { kind: "table", name: "a.b.c" })).toBeUndefined();
    expect(assetHref({ ...SERVED, genie_space_id: null }, { kind: "genie" })).toBeUndefined();
  });
});

describe("source chips link to the served assets", () => {
  it("a comparison chip renders the table's href from the served host and catalog", async () => {
    installApi({
      "GET /api/me": LIVE_ME,
      "GET /api/assets": { status: 200, body: SERVED },
    });
    renderAt("/comparison");
    await screen.findByTestId("comparison-primary");
    await showSources();
    const href = `${HOST}/explore/data/${CATALOG}/fraud_ops/t4_source_matrix`;
    await waitFor(() => expect(linkHrefs()).toContain(href));
    const chip = document.querySelector(`a.src-tag-link[href="${href}"]`);
    expect(chip).toHaveAttribute("target", "_blank");
    expect(chip).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("a record chip on the proposal links to its UC table", async () => {
    installApi({
      "GET /api/me": LIVE_ME,
      "GET /api/assets": { status: 200, body: SERVED },
    });
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    await showSources();
    const href = `${HOST}/explore/data/${CATALOG}/fraud_ops/routing_proposal`;
    await waitFor(() => expect(linkHrefs()).toContain(href));
    expect(document.querySelector('[data-testid="source-record"] a')).toHaveAttribute("href", href);
  });

  it("the scoring chip on the detail screen links to the served endpoint", async () => {
    installApi({
      "GET /api/me": LIVE_ME,
      "GET /api/assets": { status: 200, body: SERVED },
    });
    renderAt(`/auth/${HERO_ID}`);
    await screen.findByTestId("case-card");
    await showSources();
    await waitFor(() => expect(linkHrefs()).toContain(`${HOST}/ml/endpoints/fraud-demo-scoring`));
  });

  it("no chip links when the runtime serves no host, and the chips still show", async () => {
    installApi({
      "GET /api/me": LIVE_ME,
      "GET /api/assets": { status: 200, body: { ...SERVED, workspace_host: null } },
    });
    renderAt("/comparison");
    await screen.findByTestId("comparison-primary");
    await showSources();
    await waitFor(() => expect(document.querySelectorAll(".src-tag.is-on").length).toBeGreaterThan(0));
    expect(linkHrefs()).toEqual([]);
    expect(document.body.textContent ?? "").not.toContain(HOST);
  });

  it("on mock data no chip links, even when a host is served", async () => {
    installApi({
      "GET /api/assets": { status: 200, body: SERVED },
    });
    renderAt("/comparison");
    await screen.findByTestId("comparison-primary");
    await showSources();
    await waitFor(() => expect(document.querySelector('[data-testid="source-mock"]')).not.toBeNull());
    expect(linkHrefs()).toEqual([]);
  });
});
