# Meridian Partners — Wealth Advisor Intelligence Demo Script

> Live walkthrough of the AWM Advisor Intelligence app for the Meridian Partners
> Executive Briefing Center. An ultra-high-net-worth advisor's day in one
> governed platform: 360° household data, agentic insights, trust & estate
> complexity, clause-level document intelligence, and a leadership view — all
> grounded in Unity Catalog.

**App URL:** `https://awm-advisor-dev-7405607000539014.14.azure.databricksapps.com/`

*Meridian Partners households in this demo (Whitfield, Nakamura, Miller, and
others) are synthetic. All documents, beneficiaries, and figures are fabricated
for illustration. No real client data or PII appears in this demo.*

---

## How to read this document

Each beat has three parts:

- **Action** — what to click / where to be on screen.
- **Script** — what to say out loud (the talk track).
- **Presenter note** — reminders, "art of the possible" caveats, and things to
  handle verbally rather than by clicking.

This is an **art-of-the-possible** demo. There is real infrastructure behind it,
but not everything is clickable. Per the dry-run guidance: keep it
conversational, leave room for questions, and answer verbally rather than
clicking around like a workspace demo. Don't over-explain every panel — keep it
moving and peel the onion one household at a time.

---

## Audience & framing (presenter prep — do not read aloud)

- The room is **wealth-transformation focused**. Anchor everything on the art of
  the possible **for wealth**. Melanie is the key stakeholder in the room.
- Do **not** pivot into other lines of business (NTAM quant, brokerage, MDM)
  during the demo. If a genuine "wow / we need this" moment lands with a C-level,
  that expansion conversation is for the handshake time at the end, one-on-one —
  not the main talk track.
- Talia opens with a one-sider + a couple of Andrea's capital-markets breakout
  slides to frame the session and buy setup time. A separate Genie demo (Roshni)
  shows Genie outside the app, so the room already understands Genie before this
  walkthrough.
- Keep a standalone Genie room open in an adjacent tab in case someone asks about
  Genie room configuration / rules / instructions — that's the one back-end
  question business audiences reliably ask.
- **Single persona for most of the demo.** Stay in the advisor persona through
  the entire advisor flow (Home → Opportunity → Trust & Estate → Clause
  Intelligence → Reports). Only switch to the leadership persona at the end. Do
  not switch personas going into Trust & Estate.

---

## Governance talking point (deliver verbally — do NOT build/click it live)

Weave this in naturally, most likely at the Genie/chat moment or whenever
governance comes up:

**Script:** "Everything you're seeing runs through a multi-supervisor agent that
combines Genie over our structured data and the Knowledge Assistant over our
unstructured documents — and it's all governed by Unity Catalog. When we switch
between an individual advisor and a leadership view, that governance is enforced
automatically. An advisor only sees their own book — Alex, for example, can't
pull results for a household he doesn't cover — while leadership can see across
all advisors. We're not leaking data between users; that separation is handled by
data principles in the platform, not bolted on afterward."

**Presenter note:** We decided **not** to demo this live (running two queries and
swapping personas costs time and adds risk). Say it out loud as a voiceover — the
point lands without the live proof. This also sets up the story that MDM moving
into Databricks makes the platform the governed center of the account.

---

## Demo flow at a glance

| # | Screen | Beat |
|---|--------|------|
| 1 | Home (Advisor Cockpit) | The advisor's book + AI-surfaced insights |
| 2 | Opportunity Detail | How the agents built the $2.1B opportunity |
| 3 | Agent Orchestration | Draft the outreach — the agent cascade |
| 4 | Trust & Estate Services | Why the trust needs restructuring |
| 5 | Clause Intelligence | Clause-level document review with citations |
| 6 | Reports | Book-wide reporting (brief) |
| 7 | Leadership Dashboard | Aggregated view; land on Attrition |
| 8 | Advisor Chat (Genie) | Ask in plain English — close the demo |

---

## 1 · Home — The Advisor Cockpit

**Action:** Land on Home with the **Whitfield family** loaded. Gesture across the
KPI row, then the three Top Insight cards. Don't click yet.

**Script:** "This is the advisor cockpit. For an ultra-high-net-worth advisor, the
assets are so large that you often have a whole advisor team on a single
relationship — so this represents a lead advisor across a small set of
households. Each household is run almost like its own estate or institution, with
enough complexity that we have to dig into each one individually to deliver that
top-tier client service.

Here's the Whitfield family. Up top we have the common metrics — $6.1 billion in
total managed assets, an estimated $12.4 billion held away with competitive
firms, 33% wallet share, trust entities, and attrition risk. A lot of this is
AI-driven, and the formulas behind these can be tuned to however Meridian Partners
actually calculates them today — this is just an example.

What's interesting is the Top Insights. Behind these we've built an agent cascade
— which I'll show you shortly — that reviews all of that 360° customer data and
surfaces what a lead advisor most needs to know: a wallet-share expansion
opportunity, a trust & estate alert flagging documents and activities that need
review, and any risk on the relationship. And critically, we're also surfacing
exactly the evidence and data sources behind each insight — so you can jump into
the underlying data and take a closer look. Nothing here is a black box."

**Action:** Scroll down briefly past the propensity scores, liabilities/net
worth, and the bento cards. Keep moving — do not stop on Next Best Actions.

**Script:** "Scrolling down, we've also generated propensity scores on that same
360° data — in production you'd train these on a lot of historical time-series to
get a proper model output — plus a view of liabilities and net worth. This is all
advisor content that can be customized to whatever the business believes a lead
advisor should see first thing in the morning."

**Presenter note:** Keep this fast — resist explaining every card. The instinct
in a first-time walkthrough is to narrate everything; don't. The five KPIs and
the three insight cards are the beats. The three insight cards route as follows:
**Growth Opportunity → View opportunity** (Opportunity Detail), **Trust & Estate
Alert → Review trust details** (Trust & Estate), **Risk Signal → View risk
factors** (Agent Orchestration). We enter the story through the first one.
Note: for the Whitfield family the attrition-risk KPI currently reads **Low**
(the Risk Signal card is titled "Attrition Risk Elevated" as a template label) —
so on Whitfield, lean on the growth and trust story, not attrition. Save the
attrition narrative for the Leadership view, where it's the headline. Family
header also shows 9 family members, relationship since 1998, 3-person advisory
team.

---

## 2 · Opportunity Detail — How the agents built the opportunity

**Action:** From the **Growth Opportunity** insight card on Home, click **"View
opportunity."**

**Script:** "Let's jump into that first growth opportunity the agents surfaced.
One opportunity, front and center: a **marital & QTIP trust restructure** across
this blended family. This isn't a generic 'call your client' nudge — it's a
recommended play tied to a specific household trust.

So how did the agents get here? We're looking at an estimated opportunity value
of **$2.1 billion**, a conversion probability we've generated from historical
patterns, and the household's current wallet share. Then a set of recommended
next steps — the key one being to restructure that marital trust.

What else is the AI telling us? It's sourcing from the advisor's own notes and
the household's financial data. It sees recent liquidity events, concentration
risk from a heavy public-equity position, and a significant generational
transition underway. That's what lets us understand the value, the priority, and
the suggested outreach — all from the 360° picture of the client."

**Presenter note:** Keep this page simple — you don't need to click through every
sub-panel. The Source Evidence card has an **Advisor Notes** tab and a
**Financial Data** tab; you can gesture to both to show the grounding without
clicking around. Relationship history sits alongside financial data as
supporting context. Then move straight into the outreach.

---

## 3 · Agent Orchestration — Draft the outreach (the cascade)

**Action:** On the Opportunity Detail page, click **"Draft Outreach Email."** This
opens the Agent Orchestration page (the agent cascade) for this household.

**Script:** "Now — if we actually want to act on this, we can draft the outreach.
Watch what happens: we double-click into the agent cascade, and this is where you
see exactly how the agents pulled this together.

Reading down the cascade for this relationship opportunity: what the agents
identified from the **account analysis**, what they picked up from **CRM
activity**, what the **trust-clause agent** flagged in the documents — which we'll
look at in a minute — and then the ultimate **recommendation**. Out of that, the
system produced a **drafted outreach email**.

This is a real example of our multi-supervisor agent at work. It takes both the
data being ready to build these agents *and* the business logic around what data
to draw on and how communications should be written. All of it — the tone, the
talking points, how your advisors actually communicate with their clients — can
be customized to Meridian Partners."

**Action:** Show the **Recommendation** card and the **Draft Communication** card
on the right. The draft is generated for this household. Optionally toggle
**Edit draft**, then show **Approve & Send** (human-in-the-loop).

**Script:** "And the advisor stays in control. The draft is ready, but the last
step — the judgment call — is a human one. The advisor reviews it, edits if they
want, and approves. That's the difference between a chatbot that waits for a
prompt and an agentic workflow that does the work and brings you a decision."

**Presenter note:** The draft is LLM-generated and cached per household per day
in Lakebase, with a deterministic fallback — so it always renders even if the
model endpoint is briefly unavailable. Don't dwell on approval; the point is the
cascade + the human-in-the-loop moment.

---

## 4 · Trust & Estate Services — Why the trust needs restructuring

**Action:** Navigate to **Trust & Estate Services** (from the left nav, or via the
Home "Trust & Estate Alert" card's **Review trust details**). Stay in the same
advisor persona.

**Script:** "Now that the opportunity we identified is tied to trust and estates,
let's take a deeper look — this is where we double-click into what the agents were
actually looking at when they surfaced that opportunity. I want the full picture
of trust and estate for the Whitfield family.

Up top: one trust entity, **seven beneficiaries**, and **$12.4 billion in complex
assets**. In the trust inventory you can see the **Whitfield Marital QTIP** at
$2.1 billion, flagged **Review Needed** — that flag is exactly what generated the
opportunity we just left."

**Action:** Scroll to the **Family & Beneficiary Map**. Walk the tree quickly.

**Script:** "Estates get complex, with multiple beneficiaries, so this
relationship map helps us see *why* a restructuring might be needed. Richard is
the grantor — he's deceased. Catherine is the surviving spouse and income
beneficiary. Meridian Partners is the corporate trustee, sitting right in the
middle. Then the remainder beneficiaries: Thomas and Grace, the children, and two
grandchildren, Ava and Leo, as contingent remainder. This is a blended family
with real potential for competing interests across generations — exactly the kind
of situation that gets complicated to restructure."

**Action:** Point to the **Complex Assets** KPI ($12.4B) and the asset breakdown.

**Script:** "And the assets themselves: $12.4 billion in complex assets, and a
large share of it is **illiquid**. That's a huge part of the story — illiquid,
complex assets are exactly what make an estate like this hard to restructure, and
exactly why a family wants an advisor who does more than just administer the
trust."

**Presenter note:** Talia asked to **restore the asset-allocation pie/breakdown**
on this page to make the "mostly illiquid" point visually. Confirm it's present
before the run; if it isn't back yet, make the illiquidity point verbally against
the Complex Assets figure. The Whitfield map shows generational remainder
interests (children + grandchildren) rather than a literal first-marriage /
second-marriage split — describe it as generational/blended competing interests,
not "first son vs. second family."

**Action:** Point to the agent **recommendation** on this page.

**Script:** "And our agent already reached the same conclusion, grounded in this
data: **rebalance competing beneficiary interests post-remarriage.** Same answer,
straight from the household's own information."

**Action:** Go to the **Document Inventory** on this page — four real documents:
the **Whitfield Marital Trust (QTIP) Agreement** (flagged **Analyze**), the
Marital Trust, a Blended-Family Memo, and a Prenuptial Agreement. Then open
**Clause Intelligence** from the left nav (the flagged agreement is the default
document there). The **"View document"** action on a row opens the real PDF inline
if you want to show the source.

**Script:** "Then let's look at the document inventory to see whether anything in
the existing trust agreement needs reviewing. The Marital Trust QTIP agreement is
flagged to be analyzed — that ties back to the recommended action, and to the
same alert we saw on the home screen. These are all real documents — a trust
agreement, a blended-family memo, a prenup — and an advisor could even upload a
new one to be analyzed. Let's jump into the clause-level review."

**Presenter note (GFO lens — weave in naturally):** A global-family-office
advisor's real anxieties, and the reasons this view resonates: (1) **beneficiary
conflict** — a blended-family dispute is their number-one nightmare, and the map
makes it visible; (2) **deadlines they might miss** — the 90-day decisions,
funding and titling; (3) **coordination across trust, tax, and investment in one
view** — instead of six specialists emailing the family separately; (4)
**illiquid complex assets handled properly.** The Service Domains strip and the
Guardianship status on this page reinforce the "one coordinated view" story.

---

## 5 · Clause Intelligence — Document review with citations

**Action:** You arrive on the **Clause Intelligence** page for the flagged trust
agreement. Note the **"View original document"** button (opens the real PDF
inline). Optionally mention the document is a 72-page trust executed in 2019.

**Script:** "Here's the document in question — a **72-page trust agreement,
executed in 2019.** What's powerful about this clause-intelligence view is that it
gives us the details of that document without anyone having to read all 72 pages.

These are the specific clauses our agent workflow detected for review — **Article
I, Marital Deduction; Article II, Principal Invasion; and Article III,
Remainder.** And each one is source-cited to the exact article, page, and line —
Page 4, Page 9, Page 15 — which matters enormously, because when a fiduciary
decision gets questioned, you have the evidence to go straight back to."

**Action:** Point to Column 2 (Plain-English Interpretation & Next Steps,
Citations) and Column 3 (AI Risk & Suitability Indicator, Recommendation).

**Script:** "The workflow also assembled a plain-English summary, recommended next
steps, and a risk indicator. Now — I want to be clear that this is art of the
possible. A lot of these indicators can't be built and governed properly without
the business knowledge that's in this room today. That's the collaboration this
platform is built for."

**Presenter note:** Say the "art of the possible / needs your business knowledge"
caveat clearly — it landed well in the Goldman EBC and pre-empts the "is this real
today?" question honestly. The **"72 pages" is talk-track only** — the page count
isn't shown on the current screen (Talia liked calling it out; the "View original
document" button opens the real PDF if you want to prove it's a full document).
You probably won't click a citation, but you can highlight one as you talk.
Behind the scenes, Clause Intelligence aggregates clauses across *all* of a
household's legal documents — for Whitfield the default view shows 3 clauses from
the QTIP agreement, but other families have dynasty trusts, prenups, etc., so it
represents the aggregated legal picture, not just a single file. The bottom row
(Household Liquidity, Asset Context, Beneficiary Overview, Linked Insights),
Proactive Agents, and Human-in-the-Loop Approval (Advisor: Alex Smith · Trust
Officer: Jennifer Taylor) are all here if a question pulls you toward them;
otherwise keep moving.

---

## 6 · Reports — Book-wide reporting (brief)

**Action:** Before shifting to leadership, switch the household filter to **All
Households**, then open **Reports** and click into **one** example report (two at
most).

**Script:** "Before we move to the leadership view — advisors also have reporting.
There are a lot of views you can generate across your whole book of business and
all the households you manage. I'll open just one as an example."

**Presenter note:** Set the filter to **All Households** first, since reports span
multiple households while the rest of the flow was zoomed into Whitfield. Keep
this short — by the time you've walked Home → Opportunity → Trust & Estate →
Clause Intelligence and fielded questions, there won't be much time here. One or
two reports, then move on.

---

## 7 · Leadership Dashboard — Aggregated view

**Action:** Switch to the **leadership persona**. Land on the **Leadership
Dashboard** (it's pinned first in the leader's nav).

**Script:** "Now let's shift to the leadership persona. And here's the framing I
want to be honest about: we're **not** trying to tell you which metrics matter —
you know your business far better than we do. Think of this as purely
illustrative. It's a leadership view that pulls your existing data together in one
place and makes it easy to see aggregated data across all of your advisors, and to
surface meaningful trends faster than stitching reports together by hand.

Here we've pulled together productivity, plus insights around growth, risk, and
regional comparison. What's interesting here isn't the charts or the data — that
probably already exists in a dashboard somewhere. It's the **AI insight** sitting
on top of it."

**Action:** Click through a couple of the six KPI cards to show each has an AI
insight, then **land on Attrition Coverage** and open its **AI insight →
Evidence**.

**Script:** "Every one of these has an AI insight with the evidence behind it.
Let's land on attrition, because retention is a real business concern. The insight
here: outreach coverage of at-risk households has improved, but red flags remain
open in parts of the book — and advisors with the highest coverage rate show
measurably better retention outcomes, so **coverage is the leading indicator to
watch.**

And when I open the evidence, it shows the supporting signals: how many households
are flagged at risk, what outreach coverage looks like across them, how many have
been retained, and which red flags are still unresolved."

**Presenter note (important framing):** Position AI as **accelerating** the
leader's strategy, not controlling it. Leaders don't want to tell their teams
"just listen to the AI more" — they want to say "*this specific play* is driving
more opportunities, focus there." So when you show an insight like "opportunity
creation is led by advisors who pair proactive outreach with AI-surfaced next
actions," push one level deeper verbally: name the *type* of action correlated
with the wins. AI prompts the play; the humans stay strategic. This addresses a
real fear — that AI takes over strategy — by showing it as a faster path to the
leader's *own* strategy.

**Presenter note (optional):** The forecasting/outlook panel is a natural place to
note this is "not so dissimilar to how we manage forecasting internally at
Databricks" (Roshni's point) if it fits the room.

---

## 8 · Advisor Chat (Genie) — Ask in plain English (close)

**Action:** Open the **built-in advisor chat / Genie** from the dashboard. First,
click a **pre-built (cached) question** to show how fast it returns. Then type one
**open-ended** question live.

**Script:** "And to close — every one of these dashboards has a built-in advisor
chat. These pre-built questions are cached, so they come back instantly. But if I
ask something more interesting, here's what's actually happening behind the
scenes: this is a **multi-supervisor agent.** It calls Genie across all of our
structured data sources, it calls the Knowledge Assistant which holds all of the
unstructured documents we've uploaded, and it uses foundation models together with
those two to give us genuine multi-step reasoning. You can watch it work — checking
the knowledge assistant, reasoning across sources.

And remember, this is all governed by Unity Catalog — it knows who's asking. An
advisor only sees their own book; leadership sees across advisors. None of this
data leaks between users, and none of it leaves your environment."

**Suggested open-ended questions (pick one or two — go beyond simple text-to-SQL):**

1. "Which advisors have the highest wallet-share growth this quarter, and what do
   their top opportunities have in common?"
2. "If Amanda grew her wallet share by about half a point quarter-over-quarter,
   what would we forecast her to hit in July?"
3. "What are the two top next-best-actions that will be most meaningful to
   expanding my team's pipeline?"

**Presenter note:** The Genie room needs the newly added tables wired in before
these run cleanly — confirm during setup. If a live answer is weak, fall back to a
cached question and describe the multi-step reasoning verbally, or pivot to the
standalone Genie room in the adjacent tab. Ending on a live, open-ended question
(rather than a canned one) is the stronger close if the room is warm.

---

## Closing

**Script:** "So that's a day in the life of a Meridian Partners advisor in one
governed platform — the 360° household view, agents that surface and act on
opportunities, trust and estate complexity made legible, clause-level document
intelligence with citations, and a leadership view on top — all grounded in your
own data, all governed by Unity Catalog. This is the art of the possible for
wealth, and it's built on the same Lakehouse foundation Meridian Partners already
runs on."

**Presenter note:** Leave room for questions throughout — don't rush the clicks.
If a strong reaction lands with a C-level, save any "this applies beyond wealth"
expansion conversation for handshake time at the end, one-on-one with Melanie.
