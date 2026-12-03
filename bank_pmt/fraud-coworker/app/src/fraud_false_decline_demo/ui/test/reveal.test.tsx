// AC-6: "Show data sources" off shows the working app with no product names; on, every rail row
// carries a coworker-ds XrayTag. One toggle control in the DOM, on every screen.
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { HERO_ID, SNAP, installApi, renderAt } from "./harness";
import { approveViaCard } from "./harness";

const PRODUCT_NAMES = ["Model Serving", "Lakebase", "MLflow", "Unity Catalog", "AI Gateway"];

const SCREENS = [
  { name: "feed", path: "/", ready: "feed-primary", rail: false },
  { name: "detail", path: `/auth/${HERO_ID}`, ready: "detail-primary", rail: true },
  { name: "comparison", path: "/comparison", ready: "comparison-primary", rail: false },
  { name: "proposals", path: "/proposals", ready: "checkpoint-card", rail: true },
];

function productNamesIn(text: string): string[] {
  const t = text.toLowerCase();
  // Snake-case forms count too: a raw `unity_catalog` on screen still names the product.
  return PRODUCT_NAMES.filter((n) => t.includes(n.toLowerCase()) || t.includes(n.toLowerCase().replace(" ", "_")));
}

function toggles(): HTMLElement[] {
  return screen.queryAllByText("Show data sources", { selector: "button" });
}

function assertEveryRailRowTagged() {
  const rows = document.querySelectorAll(".ffd-rail dd");
  expect(rows.length).toBeGreaterThan(0);
  for (const dd of rows) {
    expect(dd.querySelector(".src-tag.is-on"), `rail row "${dd.previousElementSibling?.textContent}" has no source tag`).not.toBeNull();
  }
}

describe("show data sources", () => {
  let api: ReturnType<typeof installApi>;
  beforeEach(() => {
    api = installApi();
  });

  for (const s of SCREENS) {
    it(`${s.name}: hides every product name when off, tags every row when on`, async () => {
      renderAt(s.path);
      await screen.findByTestId(s.ready);

      expect(toggles()).toHaveLength(1);
      expect(screen.getAllByTestId("reveal-toggle")).toHaveLength(1);
      const toggle = toggles()[0];
      expect(toggle).toHaveAttribute("aria-pressed", "false");
      expect(productNamesIn(document.body.textContent ?? "")).toEqual([]);
      expect(document.querySelector(".src-tag")).toBeNull();

      await userEvent.click(toggle);
      await waitFor(() => expect(toggle).toHaveAttribute("aria-pressed", "true"));
      expect(toggles()).toHaveLength(1);
      expect(document.querySelectorAll(".src-tag.is-on").length).toBeGreaterThan(0);
      expect(productNamesIn(document.body.textContent ?? "").length).toBeGreaterThan(0);
      if (s.rail) assertEveryRailRowTagged();
      // On mock data no tag claims a live read (honesty bug found 10/21 on /comparison).
      expect(document.body.textContent ?? "").not.toMatch(/live from/i);
      expect(document.querySelectorAll('[data-testid="source-mock"], [data-testid="source-record"]').length).toBeGreaterThan(0);

      await userEvent.click(toggle);
      await waitFor(() => expect(document.querySelector(".src-tag")).toBeNull());
      expect(productNamesIn(document.body.textContent ?? "")).toEqual([]);
    });
  }

  it("approved proposal: the APPROVED and trail rows are tagged too, and the toggle survives navigation", async () => {
    const { router } = renderAt("/proposals");
    await approveViaCard();
    await screen.findByTestId("approved");
    expect(api.state.approved).toBe(true);
    expect(productNamesIn(document.body.textContent ?? "")).toEqual([]);

    await userEvent.click(toggles()[0]);
    await waitFor(() => expect(screen.getByText("Approved", { selector: "dt" })).toBeInTheDocument());
    assertEveryRailRowTagged();

    await router.navigate({ to: "/auth/$authorizationId", params: { authorizationId: String(HERO_ID) } });
    await screen.findByTestId("detail-primary");
    expect(toggles()[0]).toHaveAttribute("aria-pressed", "true");
    assertEveryRailRowTagged();
  });
});

describe("proposal source tags", () => {
  it("tags the proposed routing rows with fraud_ops.routing_proposal, not AI Gateway (live audit 10/24 P1-4)", async () => {
    installApi();
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    await userEvent.click(toggles()[0]);
    const rows = [...document.querySelectorAll(".ffd-rail dt")];
    const change = rows.find((dt) => dt.textContent?.trim() === "The change");
    expect(change, "a rail row named The change").toBeDefined();
    const tag = change!.nextElementSibling?.querySelector(".src-tag");
    expect(tag?.textContent).toContain("fraud_ops.routing_proposal");
    expect(tag?.querySelector(".src-tag-source")?.textContent ?? tag?.textContent).not.toMatch(/AI Gateway/);
  });

  it("tags the pattern, replay and revenue rows with their stored record, fraud_ops.routing_proposal (GAPS 2026-10-24 P1-4)", async () => {
    installApi();
    renderAt("/proposals");
    await screen.findByTestId("checkpoint-card");
    await userEvent.click(toggles()[0]);
    for (const label of ["The pattern", "Replay,", "Revenue kept"]) {
      const tag = railRow(label).querySelector(".src-tag");
      expect(tag?.textContent, label).toContain("fraud_ops.routing_proposal");
      expect(tag?.textContent ?? "", label).not.toMatch(/fraud\.(segment_metrics|replay_routing)/);
    }
  });
});

/** The dd of the rail row whose label starts with `label`. */
function railRow(label: string): HTMLElement {
  const dt = [...document.querySelectorAll(".ffd-rail dt")].find((x) => x.textContent?.trim().startsWith(label));
  expect(dt, `a rail row named ${label}`).toBeDefined();
  return dt!.nextElementSibling as HTMLElement;
}

describe("provenance tags on the authorization detail (GAPS 2026-10-24 P1-4)", () => {
  it("names the cited 73% figure as an external figure with its citation, not a live read", async () => {
    installApi();
    renderAt(`/auth/${HERO_ID}`);
    await screen.findByTestId("case-card");
    await userEvent.click(toggles()[0]);
    const external = railRow("What it cost").querySelector('[data-testid="source-external"]');
    expect(external).not.toBeNull();
    expect(external).toHaveTextContent("External figure, cited from Javelin, 2024");
    expect(external!.textContent ?? "").not.toMatch(/live from|Unity Catalog/);
  });

  it("shows no external-figure tag on a row where the card quotes no figure", async () => {
    const recorded = SNAP["GET /api/auth/hero"] as { body: { context: Record<string, unknown> } };
    installApi({ "GET /api/auth": { status: 200, body: { ...recorded.body, context: { ...recorded.body.context, auth_status: "approved", is_fraud: false } } } });
    renderAt(`/auth/${HERO_ID}`);
    await screen.findByTestId("case-card");
    await userEvent.click(toggles()[0]);
    await waitFor(() => expect(document.querySelector(".src-tag.is-on")).not.toBeNull());
    expect(document.querySelector('[data-testid="source-external"]')).toBeNull();
  });

  it("a replayed authorization's feature rows say the features came from the replay, not Lakebase", async () => {
    const recorded = SNAP["GET /api/auth/hero"] as { body: { response: Record<string, unknown> } };
    installApi({ "GET /api/auth": { status: 200, body: { ...recorded.body, response: { ...recorded.body.response, feature_source: "replay" } } } });
    renderAt(`/auth/${HERO_ID}`);
    await screen.findByTestId("case-card");
    await userEvent.click(toggles()[0]);
    for (const label of ["The authorization", "The scores"]) {
      const row = railRow(label);
      expect(row.querySelector('[data-testid="source-replay"]'), label).not.toBeNull();
      expect(row.querySelector('[data-testid="source-replay"]')).toHaveTextContent("Features from the replay, features.replay_features");
      expect(row.textContent ?? "", label).not.toMatch(/Lakebase/);
    }
  });
});
