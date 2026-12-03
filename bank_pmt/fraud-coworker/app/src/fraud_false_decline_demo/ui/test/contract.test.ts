import { describe, expect, it } from "vitest";

import { MODEL_FEATURES, featureLabel, featureValue, hasPlainWords, plainReason, scoreText, splitTrail } from "@/lib/contract";

// GAPS 2026-10-22 P1-9: no model feature reaches the case card as a raw name or an encoded value.
// MODEL_FEATURES is held to src/features/definitions.py by app/tests/test_feature_words.py.
describe("plain words for every model feature", () => {
  it.each(MODEL_FEATURES)("%s has a plain line, a desk label and a decoded value", (f) => {
    expect(hasPlainWords(f)).toBe(true);
    for (const direction of ["lowers_risk", "raises_risk"]) {
      const line = plainReason(f, 1, direction);
      expect(line).not.toContain("_");
      expect(line).not.toMatch(/\b(lowers|raises) risk\.$/);
    }
    expect(featureLabel(f)).not.toContain("_");
  });

  it("decodes the integer encodings instead of printing the code", () => {
    expect(featureValue("mcc_group", 0)).toBe("travel");
    expect(featureValue("mcc_group", 3)).toBe("general retail");
    expect(featureValue("payment_channel", 2)).toBe("on mobile");
    expect(featureValue("hour_of_day_local", 21)).toBe("21:00");
    expect(plainReason("mcc_group", 0, "lowers_risk")).toBe("A travel purchase, a lower-risk merchant type.");
    expect(plainReason("amount_sum_24h", 812.5, "lowers_risk")).toBe("Normal spend in the last 24 hours.");
  });

  it("an unmapped feature still falls back, and the coverage check sees it", () => {
    expect(hasPlainWords("not_a_feature")).toBe(false);
  });
});

// GAPS 2026-10-22 P1-8: the issuer model's 0.11 printed as a bare "0" next to the network's 705.
describe("scoreText", () => {
  it("never prints a positive score as 0", () => {
    expect(scoreText(0.11)).toBe("<1");
    expect(scoreText(0.49)).toBe("<1");
    expect(scoreText(0.5)).toBe("1");
    expect(scoreText(705.2)).toBe("705");
    expect(scoreText(0)).toBe("0");
    expect(scoreText(1200)).toBe("999");
  });
});

// GAPS 2026-10-22 P2-19: amount features print through the shared money formatter.
describe("amount features", () => {
  it("formats spend and averages as money in the authorization's currency", () => {
    expect(featureValue("amount_sum_24h", 1219.93)).toBe("$1,219.93");
    expect(featureValue("avg_amount_30d", 95.5, "EUR")).toBe("€95.50");
    expect(featureValue("amount_requested", 842, "EUR")).toBe("€842.00");
    expect(featureValue("txn_count_24h", 3)).toBe("3");
  });
});

// GAPS 2026-10-22 P2-16: the proposal's trail column carries the thread's earlier runs.
describe("splitTrail", () => {
  const t = (...events: string[]) => events.map((event, i) => ({ seq: i + 1, event }));
  it("keeps the run that recorded the proposal, and everything after it", () => {
    const { current, earlier } = splitTrail(t("no_change", "metrics_read", "replay_run", "no_change", "metrics_read", "card_drafted", "proposal_recorded", "analyst_approved"));
    expect(current.map((x) => x.seq)).toEqual([5, 6, 7, 8]);
    expect(earlier.map((x) => x.seq)).toEqual([1, 2, 3, 4]);
  });
  it("leaves a one-run trail whole", () => {
    expect(splitTrail(t("segment_metrics_read", "replay_computed", "proposal_drafted")).earlier).toEqual([]);
    expect(splitTrail(t("replay_run", "proposal_recorded")).current).toHaveLength(2);
  });
});
