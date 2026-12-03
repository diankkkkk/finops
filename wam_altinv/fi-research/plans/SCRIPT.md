# DAIS Demo Script — FI Research Intelligence

> **One idea:** a single Boeing credit story runs end-to-end on **one Databricks platform** —
> from "something broke" to "here's the fix" — with governed data, agents, and ML the whole way.
> **~10 min.** Each screen = a beat in the story. Keep lines short; let the screen do the work.

**The arc (memorize this):**
**Detect → Why → Forward → Decide**
Sentinel (a breach fires) → Research (why it's real) → Alt Signal (we saw it coming) → Construction (the fix).

**Timing budget (glance at the clock at each hand-off):**
| Beat | Screen | Target | Running |
|---|---|---|---|
| Open | Home | 0:30 | 0:30 |
| Detect | Sentinel | 2:30 | 3:00 |
| Why | Research | 2:00 | 5:00 |
| Forward | Alt Signal | 2:30 | 7:30 |
| Decide | Construction | 2:00 | 9:30 |
| Close | — | 0:30 | 10:00 |

**The Databricks throughline (say once per screen, naturally):**
One platform · Unity Catalog governance · Agent Bricks · MLflow · Lakeflow/SDP · Lakebase · Apps.

---

> **How to read this:** 🎙️ = what you *say* (the story — talk it, don't read it). 🖱️ = what you *click*.
> 🧱 = the Databricks point to drop while it animates. The narration is written to flow; make it yours.

## 0 · Open — Home (`/`)
- 🎙️ "Fixed income desks run on a pile of disconnected tools — a risk system, a research platform, a quant sandbox, a compliance system, a BI layer — all passing copies of data between each other. I want to show you a single credit story — Boeing — run end to end, on one platform, on one governed copy of the data."
- 🖱️ Click the **Strategy Sentinel** card.
- 🧱 "Everything you'll see is a Databricks App, served right next to the data it runs on."

---

## 1 · DETECT — Strategy Sentinel (`/sentinel`) · ~2:30
*The story opens on a risk analyst's morning.*

- 🎙️ "This is continuous surveillance across every fixed-income strategy we run — billions in AUM, checked every session by an agent. Two of them came up red this morning."

**Beat A — the duration breach (set the pain, then the turn):**
- 🎙️ *(set the pain first)* "Let me start with what this morning looks like **today**, without any of this. An overnight report flags that a government-rates sleeve has drifted outside its duration band. Okay — but that's where the real work starts. An analyst now has to pull the position files, reconcile what matured or rolled off, work out which trades caused the drift, size a corrective trade, and write up the escalation. That's a morning of work, and it only happens if someone's actually looking."
- 🖱️ Click **Run cascade** → the four agents resolve in sequence.
- 🎙️ *(the turn)* "Now watch. Any risk system can tell you duration is out of band — that's just a threshold. What it *can't* normally do is tell you why, in business terms, and what to do about it. But that's exactly what these agents do — they run the analyst's playbook. The Drift Monitor detects it, the Constraint Checker ties it to the specific client guideline, the Root Cause agent traces it to three Treasuries that rolled off on May 18th — summing a third of a year of duration — and the last agent drafts the fix: buy $42 million of the 10-year to pull us back inside the band. Detection, diagnosis, and the actual prescription — in seconds."
- 🖱️ Click **Draft the escalation memo — live**, then **Approve & route**. *(Optional: flip the **Compliance View** toggle to show maker-checker + audit trail.)*
- 🎙️ "And because this is a regulated shop, nothing moves without two-person sign-off. Normally that approval lives in a *separate* compliance system, cut off from the data that justified it. Here it writes straight to Lakebase — an operational database sitting right next to the lakehouse — so the decision and the evidence are one record, and the audit trail builds itself."
- 🧱 Lakebase (maker-checker) · Unity Catalog lineage on every step.

**Beat B — the Boeing thread (this is where the story turns):**
- 🖱️ Click the **Boeing** strategy card (IG-only mandate breach).
- 🎙️ "Here's the more interesting one, and it's the thread we'll follow for the rest of the demo. Boeing was downgraded — BBB- to BB+. It's now sub-investment-grade, and that breaches this client's IG-only mandate."
- 🖱️ In the **supervisor chat** (right), ask: *"How much Boeing exposure is sub-investment-grade, and across how many lots?"*
- 🎙️ "And this is the difference between a dashboard and an analyst you can actually talk to. A dashboard only answers what someone pre-built. Here the PM just asks — in plain English — and gets a grounded answer straight off the book. No ticket to the data team, no waiting. That's a live agent reasoning over governed tables."
- 🧱 Live Agent Bricks supervisor — genuinely live, not canned.
- 🎙️ *(transition)* "So we've caught it. The obvious question any PM asks next: is this real, or is it just noise?"

---

## 2 · WHY — Research Accelerator (`/research`) · ~2:00
*Now the credit analyst's deep dive — confirm it against the filings.*

- 🎙️ "Boeing's already sitting at the top of the watchlist, ranked by covenant stress. Now, here's how a credit analyst actually thinks about whether a deterioration is real: it has to show up in three *independent* places. The financials — covenant headroom. The language — what management says on the calls and in the filings. And the market — the spread. Any one alone is noise. All three moving together, in the same window, is conviction. The slow part of the job is fusing those three and being able to *defend* the call."
- 🖱️ Click **Generate the analyst justification — live**.
- 🎙️ "That's what the agent does here — covenant headroom compressed, management tone turned negative, spread widened, all the same week — and it grounds every single claim in the actual filing page it came from. So this isn't a number you're asked to trust; you can click straight to the evidence."
- 🖱️ Click through the **Management Tone** tabs (8-K / 10-K / earnings) and the **Source Citations**.
- 🎙️ "And reading tone and events out of thousands of filings is the classic unstructured-data problem — plus these are sensitive documents. Because the language models run *inside* the platform and the filings live in a Unity Catalog volume, you get all of that NLP without the documents ever leaving your governance."
- 🧱 Foundation Model APIs over filings in a UC Volume.
- 🖱️ Click **Draft Comms** → the credit-committee email writes itself, sources embedded.
- 🎙️ "And the last mile everyone underestimates — none of this matters until it's a committee-ready note someone acts on, and analysts burn hours writing those. Drafted and cited in seconds. *(transition)* So we've confirmed it's real. But could we have seen it coming?"

---

## 3 · FORWARD — Alternative Signal Engine (`/altsig`) · ~2:30
*The punchline: we could have seen it ~46 days early.*

- 🎙️ "This is the punchline. Filings and rating downgrades are *lagging* indicators — by the time Boeing files the bad 8-K or the agency cuts the rating, the spread has already blown out and you're trading with the crowd. But alt data — supplier credit stress, air-travel demand, safety sentiment — moves *first*."
- 🖱️ Point to the **Alt-signal lead overlay**.
- 🎙️ "Look at this. The blended alt-signal rose about 46 days before *every one* of those spread blowouts. That 46-day window is the entire reason a quant desk funds an alt-data program — it's the time you get to trim or hedge before everyone else reprices."
- 🖱️ On the **Champion model** banner, click **View the notebook** *(and **Champion in UC**)*, then **Explain this recommendation**.
- 🎙️ "And before anyone asks 'is this a black box?' — no. This is *your* model, the desk's own Python. One click opens the training notebook; the certified winner is registered right there in Unity Catalog. We don't change your secret sauce — we run it at scale and let you compare."
- 🎙️ "The other thing any quant says is 'did you just overfit one lucky config?' So — we swept the whole configuration grid: universe, lookback, objective. Every run logged to MLflow, the winner certified as the champion model. Reproducible, governed research — not a cherry-picked number."
- 🖱️ In **Research Memory**, click **Find models similar to the champion** — the list re-ranks by similarity.
- 🎙️ "And the desk's institutional memory is queryable. This is Vector Search over our *own* run history — I start from the certified champion and instantly pull back every config that's similar in nature, ranked. No one's digging through old notebooks to remember what we already tried."
- 🖱️ Point to the **Sharpe-vs-turnover frontier** and the **backtest equity curve**; click a row in the **Experiment Grid** to light it up on the frontier.
- 🎙️ "And Sharpe on its own is gameable — you can juice it with turnover you'd never actually trade. The frontier proves this is the best risk-adjusted return *within* a realistic 15% turnover budget, and the equity curve shows it pulling ahead of the certified champion and the baseline right through the real Boeing event dates."
- 🖱️ Point to the **Boeing alt-data** section (supplier stress, air-travel, safety tone).
- 🎙️ "These vendor feeds are the operationally painful part — lots of vendors, formats, cadences, constantly breaking. Lakeflow pipelines land them as governed Delta on the same footing as the filings, so the quant researches signal instead of babysitting ingestion. And notice — the same signals are flagging fresh risk today."
- 🧱 Lakeflow / SDP pipelines · same Delta tables, same governance.

**Beat — ad-hoc Genie on your own data (the "I want to dig in myself" moment):**
- 🖱️ Click the **Datasets** tab → under **Alt-Data Feeds**, check two cards: **`Travel Card Spend`** and **`Social & Professional Posts`** → click **Create Genie Room** in the bar at the top.
- 🎙️ "An analyst doesn't always want a pre-built view — they want to interrogate the data themselves. These are governed feeds the desk *already has access to*. I pick the two I care about and spin up a Genie room right here — no notebook, no copying IDs between dashboards."
- 🖱️ In the new **Genie Rooms** tab, ask the first suggested prompt: *"Did air-travel card spend weaken before Boeing's credit spread widened over the last 120 days?"*
- 🎙️ "Plain-language question, charted answer — and the exact SQL underneath, so it's reproducible in a notebook. This is Genie on *our* governed tables, with *our* business context, not a generic chatbot." *(Optional 2nd prompt: the safety-sentiment-by-topic one.)*
- 🎙️ *(transition)* "So we saw it early. Now — what do we actually *do* with the position?"

---

## 4 · DECIDE — Portfolio Construction Agent (`/construction`) · ~2:00
*Turn the signal into a governed trade.*

- 🎙️ "Here's the thing the PM actually wrestles with: the decision was never just 'sell Boeing.' It's *what replaces it*, and what that does to risk, to rating, to concentration. A naïve tool just says 'exit.'"
- 🖱️ Point to the **problem statement** — stated in plain English ("rebalance into a higher-rated peer basket…").
- 🎙️ "You state the problem in plain language. The agent derives the constraints — sector-neutral, rating at least A-, cut single-name risk — and solves it inside *your* governed bond universe. Same Define → Constrain → Solve → Validate → Explain pattern you'd point at any mandate; nothing about it is hard-coded to Boeing."
- 🖱️ Click across the **3 option cards** — hedge / peer-rotation / quality-ladder — then point to the **option-comparison radar**.
- 🎙️ "It lays out three credible, institution-style paths from the same starting book — and the radar makes the trade-offs obvious at a glance: the peer rotation wins on rating and concentration without blowing the turnover budget."
- 🖱️ Click the **recommended** peer-rotation option → **active-weight bars** (sell BA, buy the basket) + **stress tornado**.
- 🎙️ "It's solved the recommended path into an actual factor-matched basket — you can see it sell Boeing and buy six higher-rated names — and stress-tested it: the rotation beats holding Boeing across every historical scenario, worst case flagged. The PM keeps the judgment call; the agent does the grind. Decision support, not a black box."
- 🎙️ "And every input here is certified and governed — this trade links right back to the escalation memo that fired on the very first screen. Detect, explain, forecast, decide — one closed loop, on the same data. In most shops that's four tools and four teams emailing spreadsheets."
- 🧱 Certified, UC-governed inputs · closes the loop back to Sentinel.

---

## Close · ~0:30
- 🎙️ "So step back. The real competitor here isn't another vendor — it's the stitched-together stack: a risk tool, a research platform, an NLP service, a quant sandbox, a compliance system, a BI layer, with data copied between every one of them and lineage lost at every hop."
- 🎙️ "Everything you just watched — detect, explain, predict, decide — ran on **one governed copy of the data**. The data scientist, the PM, the risk officer, and compliance all working off the same lakehouse. That's the cost story, the speed story, and the compliance story, in a single sentence."
- 💡 *If they remember one thing, make it that last line.*

---

## Cheat sheet — drop these where they fit
| Pillar | The line |
|---|---|
| **One platform / collaboration** | "Every persona works off the same governed data — no extracts, no silos." |
| **Unity Catalog** | "Lineage + certification on every input; the audit trail writes itself." |
| **Agent Bricks** | "MAS supervisor (Sentinel), Genie (NL→SQL), Knowledge Assistant (filings)." |
| **MLflow** | "Full configuration sweep logged, certified champion registered + backtested." |
| **Lakeflow / SDP** | "Alt-data + filings ingested and processed as governed Delta pipelines." |
| **Lakebase** | "Maker-checker approvals persisted transactionally." |
| **Foundation Model APIs** | "NLP tone/event extraction straight off raw filings." |
| **Databricks Apps** | "This UI ships on the platform, next to the data." |

## Stage-safety notes
- Agent moments **always show a ~1.5s 'thinking' animation**, even on a cache hit — that's by design (stage-reliable).
- The **Sentinel supervisor chat is genuinely live**; most other agent outputs are **MAS/KA/Genie-generated, cached** for reliability. Provenance badges in-UI are honest — don't oversell "live" where it says cached.
- Charts are **real Delta data** from Unity Catalog.
- If a click misbehaves, just narrate the visual and move on — the story carries it.
