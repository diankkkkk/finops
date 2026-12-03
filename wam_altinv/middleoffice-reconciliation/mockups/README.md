# Trade Reconciliation Dashboard — Design Explorations

Three standalone mockups at full design craft, each representing a defensible aesthetic direction for the middle-office trade-recon dashboard.

## Style 1: Bloomberg Terminal / High-Density
**File:** `style-1-terminal.html`

**Concept:** Professional trader terminal — amber on black, monospace throughout, visible gridlines, flat chrome, high information density. The classic ops console feel from Bloomberg, Refinitiv, legacy systems. Embraces the tooling, not the aesthetics.

**Distinctive choice:** Monospace type stack everywhere (no serif/sans switching). Grid lines are visible structure, not noise. Zero rounded corners. This is *not* trying to look modern — it's deliberately retro-terminal, and that's the point.

---

## Style 2: Light Institutional / Prime Broker Report
**File:** `style-2-lightreport.html`

**Concept:** Refined light theme as if printed from a private-banking tearsheet. Serif body (EB Garamond), editorial hierarchy, generous whitespace, soft shadows. Treats the dashboard as a published document, not a live app. Proves the same content reads credibly in light.

**Distinctive choice:** Warm off-white ground (#f8f7f3) + deep teal accent (#2c5f7a). Editorial typography (serif for running text, tabular data in monospace). Printed-document color palette feels intentional and dated-on-purpose — not a modern light theme, but a specific institutional one.

---

## Style 3: Modern Fintech / Elevated
**File:** `style-3-fintech.html`

**Concept:** Premium SaaS analytics product. Deep indigo ground, bright teal accent (different hue family from the current glacier blue), softer rounded cards, gradient accents, more expressive data-viz, purposeful hover interactions. A contemporary premium aesthetic.

**Distinctive choice:** Deep indigo ground (#1a1730) with vibrant teal (#06b6d4), creating visual distance from the current glacier-blue app. Cards are rounded, layered, and respond to hover. Charts use gradients and smooth animations. This is the "new normal" fintech look — but intentional and not generic.

---

## What Each Covers

All three mockups contain the same UI surface:
- Header with title, business date, source feeds
- KPI strip (8 cards: Total, Reconciled, Breaks, High Sev, Pending, Notional, Breaking Notional, STP)
- Pod-risk distribution (beeswarm-style dots with outliers labeled)
- 3σ failure-rate control chart (bars with spike outliers)
- Settlement readiness (4 currencies, resource bars)
- Trade blotter (6 rows of realistic fake trades)
- Expanded break detail (6 reconciliation checks, field-diff table, next-best-action)

Realistic content: TRD-20260911-00273, AAPL/USDJPY/CDS-ITRX-5Y, pods like Meridian-RVF-04, counterparties CP06, notional in millions.

---

## Opening the Mockups

Each file is fully self-contained (no CDN links, fonts embedded as data URIs where needed, inline CSS). Open directly in a browser:

```bash
open mockups/style-1-terminal.html
open mockups/style-2-lightreport.html
open mockups/style-3-fintech.html
```

Or copy a file path and paste into Arc.
