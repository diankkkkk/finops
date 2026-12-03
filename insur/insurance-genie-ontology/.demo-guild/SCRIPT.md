# Insurance Genie Ontology — Demo Script

> **Audience:** Databricks SAs presenting to P&C insurance data and analytics leaders, actuarial/underwriting leadership, and enterprise architects.
> **Format:** ~5-minute live walkthrough of a deployed Databricks App. The app is the demo surface — no slides.
> **Pre-flight:** Confirm the warehouse is warm (`/api/health`), run the warmup endpoint, and verify the Genie A/B cache is populated. Confirm all governed Pages are in **Published** state in Discover.

---

## The Spine

The entire demo turns on **one question**:

> *"What was our loss ratio for Commercial General Liability, accident year 2025?"*

That question has **at least six defensible answers** from the same underlying data. The demo shows why, then shows the fix — live, with no hard-coded numbers anywhere.

---

## Step 1 — Cold Open: "The Problem" Tab (~60 seconds)

**What to show:** Open the app directly on the **"The Problem"** tab (tab 2). The screen shows a set of toggles — loss basis, LAE treatment, reinsurance, time basis, catastrophe treatment, large-loss capping — and a headline loss ratio that changes as you flip them.

**What to say:**

> "Simple question — what was our loss ratio for Commercial General Liability, accident year 2025?"

Flip two or three toggles slowly. Let the number change visibly — from something in the low teens to something in the fifties.

> "Every one of these numbers is defensible. A different team, a different tool, a different quarter would give you any of them and be able to justify it. The spread is nearly five times. One of these gets someone promoted; one gets someone fired."

Then pause.

> "And notice — we haven't mentioned AI yet. The ambiguity existed before anyone wrote a line of SQL. This is a data governance problem, not a model problem."

**Value to emphasize:** The problem is structural and pre-AI. Framing it this way immediately separates this demo from "AI that answers questions" — which every vendor claims — and positions it as "AI that answers questions *the way your actuaries define them*."

---

## Step 2 — "Why Ontology" Tab: The Argument (~60 seconds)

**What to show:** Navigate to tab 1, **"Why Ontology."** Scroll to the semantic altitude toggle — a two-state control showing semantics living either in the BI layer or in the data layer.

**What to say:**

> "For thirty years this was fine, because the consumer was a human reading a chart. They filled the gaps from memory. Semantics lived in the BI tool — Tableau, Power BI, LookML. That worked."

Toggle to "In the BI layer." Point at the consumer row — the notebook and the AI agent are greyed out.

> "The moment your consumer is a machine, that breaks. An LLM can't reach a definition trapped inside a Tableau model, so it re-derives one from column names. Which is a polite way of saying it guesses."

Toggle to "In the data layer." The consumers converge.

> "The fix isn't a smarter model. It's moving the meaning down to the data — where every consumer, including the AI, reads the same definition. That's the Genie Ontology."

Point briefly at the definition drift table below — four different BI-layer readings of the same question, four different numbers, all from live queries.

> "These aren't invented for effect. They're what you actually get when four teams each define loss ratio in their own tool."

**Value to emphasize:** This is the architectural argument. Databricks isn't replacing BI tools — it's making them consumers of one governed definition instead of owners of competing ones. That's a migration path, not a rip-and-replace.

---

## Step 3 — "The Fix" Tab: The Maturity Ladder (~90 seconds)

**What to show:** Navigate to tab 3, **"The Fix."** This is the centerpiece. The slider starts at rung 0.

**What to say:**

> "Same question, nine levels of ontology maturity. Watch the answer."

Drag slowly from rung 0 to rung 2.

> "Rung zero — raw tables, cryptic column names, no comments, no constraints. The agent grabs the most obvious-looking object and divides paid losses by written premium. Confidently wrong, and it reads as good news."

At rung 2:

> "Metric views. Now it's a real loss ratio — but there are six of them, and nothing says which one applies. It's still guessing, just from a better menu."

**Pause at rungs 3 and 4.** The number doesn't move. Point at the dashed flat line on the chart.

> "Notice the number doesn't move here. I could have animated a climb — it'd be a nicer demo and a lie. Synonyms and domain scoping don't change the answer. They change whether three analysts asking three different ways land on the same measure, and whether the agent searches eight assets or four hundred. Necessary — not sufficient."

Drag to **rung 5**. The number jumps.

> "Here's the moment. A governed Page states that long-tail lines are reported on an ultimate basis — General Liability has paid about a fifth of its ultimate loss at twelve months. The agent applies that rule, gets the right number, and **cites the Page**. Correct, and it can show its work."

Point at the "cites Page: Loss Ratio" badge.

Drag to rungs 6–8. The number stays flat.

> "Flat again, on purpose. Certification, instructions, eval benchmarks — none of these change the answer. They keep it correct: when the data's rebuilt, when the question shifts, when someone else asks. That plateau is the point."

Close with:

> "Ten-point-six to fifty-two-point-one. Not a better model — the same model, given the meaning."

**Value to emphasize:** The honest plateau is the most important thing to land. Most demos fake a smooth climb. Showing the flat rungs and explaining *why* they're flat is what makes this credible to an architect or an actuary.

---

## Step 4 — "Proof: Ask Genie" Tab (~75 seconds)

**What to show:** Navigate to tab 4, **"Proof: Ask Genie."** The canonical question is pre-populated. The result should load instantly from the warm cache — both the governed and ungoverned agent answers side by side.

**What to say:**

> "Same question, two agents. One reads the governed ontology. The other reads the same data through a deliberately ungoverned copy — cryptic column names, no comments, no metric views, no instructions."

Point at the governed side. The answer should cite an ultimate basis and reference the Loss Ratio Page.

> "The governed agent answers on an ultimate basis, explains why — General Liability is long-tail — and cites the Page. You can click that citation and read the definition it used."

Point at the ungoverned side. The answer should be materially lower.

> "The ungoverned agent pattern-matched column names and grabbed a legacy view. Same model. Same data underneath."

**Expand the SQL on the ungoverned side.**

> "And critically — read its SQL yourself. I'm not asking you to trust that it guessed. You can see it. That's the difference between a system you can audit and one you have to take on faith."

**Value to emphasize:** Showing the SQL on both sides is the trust moment. The audience doesn't have to believe the demo — they can read the query. This is especially important for actuarial and compliance audiences.

---

## Step 5 — Land It: "Ontology Health" Tab (~30 seconds)

**What to show:** Navigate to tab 9, **"Ontology Health."** Show the component coverage scorecard and the data validation results.

**What to say:**

> "This is how you run it as a program, not a party trick. Every ontology component with a live artifact behind it — metric views, domains, Pages, certification, ABAC, eval benchmarks. And the data validation gate: thirty-three actuarial plausibility checks."

If any check is shown as failing or unknown, point at it.

> "When a check doesn't pass, we show it. A demo about trustworthy AI that hides its own failing checks has already lost the argument."

**Value to emphasize:** This tab is for the architect in the room. It answers "how do we operationalize this?" — not just "can it answer a question?" The honest scorecard (including anything marked unknown or not countable) is a feature, not a bug.

---

## Transition to Q&A

> "The first four tabs are the spine. Everything to the right is depth — the actual YAML behind the metric views, the live domain tree, the twenty-seven governed term definitions, the ABAC masks that survive the AI layer. If you want to go deeper on any of it, it's all live."

---

## Depth on Tap — Where to Go for Common Questions

| If they ask… | Go to | What to show |
|---|---|---|
| "Is this actually in the product?" | **Domains** tab | Live domain tree read from the workspace API; published state |
| "What does a metric view look like?" | **Metric Views** tab | The YAML, 110 synonyms, certification badges |
| "How are these terms defined?" | **Pages** tab | 27 governed definitions; click one to read the full body |
| "Does governance survive the AI?" | **Trust & Access** tab | Certified vs deprecated on the same question; ABAC column masks and row filters |
| "How was the data built?" | **Ontology Health** tab | The validation gate; chain-ladder within ~2% of true ultimate |
| "Can I see the architecture?" | **Background** tab | Full ER diagram with FK edges, metric view source links, domain assignment matrix |

---

## Three Planted Stories (If Time Allows)

These are discoverable in the data and invisible without the ontology — use them if the audience wants to go deeper.

1. **The cat quarter** — A fictional hailstorm in Q2 2025 makes the calendar-year loss ratio look catastrophic; the accident-year ex-cat ratio is near plan. *"Underwriting didn't break. A storm happened. The ontology knows the difference."*

2. **The reserve-strengthening drift** — Personal Auto bodily injury in three states: paid losses flat, case-incurred climbing. *"Only visible if you compare accident years at equal maturity — which the Actuarial agent knows to do and a raw query doesn't."*

3. **Gross vs net** — The same cat quarter: over 100% gross, near plan net of reinsurance. *"Both correct. They belong in different conversations. Mixing them is how the same quarter gets described two incompatible ways in one meeting."*

---

## What Not to Do

- **Do not claim these are real Acme Mutual numbers.** The synthetic data disclaimer is always visible in the masthead; reinforce it verbally if anyone asks.
- **Do not skip reading the ungoverned agent's SQL.** Showing the guess is more persuasive than asserting it.
- **Do not present the reserve figures as an actuarial opinion.** They are illustrative chain-ladder — say so if it comes up.
- **Do not memorize specific numbers.** Every figure is a live query. Confirm the canonical answer with the pre-flight script before presenting; the numbers are emergent from the synthetic data and may shift slightly after a rebuild.