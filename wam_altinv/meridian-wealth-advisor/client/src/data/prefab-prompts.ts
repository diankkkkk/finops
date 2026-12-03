// Pre-cached responses for the chat assistant's auto-click prompt chips.
//
// These are served instantly when a user clicks a chip (or types one of these
// prompts verbatim), bypassing the live model call. Free-typed prompts that
// don't match an entry here still hit /api/portfolio-chat and stream live.
//
// To refresh a cached response: send the prompt to the running endpoint and
// paste the assembled `delta` text into the matching `cached` field. e.g.:
//
//   curl -sN -X POST http://localhost:8000/api/portfolio-chat \
//     -H "Content-Type: application/json" \
//     -d '{"messages":[{"role":"user","content":"<the prompt>"}]}'
//
// Add new chip sets by adding a new key under PREFAB_PROMPTS (one set per
// chat surface). Lookup is case- and whitespace-insensitive.

export interface PrefabPrompt {
  prompt: string;
  cached: string;
}

export const PREFAB_PROMPTS: Record<string, PrefabPrompt[]> = {
  advisor: [
    {
      prompt: 'Which households have unreviewed or flagged trust documents?',
      cached: `**Three households need trust-document attention right now: Miller (unreviewed irrevocable trust), Whitfield (QTIP flagged Review Needed), and Nakamura (nascent grantor-trust documents).**

**The Miller Family** — UHNW, Chicago. A 56-page irrevocable trust has not been reviewed recently. The Clause Intelligence agent extracted the distribution (Article III §3.1), spendthrift (§3.2), and non-prudent-investor trustee-powers (Article VI §6.1) clauses; the trustee-powers language carries **Moderate investment risk**. Recommend a joint advisor / trust-officer review to refresh the distribution strategy.

**The Whitfield Family** — UHNW, Greenwich. The marital (QTIP) trust is flagged **Review Needed**: post-remarriage beneficiary interests require rebalancing, and the next generation is ready for a governance charter.

**The Nakamura Family** — UHNW, Palo Alto. A newly funded grantor trust (IDGT) has estate documents that are still nascent — formation gaps to close before the structure is complete.

**Heads Up**
Miller and Whitfield both warrant a joint advisor / trust-officer session this quarter. Nakamura is lower urgency but time-sensitive while the trust is newly funded.`,
    },
    {
      prompt: 'Summarize the Miller irrevocable trust — distribution and spendthrift clauses',
      cached: `**The Miller Family irrevocable trust concentrates discretion in the trustee, protects beneficiary interests with a spendthrift clause, and grants broad (non-prudent-investor) investment powers.**

Extracted by the Trust Clause Intelligence agent from the 56-page agreement:

- **Article III §3.1 — Discretionary Distributions.** The trustee holds discretion over distributions of income and principal to beneficiaries, guided by health, education, maintenance, and support (HEMS) standards.
- **Article III §3.2 — Spendthrift Provision.** Beneficiary interests are protected from creditors and cannot be assigned or pledged before distribution.
- **Article VI §6.1 — Trustee Powers.** Grants broad investment authority that departs from the prudent-investor default, permitting concentrated and alternative positions. Flagged **Moderate investment risk** — worth confirming the family's current risk posture aligns with these powers.

**Heads Up**
The §6.1 non-prudent-investor powers are the item to raise with the family and trust officer: they permit a more concentrated portfolio than a standard prudent-investor mandate, so the distribution strategy and investment policy should be reconciled during the recommended review.`,
    },
  ],
  portfolio: [
    {
      prompt: 'Which households have the most assets held away from Meridian Partners?',
      cached: `**The Castellano and Whitfield families hold the most away by dollar value; Delgado and Miller have the most actionable near-term consolidation opportunity.**

Held-away assets are family wealth not under Meridian Partners’ mandate — the core wallet-share opportunity.

| Household | Est. Total Wealth | Managed by Meridian | Held Away | Wallet Share |
|-----------|------------------:|--------------:|----------:|-------------:|
| Castellano | $240.0B | $3.1B | $236.9B | 1.3% |
| Whitfield | $18.5B | $6.1B | $12.4B | 33% |
| Nakamura | $4.2B | $820M | $3.38B | 20% |
| Abernathy | $640M | $410M | $230M | 64% |
| Miller | $498M | $312M | $186M | 62% |
| Delgado | $50M | $34M | $16M | 68% |

**Where to focus**
- **Miller** — ~$28M of the held-away balance is actively managed elsewhere and consolidatable alongside the trust review; wallet share already healthy at 62%.
- **Nakamura** — newly funded relationship (since 2021) at only 20% wallet share; large runway as the estate structure matures.
- **Castellano** — restricted relationship; any outreach is need-to-know and handled with discretion.

**Heads Up**
Castellano's held-away figure dwarfs the book but is governed by a restricted access tier — coordinate through the confidential advisory team before any consolidation conversation.`,
    },
    {
      prompt: 'Which households have the largest wallet-share growth opportunity?',
      cached: `**Nakamura and Whitfield offer the largest absolute wallet-share upside; Castellano is the largest by dollars but access-restricted.**

Wallet share = Meridian-managed assets ÷ estimated total family wealth. Low share against high total wealth = the biggest opportunity.

1. **Nakamura** — 20% share on $4.2B total wealth. Newly funded grantor trust and a relationship still maturing (since 2021); closing estate-formation gaps is the natural path to deepening.
2. **Whitfield** — 33% share on $18.5B. The QTIP review and a next-gen governance charter are the levers; a joint advisor / trust-officer session opens the door.
3. **Abernathy** — 64% share on $640M, but the estate is **in settlement** with inherited liquidity coming into motion — a reinvestment-plan conversation can capture new flows.
4. **Miller** — 62% share on $498M; ~$28M held-away consolidation plus the trust review.
5. **Delgado** — 68% share on $50M; elder-care funding and unused lending capacity are the growth angles.

**Heads Up**
Nakamura is the clearest compounding opportunity: large total wealth, low current share, and an active reason to engage (trust formation). Prioritize it for a structured wealth-transfer proposal.`,
    },
    {
      prompt: 'What is the status of the Whitfield marital/QTIP trust review and next-gen governance opportunity?',
      cached: `**The Whitfield marital (QTIP) trust is flagged Review Needed, and the next generation is ready for a governance charter — a joint advisor / trust-officer family-council session is the recommended next move.**

- **Marital (QTIP) trust — Review Needed.** Post-remarriage, competing beneficiary interests across the blended family need rebalancing so the surviving spouse's income interest and the remainder beneficiaries are properly reconciled.
- **Next-gen governance charter.** The rising generation is ready to be brought into a formal governance structure — a family-council charter that sets decision rights, education, and stewardship expectations.
- **Recommended action.** Convene a joint advisor / trust-officer family-council session to walk the QTIP restructure and stand up the governance charter together.

**Advisor context**
High-priority relationship: est. opportunity **$2.1B**, conversion likelihood **55%**, attrition risk **Low**.

**Heads Up**
Timing is favorable while attrition risk is low — schedule the family-council session this quarter to advance both the QTIP rebalancing and the governance charter before the next-gen transition accelerates.`,
    },
  ],
};

const cacheMap = new Map<string, string>(
  Object.values(PREFAB_PROMPTS)
    .flat()
    .map((p) => [normalize(p.prompt), p.cached])
);

function normalize(s: string): string {
  return s.trim().toLowerCase();
}

export function getCachedResponse(prompt: string): string | undefined {
  return cacheMap.get(normalize(prompt));
}
