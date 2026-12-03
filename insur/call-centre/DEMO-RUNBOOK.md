# Demo Runbook — Agentic Claims Call Centre

A one-page guide to running the demo. ~7 minutes end to end.

**Open this:** your deployed app URL (the `databricks apps deploy` command prints it; it
looks like `https://callcentre-console-<id>.<region>.databricksapps.com`).
(Log in with Databricks SSO. If the layout looks odd, hard-refresh: **Cmd/Ctrl+Shift+R** —
the browser sometimes caches an old version.)

---

## The one-sentence pitch

> A claims call comes in. The console doesn't know who's calling — until the handler
> verifies them, at which point a full Customer 360 and history appear. As the customer
> talks, AI agents read each line and surface **cited, guardrailed next-best-action cards**
> to the handler in real time. Everything the AI does is explainable and logged.

## What's on screen (3 columns)

| Left | Centre | Right |
|---|---|---|
| **Customer 360** — profile, policies, claims, and a cross-channel history timeline | **Live transcript** — the call, with a sentiment meter and risk flags | **Next best action** — the AI suggestion cards, plus an "ask the assistant" box |

---

## How to run it

1. **Pick a call** from the dropdown (top left). Start with **Scenario 3 — Settlement chase
   + financial hardship**. It's the strongest.
2. Press **▶ Start call**.
3. Let it play. It reveals at conversational pace (~4–5 min). You can **⏸ Pause** any time
   to talk over a moment, or **↺ Reset** to restart.
4. To show a second angle, Reset → pick **Scenario 2** (the upsell/product one).

That's the whole mechanic. Everything else is just knowing where to point.

---

## The 4 moments to point at

### 1. "It doesn't know who's calling yet" → then it does
At the start, the left panel says **Unverified caller** — only the channel, nothing
personal. As the customer gives their name, postcode and address, the panel **flashes and
fills in**: name, policies, claims, and a 5–6 entry history across calls/chats/emails.

> *Say:* "Notice it knew nothing until identity was confirmed — then the full 360 and
> history appear. That's the C360, and it's how you stop customers repeating themselves."

### 2. The suggestion cards (right column)
As the customer speaks, cards appear. Each has a **type**, a **confidence score**, and a
**cited policy clause** (e.g. `EOW 2.1`). Three colours:
- **green** = resolution (answer the customer's question)
- **purple** = product suggestion
- **amber** = risk prompt (internal guidance for the handler)

> *Say:* "The AI isn't just chatting — every card cites the exact policy clause it's based
> on. Nothing is invented."

### 3. ⭐ The vulnerability warning — the moment that lands (Scenario 3)
Karen mentions she's lost her job. A **red flag** appears in the transcript header, and
when she later asks about her renewal, a product card appears **with an amber advisory**:
*"Customer shows signs of financial hardship — consider whether a product discussion is
appropriate now."*

Click **Why?** on that card → a panel shows the AI's reasoning, the options it weighed, and
the guardrail that fired. Then click **Dismiss**.

> *Say:* "This is the heart of it. The AI spotted vulnerability, **didn't block the human**,
> but advised caution — and the handler's decision is logged. That's Consumer Duty:
> AI advises, human decides, everything is auditable."

### 4. Supervisor view (top-right button)
Click **Supervisor view**. Tables show what was suggested, what the handler did, which
guardrails fired, and decision latency.

> *Say:* "Same platform, two speeds — real-time for the handler, analytics for the
> supervisor, on one governed lakehouse."

**Bonus:** the **Ask the assistant** box (bottom right) — type
*"is trace and access covered and what's the limit?"* → it answers in a few seconds,
citing the clause. Good for an unscripted "ask it anything" moment.

---

## The four scenarios (if asked)

| Scenario | Shows |
|---|---|
| 1 — Escape of water | C360 continuity; **no product pitching** during a service failure (a guardrail) |
| 2 — Storm damage | A clean product recommendation, grounded in the customer's own history |
| 3 — Hardship ⭐ | The vulnerability warning — the best moment |
| 4 — Suspicious claim | Fraud signals detected internally; the customer can't tell |

---

## If someone asks the hard questions

- **"Is this really live/streaming?"** The demo replays a scripted call so it's repeatable,
  but the AI enrichment is genuinely running — real Claude models reading each line. There's
  also a real Structured Streaming pipeline behind it (`streaming/`) if they want the
  technical version.
- **"What models?"** Claude Haiku 4.5 for the fast per-line reads, Claude Sonnet 5 for the
  recommendation wording — both on Databricks Foundation Model APIs. Retrieval is Databricks
  Vector Search over the policy wordings.
- **"Is the data real?"** No — fully synthetic, fictional insurer ("Northbrook"). Safe to show
  anyone.
- **"Can we point it at our data?"** Yes — the whole thing runs on standard Databricks
  (Unity Catalog, Vector Search, Model Serving, Lakebase, Apps). That's the point.

---

## If it misbehaves

- **Blank/odd layout** → hard-refresh (Cmd/Ctrl+Shift+R).
- **Cards slow to appear** → normal; each is a real model call, a couple of seconds.
- **Nothing loads at all** → the underlying SQL warehouse may be asleep; wait ~30s and
  refresh, it wakes on first query.
- Ping Anton if the app itself is down.

---

*Full detail: `README.md`. Demo script: `README.md` → "Demo script (5 minutes)".*
