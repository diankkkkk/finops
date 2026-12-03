# Enablement assets

Everything an SA needs to run the **Meridian Partners — Wealth Advisor
Intelligence** demo.

| Asset | Where |
|-------|-------|
| **Pitch deck** | [`PITCH_DECK.md`](./PITCH_DECK.md) — Marp-compatible slide deck (problem → solution → AI story → architecture → value) |
| **Demo script** | [`../DEMO_SCRIPT.md`](../DEMO_SCRIPT.md) — screen-by-screen talk track with presenter notes |
| **Deployment runbook** | [`../DEPLOYMENT.md`](../DEPLOYMENT.md) — cloud-neutral end-to-end deploy |

## Rendering the pitch deck to slides

`PITCH_DECK.md` reads fine as a document, and renders to slides with
[Marp](https://marp.app/):

```bash
npx @marp-team/marp-cli enablement/PITCH_DECK.md -o deck.html   # HTML slides
npx @marp-team/marp-cli enablement/PITCH_DECK.md --pdf          # PDF
npx @marp-team/marp-cli enablement/PITCH_DECK.md --pptx         # PowerPoint
```

> All entities in these assets (Meridian Partners and its households) are
> **synthetic and fabricated** for illustration — no real client data or PII.
