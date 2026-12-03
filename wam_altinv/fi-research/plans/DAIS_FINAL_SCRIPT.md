# DAIS Stage Script — FI Research Intelligence

### "One Boeing credit story, one governed desk, one platform."

> **The whole demo in a sentence:** a single credit event — Boeing's downgrade — runs end-to-end
> across one fixed-income desk, on **one Databricks platform, one governed copy of the data** —
> from *"something broke"* to *"here's the trade"* — and every persona, agent, and model works off
> that same copy.
>
> **~10 minutes. Walk through everything — don't rush the clicks; the screens do the selling.**

---

## The arc — memorize this one line

**Detect → Why → Forward → Decide.**


|             | Screen                 | The human question              | Time |
| ----------- | ---------------------- | ------------------------------- | ---- |
| **Detect**  | Strategy Sentinel      | "What broke this morning?"      | 2:30 |
| **Why**     | Research Accelerator   | "Is it real, or noise?"         | 2:00 |
| **Forward** | Alt Signal Engine      | "Could we have seen it coming?" | 2:30 |
| **Decide**  | Portfolio Construction | "So what do we actually do?"    | 2:00 |


It's one analyst's morning, told as four moves. Boeing is the thread through all four.

## The Databricks throughline — say one, naturally, per screen

> One platform · Unity Catalog (governance, permissions, lineage) · Agent Bricks (MAS supervisor, Genie, Knowledge Assistant) · MLflow & Experiments · Lakeflow · **Lakebase** · Foundation Model APIs · Databricks Apps.

---

> **How to read this:** 🎙️ = what you *say* (beats, not a teleprompter — talk it). 🖱️ = the exact click.
> 🧱 = the Databricks point to drop while the screen animates. Keep lines short. Let pauses land.

---

## 0 · OPEN — Home (`/`) · ~0:30

- 🎙️ "A fixed-income desk runs on a pile of disconnected tools — a risk system, a research platform, a quant sandbox, a compliance system, a BI layer. Every one holds its own copy of the data, and every hand-off loses the lineage."
- 🎙️ "I'm going to show you one desk's morning — one credit name, Boeing — run end to end on **one platform, one governed copy of the data.**"
- 🖱️ Point to the framing strip: **"A configured workflow — not a packaged product."** Read the three chips: *a workflow you compose · your governed data · your context & models.*
- 🎙️ "This isn't a packaged app and it isn't a generic chatbot. It's a workflow this desk *assembled* — on their data, with their context and their models. You'd compose your own."
- 🖱️ Click the **Strategy Sentinel** card.
- 🧱 "Everything you'll see is a Databricks App — served right next to the data it runs on."

---

## 1 · DETECT — Strategy Sentinel (`/sentinel`) · ~2:30

*The risk analyst's morning. An agent has been watching all night.*

- 🎙️ "Continuous surveillance across every fixed-income strategy the desk runs — billions in AUM, checked every session by thresholds and agents against each client's investment guidelines. This morning, two came up red."

### Beat A — the duration breach: set the pain, then turn it

- 🎙️ *(the pain, first — make them feel the old way)* "Picture this morning **without** any of this. A report flags that a rates sleeve has drifted outside its duration band. Fine — but that's where the work *starts*. Someone now pulls the position files, reconciles what rolled off, figures out which trades caused it, sizes a corrective trade, writes the escalation. That's a morning. And only if someone's actually looking."
- 🖱️ Click **Run cascade**. Let the four agents resolve one by one (Drift Monitor → Constraint Checker → Root Cause Analyser → Escalation Drafter).
- 🎙️ *(the turn)* "Now watch. Any risk system can tell you duration's out of band — that's a threshold. What it can't normally do is tell you *why*, in business terms, and *what to do*. That's what these four agents do — they run the analyst's playbook end to end: detect the drift, tie it to the specific client guideline that's breached, trace it to three Treasuries that rolled off on May 18th, and draft the fix — buy $42 million of the 10-year to pull back inside the band. Diagnosis and prescription, in seconds."
- 🧱 *(point at the cascade header: "Supervisor orchestrates four agents on breach")* "This is a **supervisor agent** — Agent Bricks — orchestrating four specialists. And they're not reasoning in the abstract — each one runs **with the desk's context**: the actual book, the actual client guidelines, the actual lineage. Grounded, not guessing."
- 🖱️ Watch the **Audit trail** fill in lock-step on the right — one entry per agent step.
- 🖱️ Click **Submit** on the escalation memo (it flips to **Submitted**).
- 🎙️ "Regulated shop — nothing moves without two-person sign-off. The PM submits; it routes to Compliance for the checker."
- 🧱 *(the Lakebase moment — say this slowly)* "Here's the part that's usually broken. That approval normally lives in a *separate* compliance system, cut off from the data that justified it. Here it writes straight to **Lakebase** — a transactional Postgres database sitting right next to the lakehouse. So when the transaction happens, the decision and the evidence become **one record**. Compliance gets a single pane of glass — the breach, the diagnosis, the lineage, and the sign-off — and the audit trail builds *itself*."
- 🖱️ Click **Export for compliance** to show the audit record pulls straight out as a PDF.
- 🧱 Lakebase (maker-checker, transactional) · Unity Catalog lineage on every step.

### Beat B — the Boeing thread (this is what we follow for the rest of the demo)

- 🖱️ Click the **Boeing** strategy card.
- 🎙️ "Here's the more interesting one — and the thread for the rest of the demo. Boeing got downgraded, BBB- to BB+. It's now sub-investment-grade, and that breaches this client's IG-only mandate."
- 🖱️ Point to the **Boeing spread chart** (BA option-adjusted spread, with event markers).
- 🎙️ "Same supervisor, same four agents, same context — only now the breach is a fallen-angel downgrade, not a duration drift. It confirms how much exposure went sub-IG, across how many lots, traces the driver, and drafts the escalation. Same playbook, different breach — because the agents reason over *this desk's* governed tables, not a script."
- 🖱️ Run the cascade here too; let the audit trail fill and the memo draft.
- 🎙️ *(transition)* "So — we caught it. The first question any PM asks next: is this real, or is it just noise?"

---

## 2 · WHY — Research Accelerator (`/research`) · ~2:00

*The credit analyst's deep dive — confirm it against the filings.*

- 🎙️ "Boeing's already top of the watchlist, ranked by covenant stress. Here's how a credit analyst actually decides if a deterioration is real: it has to show up in three *independent* places. The financials — covenant headroom. The language — what management says on the calls and in the filings. And the market — the spread. Any one alone is noise. All three moving the same week is conviction. The slow part of the job is fusing them and being able to *defend* the call."
- 🖱️ Click **Generate the analyst justification — live**.
- 🎙️ "That's what the agent does — covenant headroom compressed, management tone gone negative, spread widened, all the same window — and it grounds *every* claim in the actual filing page it came from. You're not asked to trust a number; you click straight to the evidence."
- 🖱️ Click through the **Management Tone** tabs (8-K / 10-K / earnings) and the **Source Citations**.
- 🎙️ "Reading tone and events out of thousands of filings is the classic unstructured-data problem — and these are sensitive documents. The language models run *inside* the platform, the filings live in a Unity Catalog volume — so you get all that NLP and the documents never leave your governance."
- 🧱 Foundation Model APIs over filings in a UC Volume · permissions enforced at the catalog.
- 🖱️ Click **Draft Comms** — the credit-committee email writes itself, sources embedded.
- 🎙️ "And the last mile everyone underestimates: none of this matters until it's a committee-ready note someone acts on — and analysts burn hours on those. Drafted and cited in seconds."
- 🎙️ *(transition)* "So it's real. Now the question that funds an entire quant desk — could we have seen it coming?"

---

## 3 · FORWARD — Alternative Signal Engine (`/altsig`) · ~2:30

*The punchline: ~46 days of early warning.*

- 🎙️ "Filings and downgrades are *lagging* indicators. By the time Boeing files the bad 8-K or the agency cuts the rating, the spread's already blown out and you're trading with the crowd. But alt data — supplier credit stress, air-travel demand, safety sentiment — moves *first*."
- 🖱️ Point to the **alt-signal lead overlay** (blended signal vs. Boeing OAS).
- 🎙️ "Look at the lead. The blended alt-signal rose about **46 days** before *every one* of those spread blowouts. That window — the time to trim or hedge before everyone else reprices — is the entire reason a desk funds an alt-data program."

### Beat — it's *your* model, not a black box

- 🖱️ On the **Champion model** banner, click **View the notebook**, then **Champion in UC**.
- 🎙️ "Before anyone asks 'is this a black box?' — no. This is the desk's *own Python*. One click opens the training notebook; the certified winner is registered right there in Unity Catalog with its lineage. We don't touch your secret sauce — we run it at scale and let you compare."
- 🖱️ Click **Explain this recommendation**.
- 🎙️ "And the agent explains the pick in plain language — grounded in the run it's describing."
- 🎙️ "The next thing every quant says is 'did you just overfit one lucky config?' So we swept the whole grid — universe, lookback, objective. **Every run logged to MLflow as an experiment**, the winner certified as the champion. Reproducible, governed research — not a cherry-picked number."
- 🖱️ Click a row in the **Experiment Grid** — it lights up on the **Sharpe-vs-turnover frontier**.
- 🎙️ "Sharpe on its own is gameable — you can juice it with turnover you'd never actually trade. The frontier proves this is the best risk-adjusted return *inside* a realistic 15% turnover budget — and the equity curve shows it pulling ahead of the certified champion and the baseline right through the real Boeing event dates."

### Beat — institutional memory, queryable

- 🖱️ In **Research Memory**, click **Find models similar to the champion** — the list re-ranks by similarity.
- 🎙️ "The desk's memory is queryable. This is **Vector Search over our own run history** — start from the certified champion, instantly pull back every config similar in nature, ranked. Nobody's digging through old notebooks to remember what we already tried."
- 🖱️ Point to the **Boeing alt-data** section (supplier stress, air-travel, safety tone).
- 🎙️ "These vendor feeds are the operationally painful part — lots of vendors, formats, cadences, constantly breaking. **Lakeflow** lands them as governed Delta, on the same footing as the filings — so the quant researches signal instead of babysitting ingestion. And notice: the same signals are flagging fresh risk *today*."
- 🧱 Lakeflow pipelines · same Delta tables · same governance as everything else.

### Beat — ad-hoc Genie on your own governed data ("let me dig in myself")

- 🖱️ Click the **Datasets** tab. Under **Alt-Data Feeds**, check two cards: `**Travel Card Spend`** and `**Social & Professional Posts**`. Click **Create Genie Room** in the bar at the top.
- 🎙️ "An analyst doesn't always want a pre-built chart — sometimes they want to interrogate the data themselves. These are governed feeds the desk *already has permission to* — Unity Catalog decides who sees what. I pick the two I care about and spin up a **Genie Space** right here. No notebook, no copying IDs between tools."
- 🖱️ The **Genie Rooms** tab appears. **Ask the one question** (type it to show it's live, or click the **`Card spend & safety sentiment`** chip as the failsafe):
  > **"Did air-travel card spend and Boeing safety sentiment both weaken over the last 120 days?"**
- 🎙️ "Plain-language question, charted answer — and the **exact SQL** underneath, so it's reproducible in a notebook. Both signals — travel card spend and safety sentiment — turned bearish in the same weeks, *ahead* of the rating action. This is Genie on the two feeds I just picked, with *our* business context — not a generic chatbot reading the internet."
- 💡 *Reliable Genie beat — ask only this one. It uses exactly the two feeds in the scope chips (card spend + safety sentiment), so it stays consistent. Don't free-type off-topic questions on stage.*
- 🧱 Genie Space scoped to governed feeds · NL→SQL · permissions + lineage carried through.
- 🎙️ *(transition)* "So we saw it early. Now — what do we actually *do* with the position?"

---

## 4 · DECIDE — Portfolio Construction Agent (`/construction`) · ~2:00

*Turn the signal into a governed trade.*

- 🎙️ "Here's what the PM actually wrestles with: the decision was never just 'sell Boeing.' It's *what replaces it* — and what that does to risk, to rating, to concentration. A naïve tool just says 'exit.'"
- 🖱️ Point to the **problem statement**, in plain English (*"rebalance into a higher-rated peer basket…"*).
- 🎙️ "You state the problem in plain language. The agent derives the constraints — sector-neutral, rating at least A-, cut single-name risk — and solves it inside *your* governed bond universe. Same Define → Constrain → Solve → Validate → Explain pattern you'd point at any mandate; nothing's hard-coded to Boeing."
- 🖱️ Click across the **3 option cards** — hedge / peer-rotation / quality-ladder — then point to the **option-comparison radar**.
- 🎙️ "Three credible, institution-style paths from the same starting book. The radar makes the trade-offs obvious at a glance — the peer rotation wins on rating and concentration without blowing the turnover budget."
- 🖱️ Click the **recommended** peer-rotation option → the **active-weight bars** (sell BA, buy the basket) and the **stress tornado**.
- 🎙️ "It's solved the path into an actual factor-matched basket — sell Boeing, buy six higher-rated names — and stress-tested it: the rotation beats holding Boeing across every historical scenario, worst case flagged. The PM keeps the judgment call; the agent does the grind."
- 🖱️ Click **Construct this trade** → switch to the **Construct the trade** tab; run the optimizer through Define → Constrain → Solve → Validate → Explain.
- 🎙️ "And this is where it actually builds the trade — the optimizer runs on the option the PM picked, against the governed universe, with the constraints and lineage attached."
- 🖱️ Point to the one-pager → **Download PDF** / **Send to PM**.
- 🎙️ "Every input here is certified and UC-governed — and this trade links right back to the escalation memo that fired on the very first screen. **Detect, explain, forecast, decide — one closed loop, on the same data.** In most shops that's four tools and four teams emailing spreadsheets."
- 🧱 Certified, UC-governed inputs · closes the loop back to Sentinel.

---

## CLOSE · ~0:30

- 🎙️ "Step back. The real competitor here isn't another vendor — it's the **stitched-together stack**: a risk tool, a research platform, an NLP service, a quant sandbox, a compliance system, a BI layer — data copied between every one, lineage lost at every hop."
- 🎙️ "Everything you just watched — detect, explain, predict, decide — ran on **one governed copy of the data**. The risk analyst, the credit analyst, the quant, the PM, and compliance, all on the same lakehouse. That's the cost story, the speed story, and the compliance story — in a single sentence."
- 💡 *If they remember one thing, it's that last line. Land it and stop.*

---

## Cheat sheet — drop where it fits


| Pillar                           | The line                                                                                                                              |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| **One platform / collaboration** | "Every persona works off the same governed copy — no extracts, no silos."                                                             |
| **Unity Catalog**                | "Permissions, lineage, and certification on every input — the audit trail writes itself."                                             |
| **Agent Bricks**                 | "Supervisor agent orchestrates specialists *with the desk's context* (Sentinel); Genie for NL→SQL; Knowledge Assistant over filings." |
| **MLflow / Experiments**         | "Full config sweep logged as experiments; certified champion registered and backtested."                                              |
| **Lakeflow**                     | "Alt-data + filings ingested and governed as Delta pipelines."                                                                        |
| **Lakebase**                     | "Maker-checker approvals persisted transactionally — decision + evidence are one record; compliance's single pane of glass."          |
| **Foundation Model APIs**        | "Tone & event extraction off raw filings — documents never leave UC."                                                                 |
| **Genie Spaces**                 | "Spin one up on governed feeds you already have access to — NL→SQL, exact SQL underneath."                                            |
| **Databricks Apps**              | "This whole UI ships on the platform, next to the data."                                                                              |


## Stage-safety notes

- **Click order that always works:** Sentinel (Run cascade → Submit → Export) → Boeing card (Run cascade) → Research (Generate justification → tone tabs → Draft Comms) → AltSig (lead overlay → notebook/UC → Explain → Experiment Grid row → Find similar → Datasets: check 2 feeds → Create Genie Room → ask prompt) → Construction (3 options → recommended → Construct this trade → run stepper → one-pager).
- Agent moments **always show a ~1.5s "thinking" animation**, even on a cache hit — by design, stage-reliable.
- The **Genie room answers are genuinely live NL→SQL** against the governed feeds. Most other agent outputs are **MAS/KA-generated then cached** for reliability. The provenance badges in-UI are honest — don't oversell "live" where it says cached.
- **Charts are real Delta data** from Unity Catalog.
- There is **no longer a live supervisor chat box on Sentinel** — the supervisor story lives on the **Agent Cascade** ("Supervisor orchestrates four agents on breach"). Don't go looking for a chat input there.
- If a click misbehaves, **narrate the visual and move on** — the story carries it.

