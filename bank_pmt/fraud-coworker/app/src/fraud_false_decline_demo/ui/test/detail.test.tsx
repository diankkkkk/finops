import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { AGAINST_V1, DISCLAIMER, EXTERNAL_FIGURE, SCORE_SCALE_NOTE, featureObject, featureSourceText, pct, scoreText } from "@/lib/contract";
import { ApiError } from "@/lib/api";
import { retryQuery } from "@/lib/query";
import { HERO_ID, SNAP, installApi, renderAt } from "./harness";

type Snap = { response: { segment_code: string; decline_threshold: number; review_threshold: number; scores: { source: string; score: number }[] } };
const hero = SNAP["GET /api/auth/hero"].body as Snap;

describe("transaction detail", () => {
  beforeEach(() => {
    installApi();
  });

  it("shows four scores side by side, simulated badges on the three vendors, and five reasons", async () => {
    renderAt(`/auth/${HERO_ID}`);
    const scores = await screen.findByTestId("scores");
    const cells = scores.querySelectorAll("[data-source]");
    expect([...cells].map((c) => c.getAttribute("data-source"))).toEqual(["network_di", "plaid", "ews", "issuer_inhouse"]);
    for (const src of ["network_di", "plaid", "ews"]) {
      const cell = scores.querySelector(`[data-source="${src}"]`) as HTMLElement;
      expect(within(cell).getByTestId("simulated-badge")).toBeInTheDocument();
    }
    const inhouse = scores.querySelector('[data-source="issuer_inhouse"]') as HTMLElement;
    expect(within(inhouse).queryByTestId("simulated-badge")).toBeNull();
    expect(within(screen.getByTestId("reasons")).getAllByRole("listitem")).toHaveLength(5);
    expect(screen.getByTestId("case-card")).toHaveTextContent("Why approve");
    expect(screen.getByTestId("disclaimer")).toHaveTextContent(DISCLAIMER);
  });

  it("shows all four scores on one 0 to 999 scale, with the scale note and thresholds from the routing row", async () => {
    renderAt(`/auth/${HERO_ID}`);
    const scores = await screen.findByTestId("scores");
    for (const { source, score } of hero.response.scores) {
      const n = (scores.querySelector(`[data-source="${source}"] .ffd-score-n`) as HTMLElement).textContent ?? "";
      expect(n).toBe(scoreText(score));
      expect(n).toMatch(/^\d{1,3}$/);
    }
    expect(screen.getByTestId("score-scale")).toHaveTextContent(SCORE_SCALE_NOTE);
    const card = screen.getByTestId("case-card");
    const shown = card.textContent ?? "";
    expect(shown).toMatch(new RegExp(`threshold of (${scoreText(hero.response.decline_threshold)}|${scoreText(hero.response.review_threshold)})\\.`));
  });

  it("maps every score the same way: whole numbers, clamped to 0 to 999", () => {
    const margin = -6.2;
    expect(scoreText(999 / (1 + Math.exp(-margin)))).toBe("2");
    expect(scoreText(812.4)).toBe("812");
    expect(scoreText(998.6)).toBe("999");
    expect(scoreText(1200)).toBe("999");
    expect(scoreText(-3)).toBe("0");
  });

  it("prints the source next to the one figure from outside the demo's data, with the toggle off", async () => {
    renderAt(`/auth/${HERO_ID}`);
    const fig = await screen.findByTestId("external-figure");
    expect(fig).toHaveTextContent(`${EXTERNAL_FIGURE.anotherCard.text} (Javelin, 2024).`);
    expect(screen.getByTestId("reveal-toggle")).toHaveAttribute("aria-pressed", "false");
    // No percentage on the case card outside a cited figure or a record field.
    const card = screen.getByTestId("case-card").textContent ?? "";
    expect(card.replace(fig.textContent ?? "", "")).not.toContain("73%");
  });

  it("cases like it prints the T4 segment record and labels mock numbers as mock", async () => {
    const mock = SNAP["GET /api/cases hero"].body as Record<string, number | string>;
    renderAt(`/auth/${HERO_ID}`);
    const cases = await screen.findByTestId("cases");
    for (const k of ["fdr_baseline", "fdr_inhouse", "catch_baseline", "catch_inhouse"]) expect(cases).toHaveTextContent(pct(mock[k] as number));
    expect(cases).toHaveTextContent(`5+ year cardholders on cross-border travel, all card tiers, ${AGAINST_V1}:`);
    // The issuer model's figure names the threshold it was measured at (GAPS P0-2), from the record, not recomputed.
    expect(screen.getByTestId("cases-threshold")).toHaveTextContent(scoreText(mock.t_star as number));
    expect(screen.getByTestId("cases-mock")).toHaveTextContent("mock numbers");
  });

  it("cases like it on a live-shaped record shows its numbers, unlabeled, and never recomputes them", async () => {
    const mock = SNAP["GET /api/cases hero"] as { status: number; body: Record<string, unknown> };
    const live = { ...mock.body, source: "fraud_ops.t4_offline_result", t4_run_id: "t4-9a35d0d", fdr_baseline: 0.1837, fdr_inhouse: 0.1031,
                   catch_baseline: 0.927, catch_inhouse: 0.955, t_star: 432.78 };
    const seg = (SNAP["GET /api/auth/hero"].body as Snap).response.segment_code;
    installApi({ [`GET /api/cases/${seg}`]: { status: 200, body: live } });
    renderAt(`/auth/${HERO_ID}`);
    const cases = await screen.findByTestId("cases");
    expect(cases).toHaveTextContent("the network score declined 18.4% of good customers. The issuer model, at a decline threshold of 433, would have declined 10.3%.");
    expect(cases).toHaveTextContent("Fraud caught: network 92.7%, issuer model 95.5%.");
    expect(screen.queryByTestId("cases-mock")).toBeNull();
  });

  const FEATURE_SOURCES = ["batch_seed", "rtm", "missing", "replay"];
  for (const fs of FEATURE_SOURCES) {
    it(`reveal names where the features came from, from feature_source = ${fs}`, async () => {
      const recorded = SNAP["GET /api/auth/hero"] as { status: number; body: { response: Record<string, unknown> } };
      expect(recorded.body.response.feature_source).toBe("batch_seed");
      const body = { ...recorded.body, response: { ...recorded.body.response, feature_source: fs } };
      installApi({ "GET /api/auth": { status: 200, body } }); // the harness keys drop the numeric id
      renderAt(`/auth/${HERO_ID}`);
      await screen.findByTestId("case-card");
      await userEvent.click(screen.getByText("Show data sources", { selector: "button" }));
      await waitFor(() => expect(document.querySelector(".src-tag.is-on")).not.toBeNull());
      const text = document.body.textContent ?? "";
      expect(text).toContain(featureSourceText(fs));
      for (const other of FEATURE_SOURCES.filter((x) => x !== fs)) expect(text).not.toContain(featureSourceText(other));
      // A19: a replayed request reads the point-in-time replay table, never the card's online row.
      expect(text).toContain(featureObject(fs));
      for (const other of ["features.card_features", "features.replay_features"].filter((x) => x !== featureObject(fs))) {
        expect(text).not.toContain(other);
      }
      expect(text).not.toMatch(/live features|read at swipe time/);
    });
  }

  it("live mode: the reveal never calls a live read a mock fixture", async () => {
    const me = SNAP["GET /api/me"] as { status: number; body: Record<string, unknown> };
    const cases = SNAP["GET /api/cases hero"] as { status: number; body: Record<string, unknown> };
    const recorded = SNAP["GET /api/auth/hero"] as { status: number; body: { response: Record<string, unknown> } };
    installApi({
      "GET /api/me": { status: 200, body: { ...me.body, data_mode: "live" } },
      [`GET /api/cases/${hero.response.segment_code}`]: { status: 200, body: { ...cases.body, source: "fraud_ops.t4_offline_result", t4_run_id: "t4-20261020-9a35d0d" } },
      "GET /api/auth": { status: 200, body: { ...recorded.body, response: { ...recorded.body.response, feature_source: "replay" } } },
    });
    renderAt(`/auth/${HERO_ID}`);
    await screen.findByTestId("case-card");
    await userEvent.click(screen.getByText("Show data sources", { selector: "button" }));
    await waitFor(() => expect(document.querySelector(".src-tag.is-on")).not.toBeNull());
    const text = document.body.textContent ?? "";
    expect(text).toContain(featureSourceText("replay"));
    expect(text).not.toMatch(/mock/i);
  });

  it("never says live from on a replayed decision, a labeled outcome, or the cited figure (GAPS 2026-10-26 P1-8)", async () => {
    const me = SNAP["GET /api/me"] as { status: number; body: Record<string, unknown> };
    const recorded = SNAP["GET /api/auth/hero"] as { status: number; body: { response: Record<string, unknown> } };
    installApi({
      "GET /api/me": { status: 200, body: { ...me.body, data_mode: "live" } },
      "GET /api/auth": { status: 200, body: { ...recorded.body, response: { ...recorded.body.response, feature_source: "replay" } } },
    });
    renderAt(`/auth/${HERO_ID}`);
    await screen.findByTestId("case-card");
    await userEvent.click(screen.getByText("Show data sources", { selector: "button" }));
    await waitFor(() => expect(document.querySelector(".src-tag.is-on")).not.toBeNull());
    expect(document.body.textContent ?? "").not.toMatch(/live from Lakebase/i);
    expect(document.body.textContent ?? "").toMatch(/Routing from the replay,/);
    expect(document.querySelector('[data-testid="source-record"]')?.textContent ?? "").toMatch(/Outcome label, from Unity Catalog/);
  });

  it("primary action opens the comparison on this segment", async () => {
    const { router } = renderAt(`/auth/${HERO_ID}`);
    const primary = await screen.findByTestId("detail-primary");
    expect(primary).toHaveClass("dc-btn-primary");
    await userEvent.click(primary);
    await waitFor(() => expect(router.state.location.pathname).toBe("/comparison"));
    expect(router.state.location.search).toEqual({ segment: hero.response.segment_code });
  });
  it("a 404 shows a plain not found state at once: one fetch, no retry, no skeleton left up", async () => {
    const { calls } = installApi();
    const { router } = renderAt("/auth/999999999", { retry: retryQuery });
    const state = await screen.findByTestId("not-found");
    expect(state).toHaveTextContent("No authorization with id 999999999.");
    expect(screen.queryByLabelText("Loading the authorization")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(calls.filter((c) => c.path === "/api/auth/999999999")).toHaveLength(1);
    await userEvent.click(within(state).getByText("Back to the feed", { selector: "button" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  });

  it("an id that is not a number is not found without a request", async () => {
    const { calls } = installApi();
    renderAt("/auth/abc");
    expect(await screen.findByTestId("not-found")).toHaveTextContent("No authorization with id abc.");
    expect(calls.filter((c) => c.path.startsWith("/api/auth/"))).toHaveLength(0);
  });

  it("a failed cases read is a load failure, never 'not found' for the authorization", async () => {
    installApi({ [`GET /api/cases/${hero.response.segment_code}`]: { status: 404, body: { error: "not_found", detail: "no T4 test row" } } });
    renderAt(`/auth/${HERO_ID}`);
    expect(await screen.findByRole("alert")).toHaveTextContent("did not load");
    expect(screen.queryByTestId("not-found")).toBeNull();
  });

  it("retries only a gateway or warehouse wake (502 to 504) and a network failure, never a 4xx or a 500", () => {
    const e = (status: number) => new ApiError(status, "x", {});
    expect(retryQuery(0, e(404))).toBe(false);
    expect(retryQuery(0, e(403))).toBe(false);
    expect(retryQuery(0, e(500))).toBe(false);
    expect(retryQuery(0, e(502))).toBe(true);
    expect(retryQuery(0, e(504))).toBe(true);
    expect(retryQuery(0, e(503))).toBe(true);
    expect(retryQuery(2, e(503))).toBe(true);
    expect(retryQuery(3, e(503))).toBe(false);
    expect(retryQuery(0, new TypeError("network"))).toBe(true);
  });
});

describe("detail verdict", () => {
  it("keeps a space between the verdict and the issuer model's call (live audit 10/24 P2)", async () => {
    installApi();
    renderAt(`/auth/${HERO_ID}`);
    await screen.findByTestId("case-card");
    const verdict = document.querySelector(".ffd-verdict")?.textContent ?? "";
    expect(verdict).not.toMatch(/\.\S/);  // no "score.The"
    if (verdict.includes("would have")) expect(verdict).toMatch(/\. The issuer model would have/);
  });

  it("names the network score plus static rules when rules fired, as the decision line and the feed do (GAPS 2026-10-24 P1-5)", async () => {
    const recorded = SNAP["GET /api/auth/hero"] as { status: number; body: { context: Record<string, unknown>; response: Record<string, unknown> } };
    const ruled = (rules: string[]) => ({
      status: 200,
      body: { ...recorded.body, context: { ...recorded.body.context, rules_fired: rules }, response: { ...recorded.body.response, deciding_source: "network_di_rules", recommendation: "decline" } },
    });
    installApi({ "GET /api/auth": ruled(["cnp_high_amount"]) });
    const { unmount } = renderAt(`/auth/${HERO_ID}`);
    let verdict = (await screen.findByTestId("case-card")).querySelector(".ffd-verdict");
    expect(verdict).toHaveTextContent("Declined on the network score plus a static rule.");
    expect(verdict).not.toHaveTextContent("Declined on the network score.");
    expect(screen.getByTestId("case-card")).toHaveTextContent("the card-not-present high-amount rule");
    unmount();

    installApi({ "GET /api/auth": ruled(["cnp_high_amount", "digital_goods_cnp"]) });
    renderAt(`/auth/${HERO_ID}`);
    verdict = (await screen.findByTestId("case-card")).querySelector(".ffd-verdict");
    expect(verdict).toHaveTextContent("Declined on the network score plus static rules.");
  });

  it("keeps the network score alone when no rule fired", async () => {
    installApi();
    renderAt(`/auth/${HERO_ID}`);
    const verdict = (await screen.findByTestId("case-card")).querySelector(".ffd-verdict");
    expect(verdict).toHaveTextContent("Declined on the network score.");
    expect(verdict).not.toHaveTextContent("static");
  });
});
