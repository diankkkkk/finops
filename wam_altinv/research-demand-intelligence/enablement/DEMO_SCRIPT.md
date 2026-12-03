# Demo Script — Investment Research & Demand Intelligence

**Audience:** research/coverage desk leadership, CDO / data & analytics leadership,
sales leadership (WAM / AltInv).
**Length:** ~7 minutes (core), +3 for the governance + model-agnostic deep dive.
**Pre-reqs:** demo deployed and the daily refresh job has run so the hero alert is
fresh (see [../README.md](../README.md) → Setup). Open the app on the **Intelligence**
view, model selector set to a Claude endpoint.

---

## 0. Set the stage (30s)

> "Your research and coverage teams sit on something no external vendor can see —
> your firm's *own* executed client flow. But it almost never becomes forward signal.
> Demand rotations get spotted late, cross-sell whitespace is invisible, and a
> research note still takes an analyst hours. This is that flow, plus public
> filings, turned into a governed AI workspace — on Databricks, on data you already
> own."

Point out the top bar: identity (SSO), the **Terminal | Intelligence** toggle, and
the **model selector** — "every AI action here runs through whichever model we pick."

## 1. Ready before you log in — the hero alert (45s)

The workspace opens pre-populated. Expand the **priority alert**.

> "Before anyone logged in, a scheduled job flagged this: a covered industrial name
> with covenant-headroom compression, coinciding with three straight net-sell
> sessions in our client flow — and it's already drafted the note and the client
> alert."

Talking point: this is a **serverless Lakeflow job** pre-computing the moment — not a
dashboard someone has to go build.

## 2. Demand Intelligence — where demand is and where it's going (90s)

Land on **Demand intelligence**.

- Walk the **demand-by-asset-class** bars: "This is executed notional over the last
  90 days, with the trend vs. the prior window — real rotation, from our own trades."
- Point at the **forecast chart**: "This forward curve with confidence bands is
  `ai_forecast` — a Databricks AI Function, called in SQL. No separate ML pipeline."
- Show **flow concentration** by venue/region and client segment.
- Click **Generate demand brief** → a model writes a live "Where demand is / Flow
  concentration / Forward outlook / What to act on" brief.

> "That brief was written just now, grounded only on the governed numbers on screen."

## 3. Opportunities — the cross-sell payoff (75s)

Go to **Opportunities**.

- "Every client scored against its peers: the products it *should* trade but doesn't,
  a propensity score, peer penetration, and an estimated annual dollar opportunity —
  ranked." (`ai_query`, in SQL.)
- Select the top client → show rationale + peer penetration.
- Click **Draft outreach** → a model writes a short, specific outreach note grounded
  in that client's actual behavior.

## 4. Coverage & Filings — research in one click (90s)

Go to **Coverage & filings**.

- "The covered universe carries AI signal badges — tone, guidance direction,
  sentiment — scored from real 10-K/10-Q text with `ai_query` + `ai_analyze_sentiment`."
- Open the hero company deep-dive: show **cited findings** ("each links to the exact
  filing paragraph — Vector Search retrieval, no unsourced LLM output").
- Click **Generate note** → a full first-draft research note appears, house-style,
  with inline citations.

> "A first-draft note that took hours now takes seconds — and every claim is sourced."

## 5. Research Agent — ask it anything (45s)

Open the **Research Agent** (Genie).

- Ask: *"Which asset classes grew the most in the last 90 days?"* or click a
  suggestion chip.
- Show the answer, the **generated SQL**, and the result table/chart toggle.

> "That's AI/BI Genie over the same governed star schema — plain English to governed
> SQL, no BI ticket."

## 6. Governance — the CDO's question (60s)

Open **Governance**.

- Show the side-by-side: entitled research desk sees the full book with real names;
  the business-side view is **PII-masked and row-filtered** (the account table drops
  from the full book to a desk-restricted subset).

> "Same table, two readers. The masking and row filtering are real Unity Catalog
> functions enforced at the catalog — not something the app fakes. This is how the
> front office uses AI without the data leaving governance."

## 7. Model-agnostic close (30s)

Change the **model selector** to a different provider and re-generate a note or brief.

> "Every generative surface routes through AI Gateway, so the model is a swappable
> component — Claude today, something else tomorrow, no code change. One platform,
> one copy of the data, governed end to end."

---

## Quick reference — what to click

| Beat | Section | Action |
|------|---------|--------|
| Hero alert | Intelligence (top) | Expand priority alert |
| Demand | Demand intelligence | Read bars + forecast; **Generate demand brief** |
| Cross-sell | Opportunities | Select top client; **Draft outreach** |
| Research note | Coverage & filings | Open deep-dive; **Generate note** |
| Agent | Research Agent | Ask a question; reveal SQL |
| Governance | Governance | Compare entitled vs. governed |
| Model swap | Top bar | Change model; regenerate |

## Reset between runs

```bash
databricks bundle run research_demo_reset -t <target> -p <profile>   # full re-seed
databricks bundle run research_demo_refresh -t <target> -p <profile> # re-pin hero alert
```
