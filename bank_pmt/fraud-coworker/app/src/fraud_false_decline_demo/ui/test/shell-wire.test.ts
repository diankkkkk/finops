import { describe, expect, it } from "vitest";
import { normalizeQueue, normalizeStandup } from "@/lib/shell-api";

describe("FB wire shapes", () => {
  it("maps standup sentences to business-case lines with sources", () => {
    const out = normalizeStandup({ sentences: [
      { text: "I have watched 1,159 authorizations in this feed run, under routing version 1.", source: "fraud_ops.feed_event" },
      { text: "Good 5+ year cardholders on cross-border travel are the ones getting hurt: today's routing declines 12.8% of them.", source: "fraud_ops.gate_run T4" },
      { text: "I drafted one change for 3 segments: Route 5+ year cardholders on cross-border travel to the issuer model.", source: "fraud_ops.routing_proposal" },
      { text: "Replayed over the last 15 days, it approves 2,101 more good customers and keeps $65,602.42 in interchange.", source: "replay" },
      { text: "It needs your approval. Nothing changes until a person approves it.", source: "fraud_ops.routing_proposal" },
    ] });
    expect(out?.lines.map((l) => l.kind)).toEqual(["watched", "hurt", "proposal", "money", "ask"]);
    expect(out?.lines.every((l) => l.source)).toBe(true);
  });
  it("keeps an already-normalized standup and handles null", () => {
    expect(normalizeStandup(null)).toBeNull();
    const lines = [{ kind: "ask" as const, text: "x", source: "s" }];
    expect(normalizeStandup({ lines })?.lines).toEqual(lines);
  });
  it("maps flat queue action fields to one action", () => {
    const q = normalizeQueue({ items: [{ kind: "proposal", id: "p", title: "t", detail: "d", source: "s",
      action_label: "Review the change", action_href: "/proposals" }] });
    expect(q?.items[0].action).toEqual({ label: "Review the change", to: "/proposals" });
  });
});
