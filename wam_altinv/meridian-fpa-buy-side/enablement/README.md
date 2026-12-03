# Enablement assets

Everything another SA needs to pick up and run the Meridian FP&A (buy-side) demo.

| Asset | Location | Status |
|-------|----------|--------|
| **Pitch deck** | [`PITCH_DECK.md`](PITCH_DECK.md) — slide-by-slide narrative (source for a `.pptx` / Google Slides deck) | ✅ in repo |
| **Demo script** | [`../DEMO_SCRIPT.md`](../DEMO_SCRIPT.md) — full talk track, tab-by-tab, with the one-line thesis and close | ✅ in repo |
| **Demo video** | _add the recording URL below_ | ⏳ link to add |

## Pitch deck
`PITCH_DECK.md` is the pitch, one `##` heading per slide — ready to paste into Google Slides or
PowerPoint. When a rendered deck is uploaded, add its link at the top of that file and in the row
above.

## Demo script
`DEMO_SCRIPT.md` (repo root) is the run-of-show: the scenario, the one-line thesis, a tab-by-tab
walkthrough (Command Center → Financials → Forecast & Scenarios → Investor Day → Ask Meridian →
Autonomous Finance), talk-track quotes, and the close. It also lists how to reset the write-back
demos between runs.

## Demo video
**Recording:** _paste the video URL here (e.g. Google Drive / Vidyard / Loom)._

Suggested ~6-minute cut, following `DEMO_SCRIPT.md`:
1. Command Center — the morning view (health score, KPIs, Morning Brief)
2. Financials — expand a P&L line → why it moved + governed driver assumptions
3. Forecast & Scenarios — reforecast a metric, then draft the board brief
4. Investor Day Studio — Prep Investor Day → the assembled board document → sign-off
5. Ask Meridian — one live Genie question (shows the generated SQL)
6. Autonomous Finance — approve an agent proposal → it lands in the governed decision log

## Running the demo
- **Deploy:** [`../setup/README.md`](../setup/README.md) — one-command idempotent setup/teardown.
- **Talk track:** [`../DEMO_SCRIPT.md`](../DEMO_SCRIPT.md).
