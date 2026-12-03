---
status: proposed
decided: 2026-07-28
updated: 2026-07-29
author: Michael Uryukin
supersedes:
---

> **Build status (2026-07-29).** First-wave regenerate + Risk Engine return-contract ✅ · Item 5 human
> disposition ✅ · Item 1 periodic review ✅ · **Item 2 event-driven refresh ✅** (screening re-scan
> ACTIVE; alert entry point PARKED for the monitoring module; tier-change trigger DEFERRED by design —
> see Item 2 below). Next open: Item 3 stale/completion tracking, then depth items #4/#6/#7.

# KYC PRD-gap closure — execution plan

Status: proposal, decision-quality. Ready to execute on approval. Turns the prioritized gap list in
`modules/kyc/docs/kyc-prd-gaps.md` (items 1–10) into buildable work. Produced by a converging propose/
challenge panel (drafter + regulatory / data-model / engineering / plain-language / user-taste lenses,
3 rounds).

**How the three plan docs in this folder relate:**
| Doc | Scope | Relationship |
|---|---|---|
| `kyc-prd-gaps.md` | The prioritized GAP LIST — *what* is missing per PRD item (the input). | Source. This execution plan is its *how*. |
| **`kyc-prd-gaps-execution.md`** (this doc) | The buildable *how* for the KYC gaps — contract edits, jobs, tests, sequence. | Consumes the gap list; owns the KYC module's roadmap. |
| `risk_engine_next.md` | The Risk Engine's own roadmap (BWRA, per-segment scoring, drift/fairness). | Peer module. **One hard dependency crosses here:** gap #1/#2 below need the Risk Engine to *return* the score-row id it currently discards (§ "Cross-module … Risk Engine return-contract change"). That is a rule-6 fix owned by the Risk Engine, tracked in both docs. |

> ⚠️ **BUILD-NOW vs DEFER — read before scheduling.** Not everything here is startable today:
> - **Build now (no external gate):** #5 (human disposition record — also fixes the top open audit
>   finding) → #1 (perpetual-KYC periodic review) → #2 (event-driven refresh) → #3 (stale detection) →
>   #7 (tiered high-risk-country EDD) → #4 (PEP senior sign-off + former-PEP decay). #6 (UBO
>   resolution) is buildable but **carries the one blocking decision** (Decision 1 below) — resolve it
>   before the build reaches #6.
> - **One cross-module prerequisite:** #1/#2 need the Risk Engine return-contract change first (a small
>   Risk Engine edit; see PART 2). Not blocking to *start* #5, but on the critical path to #1.
> - **Defer (externally gated — do NOT start):** #8 correspondent-banking (gated on #4/#5 landing),
>   #9 eIDAS (gated on external identity-provider procurement), #10 BO-register monitoring (gated on a
>   register feed source). Ship the entry points; wire when the gate clears. KYC-033 (crypto EDD) is
>   explicitly OUT OF SCOPE.

---

# PART 1 — Review layer (plain language)

This is what you read to approve. No code, no table names. Every AML term is spelled out the first time it appears. The goal: you can decide even if you have never seen the acronyms.

**One-paragraph orientation.** "KYC" = *Know Your Customer* — the checks a bank runs at sign-up, and keeps running afterward, to be sure it knows who a customer really is and how risky they are. "CDD" = *Customer Due Diligence* — the actual set of those checks (verify ID, screen against watchlists, score the risk, decide). This plan turns a prioritized list of 10 gaps — between what the EU rules require and what our KYC module does today — into a concrete build order. The headline gap: today we check a customer **once, at sign-up, and never again**. The EU's new Anti-Money-Laundering Regulation ("AMLR", Regulation (EU) 2024/1624) requires **"perpetual KYC"** — you keep every customer file current for as long as they bank with you. Most of this plan builds that "keep it current forever" machine, plus a handful of depth fixes.

---

### Item 1 — The periodic-review engine (the headline) · large effort

**What it is.** A scheduled robot that wakes up every day, finds the customers whose file is "due for a re-check," and automatically re-runs their due-diligence: re-screens them against the latest sanctions/watchlists, asks the risk engine for a fresh risk score, and records a new decision. Riskier customers come up for review sooner; low-risk customers, much later. Think of it like a passport-renewal reminder system, but for a customer's whole risk file — and it does the renewal work itself, not just the reminder.

**Why we need it.** AMLR Article 26 says a bank must keep customer information **up to date** on a risk-sensitive schedule — not verify once and forget. We store a "next review date" field today but it is always left blank and nothing ever reads it. Without this engine we are non-compliant on the single biggest new obligation.

**What's hard.**
- *Choosing the intervals — within legal caps.* How often is "risk-sensitive"? The law does not leave this fully open: Article 26(2) sets binding **maximum** gaps — a higher-risk customer must be reviewed **at least once a year**, and **every** customer at least **once every five years**. Between those caps, the exact numbers (say low-risk = every 3 years, medium = every 2) are the **bank's own policy** — the future EU technical standard (from the new EU AML Authority, "AMLA") hasn't fixed them. So we ship these as **configurable, versioned settings** — but with a guard that refuses to start if anyone ever configures an interval longer than the law allows (over 5 years for anyone, or over 1 year for a higher-risk customer). "Higher-risk" here isn't only the customers our score labels "high" — it includes anyone getting the enhanced checks of Item 7, who by law must be reviewed at least yearly regardless of their number.
- *Failing safely.* If the re-check can't finish (e.g. the risk-scoring service is down), the robot must **stop and flag the file as still-open**, never quietly mark it "done" and push the next review date out. A silent pass here is exactly the kind of invisible failure that corrupts a compliance record.
- *Picking the right "due" files, unambiguously.* A customer accumulates many review records over time, and today there is no single agreed rule for "which one is the customer's current file" — different parts of the code answer it two different ways, and the record's ID is a random value, so ties on the same day can't even be broken by "latest." Before the robot can safely pick who is due, we must settle "current file" on **one** definition, read it from **one** place, and make the ID genuinely time-ordered — or the whole engine sits on an ambiguity.

**How we'd solve it.** Add a small policy table of review intervals by risk tier (configurable, capped by law). When any decision completes, stamp the file with "next review = today + the interval for this risk tier." Build one agreed "current file per customer" view and use it everywhere. A daily scheduled job selects customers past due, and re-runs the *same* decision logic we already use at sign-up — the only difference is a label saying "this was a periodic review, not an onboarding." Each review is a **new record**, never an edit of the old one, so the history stays intact.

**What I need you to decide.** Nothing blocking for this item. The interval numbers are policy you can set later in config; I'll ship sensible defaults (annual for higher-risk, which is the firm legal anchor) and the law-cap guard.

---

### Item 2 — Event-driven refresh (re-check when something changes) · large effort

**What it is.** The other half of "keep it current": besides the calendar, re-check a customer **the moment something material changes** — a new sanctions list drops and now names them, an adverse-media hit (damaging news about the customer, e.g. a fraud charge in the press) appears, or the risk engine bumps their risk tier. Same re-check machinery as Item 1, triggered by an event instead of a date.

**Why we need it.** AMLR Article 26 also requires re-checks **on trigger events**, not just on schedule. If a customer gets sanctioned on Tuesday, waiting until their annual review is indefensible.

**What's hard.** When a re-check completes, the record must point back to the *exact* risk-score row the decision was **judged against** — otherwise, months later, we can't prove *why* we decided the way we did, and we can't prove *what caused* an event-driven re-check. Today the record can point back to a screening hit or a monitoring alert, but there is **no field pointing back to a risk-score row** at all. That link is missing and must be added — and, importantly, filled in on *every* decision (sign-up, periodic, and event-driven), not only the event-driven ones. There is a wrinkle: the scoring service today mints the ID of each score internally and throws it away, so there is currently nothing to link *to*. We must make the scoring service hand that ID back (a small change to a neighbouring module) — the honest, audit-clean way — rather than guessing "the most recent score" by timestamp, which is both fragile and can pick the wrong row when two scores land close together.

**How we'd solve it.** Reuse Item 1's engine, add the one missing back-pointer field (populated on every decision from the ID the scoring service now returns), and add a scheduled scan that compares the customer book against the newest sanctions/watchlist versions and fires a refresh on any new hit. One of the three triggers (a monitoring "alert") depends on a **separate monitoring module that doesn't exist yet** — so we ship the entry point now and wire that trigger when that module lands.

**What I need you to decide.** Nothing blocking. Note only that the "monitoring alert" trigger is parked until the monitoring module exists — the other two triggers work now.

---

### Item 3 — "Is any file stale?" detection + review-completion metric · medium effort

**What it is.** Two simple report views: one lists every customer whose file is overdue for review; the other measures "of all files that came due this month, what fraction actually got reviewed on time." A compliance dashboard number.

**Why we need it.** AMLR Article 26 (keeping files current) plus the coming AMLA reporting standards expect a bank to *prove* it stays on top of reviews. Our own coverage doc wrongly marked this "done" — it isn't.

**What's hard.** Nothing conceptually hard; it only becomes meaningful once Item 1 actually fills in review dates. It must also rest on the **same** "current file per customer" definition as Item 1 — not invent its own.

**How we'd solve it.** Reuse Item 1's "current file" view for the overdue list, and add one small reporting view for the completion metric, surfaced as a health-check and optionally a small dashboard.

**What I need you to decide.** Nothing blocking.

---

### Item 4 — Senior sign-off for politically-exposed customers, and letting a former official's risk fade · medium effort

**What it is.** Two linked things. "PEP" = *Politically Exposed Person* — someone in a prominent public role (minister, judge, central-bank board), higher-risk because of bribery/corruption exposure; family and close associates count too. (a) A PEP relationship should require a **senior manager's explicit approval** ("SMO" = *Senior Management Official* sign-off) before onboarding — a distinct tier above a normal reviewer. (b) When a PEP **leaves office**, their elevated risk shouldn't last forever — after a legal minimum cool-down it can step down, subject to a fresh risk check.

**Why we need it.** AMLR Article 42(1)(a) requires senior-management approval for PEP relationships. Article 45(2) says a former PEP must keep getting extra scrutiny for **at least 12 months** after leaving office, then be treated risk-sensitively — i.e. the elevated status can decay, but only if they genuinely no longer pose the risk.

**What's hard.**
- *The decay is a floor, not an automatic switch-off.* "12 months passed" does not mean "safe." Two rules apply, in order: (1) inside the 12-month window the elevated status **cannot** be dropped **at all** — the floor is absolute, even if our risk engine would say the person looks low-risk; (2) only *after* the window, the downgrade must still pass the risk engine's **fresh judgment** — auto-downgrading purely on the date would be failing *open* on a compliance call. A former PEP's linked family/associates should decay **with** the principal, not independently.
- *The end-of-office date isn't handed back to the decision logic — and there are two checks, not one.* The checks we run don't hand back the end-of-office date, so the decay logic has no date to read. Worse, our **wealth lane** — the private-banking channel where PEP exposure is highest — uses a *different, enhanced* check that hands back neither the date **nor** even whether the person is current-or-former. So if we fixed only the standard check, decay would silently never fire exactly where it matters most. **Both** checks must be extended.
- *We have no real "senior manager" identity.* By design there is no user directory — a reviewer is just an opaque name string. So "senior sign-off" can only be enforced as a **type of decision** ("this was a senior approval"), not as a genuine authenticated seniority check. That's an honest limitation to state, not hide. (Relatedly, mandatory verified source-of-wealth for PEPs stays only partly covered — PEP sign-off remains a half-measure until that lands.)

**How we'd solve it.** Extend **both** PEP checks to also hand back the end-of-office date and the current/former status, read from the currently-effective version of the PEP record. Add a decay rule in the decision logic: only if former **and** past the 12-month floor **and** the risk engine's fresh judgment agrees, treat the hit as informational rather than a hard escalate; inside the floor, never downgrade. For sign-off, add a "senior approval" **disposition type** on the human-decision record from Item 5.

**What I need you to decide.** Nothing blocking (given Item 5 ships first). Accept the honest limitation that senior sign-off is enforced by decision-type convention, not an authenticated role.

---

### Item 5 — A proper human decision record (and it fixes our top open audit finding) · medium effort

**What it is.** Today, when a human reviewer overrides or signs off on the machine's onboarding verdict, we **write onto the machine's own decision row**. This item splits them: the machine verdict stays frozen; every human touch becomes a **separate, append-only record** linked back to it. Plus a structured "case pack" — the assembled bundle (identity, screening, documents, score, narrative) a reviewer reads.

**Why we need it.** AMLR/AMLD6 record-keeping (the EU's 6th AML Directive) requires the record to show *what the machine found* **and** *what the human decided* as distinct, tamper-evident facts. Mixing them means a human edit can overwrite the original machine record. This is our top open audit finding: the same clean split already exists for screening decisions and case decisions, but was never applied to the onboarding decision.

**What's hard.** Getting the shape right so it matches the existing pattern (so the whole system is consistent); agreeing the case-pack contract with the **review-module owner** up front, since the review UI reads it; and being explicit about one subtlety — the "reviewer" field on today's machine row is actually a *machine routing label* (which queue the case went to), not a human's name. We keep that as routing metadata and make the human's actual sign-off live **only** in the new record, so there's exactly one place a human is ever recorded.

**How we'd solve it.** A new append-only "disposition" record — closely modelled on the one we already have for screening — carrying the reviewer, the outcome, the before/after decision, and a mandatory rationale. The machine decision stays immutable. A health-check rule then guarantees no adverse decision is ever acted on by a human without a matching disposition record.

**What I need you to decide.** Nothing blocking to *start* — the shape mirrors an existing table. One coordination note: the case-pack contract should be confirmed with the review-module owner (Bart) as we build, per the audit recommendation. (There is a second, smaller decision bundled in from the same audit — see the decisions box: whether the machine's *reasoning* is stored as a new column on the decision or in a shared audit record.)

---

### Item 6 — Finding the real human owners of a company (properly) · medium effort — **contains the main blocking decision**

**What it is.** "UBO" = *Ultimate Beneficial Owner* — the actual human being who ultimately owns or controls a company, seen through layers of holding companies. Today our resolver is shallow: it checks whether a name is present, doesn't apply the ownership percentage cut-off, and doesn't walk up the ownership chain through parent companies to reach real people.

**Why we need it.** AMLR Article 51 defines a beneficial owner as someone with ownership **or** control, and Article 52 sets the numeric test — the **25% ownership threshold** (droppable to 15% for higher-risk cases). Ownership can also be **indirect** — held through a chain of companies, where you multiply the stakes down the chain — so we must walk the chain, not just look at direct shares.

**What's hard.** The law does not stop at shareholding. A beneficial owner is someone with ownership **OR** control by other means (Article 53 — e.g. control through a shareholders' agreement or the right to appoint the board). And, crucially, if **no natural person** can be identified by either ownership or control, Article 22(2) requires you to fall back to naming a **senior managing official** of the company. A percentage-only resolver silently drops a person who controls the company through means other than shareholding, and returns "unresolved" exactly where the law demands the senior-official fallback. That is **failing open on a compliance determination** — the worst kind. Also, an indirect stake must be **multiplied down the chain and then compared to the threshold**, not compared edge-by-edge.

**How we'd solve it.** Two options, and this is your decision:
- **Option A — model it properly now:** add a "control via other means" marker and a "senior-official fallback" designation to how we record a company's owners (a change to the underlying data-model definition), walk the chain multiplying stakes, apply the 25%/15% threshold on the multiplied figure, and use the senior-official fallback when no human is found by ownership or control. Fully compliant. More work.
- **Option B — ship percentage-only now, explicitly labelled interim:** get the threshold and chain-walk right, but **openly acknowledge** the control limb and senior-official fallback are not yet modelled, with a tracked follow-up. Faster, but knowingly under-inclusive on a compliance point until the follow-up lands.

**What I need you to decide.** **This is the main blocking decision (see the box below).** Everything else has a safe default; this one is a genuine compliance-completeness fork.

---

### Item 7 — Graded response to high-risk countries + factor-based deep-dive triggers · medium effort

**What it is.** "EDD" = *Enhanced Due Diligence* — the deeper, stricter checks reserved for higher-risk customers. Today a high-risk-country hit produces one flat outcome. This item makes the response **graded** (deeper checks → enhanced scrutiny → refuse the relationship) matched to *how* high-risk the country is, and adds an explicit list of **risk factors** (PEP, high-risk-country nexus, complex ownership, large net worth) that force the deeper checks regardless of the numeric score.

**Why we need it.** AMLR requires enhanced measures for customers linked to high-risk third countries, and, at the top end, specific **countermeasures** — up to refusing the relationship.

**What's hard.** The strongest response — refusing or restricting the relationship — is **not a rung the bank invents**. It applies only when the EU's own designation for that country carries that countermeasure. So the "refuse" step must be **read from the country's official designation record**, never chosen by our decision logic on its own — otherwise we'd either apply a countermeasure the law didn't mandate, or omit one it did. The rest is a straightforward "grade the response to how risky the country is."

**How we'd solve it.** Map the country's designation (the binding driver) to a graded response in the decision logic — enhanced measures for a listed country, escalating to relationship refusal only where the designation record says a countermeasure demands it — and add a configurable EDD-trigger factor set that forces enhanced checks independently of the score.

**What I need you to decide.** Nothing blocking.

---

### Item 8 — Correspondent-banking deep dive · medium effort · **externally gated**

**What it is.** "Correspondent banking" = when we hold an account for **another bank** so it can access our payment rails. Higher-risk because we inherit that bank's customers indirectly. This is a dedicated deep-dive: assess the other bank, hard-block "shell banks" (banks with no real physical presence), record a written rationale, and require senior sign-off.

**Why we need it.** AMLR **Article 36** requires the enhanced-due-diligence assessment of the respondent bank (gather its details, write a rationale, senior sign-off, and — where we offer "payable-through accounts," i.e. accounts the other bank's own customers can use directly — confirm that bank has done proper due diligence on those customers); **Article 39** adds the outright **ban on shell-bank relationships**.

**What's hard / how we'd solve it.** Lighter tier, parked: it's a corporate-lane-only sub-flow that leans on Items 4 and 5 (senior sign-off + disposition record), so it can't start until those land.

**What I need you to decide.** Nothing blocking now; **gated on Items 4/5** landing first.

---

### Item 9 — Digital-identity (eIDAS) verification path · medium effort · **externally gated**

**What it is.** "eIDAS" = the EU regulation for **electronic identity** — verifying someone via a government-grade digital ID or the chip in a passport, instead of a photo of a document. Today we only verify from a document photo.

**Why we need it.** AMLR Article 22(6)(b) recognises verification by electronic identification means (meeting the eIDAS standard) as a valid method (KYC-005); our data model already anticipates it but nothing is wired.

**What's hard / how we'd solve it.** Lighter tier, parked: it requires integrating an **external identity provider** — a procurement and connector decision, which is the largest unknown here. We add an eIDAS verification source as an alternative path once a provider is chosen.

**What I need you to decide.** Nothing blocking now; **gated on external provider selection (procurement)**.

---

### Item 10 — Watching the official beneficial-owner register for changes · medium effort · **externally gated**

**What it is.** Governments keep a central register of who owns companies. This item periodically compares what *we* recorded about a company's owners against that **official register**, and raises a flag on any mismatch.

**Why we need it.** AMLR Article 24 requires banks to **report discrepancies** between their records and the central register.

**What's hard / how we'd solve it.** Lighter tier, parked: we need a feed from that register (real, or a mock for the accelerator), and the *reporting* of a discrepancy to the authority is a **different module's job** — we detect and flag, we don't file. We add a scheduled diff that, on a mismatch, opens an event-driven refresh (reusing Item 2) and records a "discrepancy found" outcome loudly (never silently reconciled).

**What I need you to decide.** Nothing blocking now; **gated on a register feed source** (mock for the accelerator).

---

## THE DECISIONS THAT GATE THE BUILD

> **Decision 1 (the main fork) — Item 6 (UBO resolution): model the control limb + senior-official fallback now, or ship percentage-only as an explicitly-labelled interim?**
>
> - **Option A (recommended for a production-grade compliance accelerator):** model ownership **and control-via-other-means** (Article 53), plus the Article 22(2) senior-official fallback when no natural person is found — a change to how we record a company's owners. Fully compliant; more work.
> - **Option B:** ship percentage-plus-chain-walk now, with the control limb and senior-official fallback **openly documented as a known gap** and tracked as follow-up. Faster; knowingly under-inclusive on a compliance point until closed.
>
> This is the one fork where Option B leaves a compliance determination **failing open** (returning "unresolved" where the law requires a fallback) — an accepted-risk call only you should make. It does **not** block *starting* the build (Items 5 → 1 proceed regardless); it must be resolved before the build reaches Item 6.
>
> **Decision 2 (smaller, non-gating) — where the machine's *reasoning* is stored.** Separately from the human sign-off record (Item 5), an open audit finding notes we currently **throw away the machine's stated reasons** for each decision — the record shows the verdict and the reviewer but not the "why," which an AMLR/AMLD6 audit needs. Fixing it is near-zero cost and I recommend folding it into the same first-wave data-model change. The only open question is its *home*: a new "decision reasoning" column on the decision record, **or** a shared audit record other modules also write to. This needs a word with the audit-domain owner but does **not** block starting — I'll default to the new column unless you or that owner prefer the shared record.
>
> Every other item in this plan has a safe default and can start without you.

---

# PART 2 — Build spec (the detail)

Not needed to approve. This is the low-level how: contract edits, files, jobs, tests, invariants, sequence. It respects the golden rules — every new table is a **contract edit to `data_model/contracts/*.yaml`** then a regenerate via `data_model/generate_ddl_erd_from_contracts.py`; **generated `data_model/ddl/*` and the generated `99_views.py` are never hand-edited**; append-only invariants and version-pinning FKs are enforced.

## Golden-rule + factual corrections applied (vs. the source gap doc AND the prior plan draft)

| Source / prior instruction | Correction (verified) |
|---|---|
| §5: add `cdd_dispositions` to `data_model/ddl/01_customers.py` | `ddl/` is **generated**. New table = edit `data_model/contracts/01_customers.yaml`, then regenerate. |
| **Item 6 UBO article cites** (prior plan cited Art. 63(4) for the SMO fallback) | **Wrong article — this is the blocking regulatory fix.** Reg (EU) 2024/1624 (OJ text): **Art. 51** = ownership-OR-control definition; **Art. 52** = the 25%/15% ownership threshold; **Art. 53** = control via other means; **Art. 22(2)** = senior-managing-official fallback when no natural person is found. Art. 63 is *"Obligations of legal entities"* (the register-side duty on the company to hold its own BO info) — a different actor and obligation from the obliged entity's CDD fallback. Every cite of "63(4)" in Item 6 becomes **22(2)**. Substance of Option A (model control + SMO fallback, fail-closed) is unchanged; only the pin was wrong. |
| **Item 7 article cites** (prior plan asserted "Art. 30 = risk-factor EDD", "Art. 31 = refusal") | **Both wrong.** Art. 29/30/31 are **three country-category lists** (strategic deficiencies / compliance weaknesses / specific serious threat). **Art. 34** = *scope of application of EDD* (risk-factor-driven EDD lives here). **Art. 35** = *countermeasures* incl. relationship refusal. Re-label: listed country (Art. 29 et al.) → Art. 34 EDD measures → Art. 35 countermeasure/refusal. **Art. 35 countermeasures are set by the Commission's delegated act per listed country** — the "refuse" rung is READ from the (reference_effective) country-designation record, never chosen by `decision.py`. |
| **Item 9 eIDAS cite** (prior plan: "AMLR Article 22 recognises eIDAS") | Under-pinned. The eIDAS electronic-identification verification means is **Art. 22(6)(b)** specifically (verification by electronic identification meeting Reg 910/2014 at assurance level substantial/high). Art. 22 as a whole is *"Identification of beneficial owners"* — which is why 22(2) is also the SMO fallback above. Cite 22(6)(b) for the eIDAS path. |
| **Item 1 interval config** (prior plan: intervals are "bank policy, no legal constants but the annual anchor") | **Under-pinned on the caps.** Art. 26(2) sets binding MAXIMUMS: ≤12mo for higher-risk, ≤60mo for all others ("shall not in any case exceed"). Add a **config-validation invariant (fail-loud)**: no configured interval may exceed 60mo, and every EDD-scoped customer (Item 7 EDD factors, not just numeric tier=high) must map to ≤12mo. Defaults (low:36/medium:24) are floors-under-a-cap, not free policy. |
| **Item 4 former-PEP decay cite** (prior plan: "Art. 45") | Pin as **Art. 45(2)** (the ≥12-month continued-scrutiny paragraph). Make the floor **absolute**: inside the 12-month window the hit CANNOT be downgraded even if the risk engine would agree; only after the window does the residual-risk check gate the downgrade — and that check must genuinely run for the full window. |
| **Item 8 correspondent** (prior plan: split Art. 36/39) | Split is correct (Art. 36 = EDD assessment + senior-mgmt approval + documented responsibilities; Art. 39 = shell-bank prohibition). **Add:** Art. 36 also mandates the **payable-through-account CDD-satisfaction check** — add it to the respondent questionnaire scope if the corporate lane covers payable-through accounts. |
| **Rule-6 data path** (prior plan step 4: "capture the returned `risk_profile_id`") | **Not buildable as written — the id does not exist to capture.** `RiskScoreResult` (`risk_engine/core/schemas.py:86`) has **no** `risk_profile_id`; `write_profile` mints it via `F.expr("uuid()")` (`persist.py:87`) and discards it; `score_customer`/`rescore_customer` return only `RiskScoreResult`. `_latest_profile_id` (`persist.py:29`, `ORDER BY scored_at DESC`) is a **rule-6 timestamp-derivation anti-pattern AND racy** under concurrent scores — **forbidden as a fallback**. **Fix = an explicit first-wave cross-module Risk Engine return-contract edit** (below): `write_profile` mints the id in Python and **returns** it; `score_customer`/`rescore_customer` return `(RiskScoreResult, risk_profile_id)`. Only then is step 4 truthful. |
| §5 rationale: "generator ENFORCES the split for `cdd_records`" | It does **not**. `HUMAN_DISPOSITION_COLUMNS` (generator L78-81) = `{reviewed_by, review_decision, review_date, review_notes, whitelist_justification, cleared_by, approved_by, disposition_outcome}` — `reviewer` is **not** in the set, so `cdd_records.reviewer` passes generation. #5 is an **audit/design fix** (`docs/reviews/data-model-review.md:54`), not generator-forced. |
| prior plan: chain-walk in `core/ownership_analysis.py` | **Wrong file.** `ownership_analysis.py` is the pure opacity/complexity **SCORER** (`analyse_ownership_chain(findings)->dict`, no I/O). The recursive resolve + threshold-on-multiplied-stake belongs in the **resolver**: `resolve_ubo`/`ownership_lookup` UC functions (`functions/enrichment.py:57,74`) — recursive CTE — or a dedicated Python resolver feeding them. |
| §1: "each review is a NEW cdd_records row… append-only" | `cdd_records` is **`kind=state`** (has `updated_at`), **not** append-only (only `event`/`scd2` are, rule 5). Reviews are new rows **by convention**; F8 flags no uniqueness + two conflicting "decided" definitions. Resolved by the generated `v_cdd_current` below. |
| `cdd_id` "ULID tie-break" (prior plan + `01_customers.yaml:175 comment: ULID`) | **False — both writers mint uuid4** (`persist_batch.py:144 F.expr("uuid()")`; `persist_live.py:250 str(uuid.uuid4())`) — random, not time-sortable. Same defect as F10 (`ownership_structures.resolution_id`). **First-wave fix:** mint `cdd_id` as a real ULID in **both** writers (mirroring the F10 writer fix) and correct the false contract comment, so the `v_cdd_current` tie-break genuinely picks latest. |
| Stale paths | `domain.py`→`modules/kyc/kyc/core/policy.py`; batch spine = `modules/kyc/kyc/orchestration/batch_onboard.py`; `persist_live.py` (`:248 reviewer=routed_to`, `:258 next_review_date … NULL`); `persist.write_cdd_record`→`persist_batch.py:124` (`next_review_date=None` param, `:156 reviewer=decision.routed_to`); audit file is `docs/reviews/data-model-review.md` (there is **no** `kyc-audit-findings-open.md`). |

## The one canonical "current CDD" definition (F8 — resolve before #1)

Add a **GENERATED** view in `emit_views()` (generator ~L464-517, where every peer `_current` view lives): `gold.v_cdd_current` = latest `cdd_records` per `customer_id`, via `ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY completed_at DESC NULLS LAST, cdd_id DESC)`. **This tie-break is only sound once `cdd_id` is a real ULID** (first-wave writer fix above) — otherwise ties on same-day `completed_at` fall to a random uuid = arbitrary, an F8 ambiguity resurfacing at the exact spot we claim to fix it. Adopt **one** "decided" definition — `cdd_status='complete'` with non-null `cdd_decision` — and reconcile the two divergent readers (`batch_onboard.py:52-59` vs `feature_sql.py:22-25`) onto it. **#1 due-selection, #3 stale-detection, and the "no open review in flight" guard all read this one view.**

## Cross-module first-wave dependency — Risk Engine return-contract change (rule 6, blocking for #1/#2)

The rule-6 FK (`trigger_risk_profile_id`, below) needs the persisted profile id at the moment `write_cdd_record` runs. That id is minted inside Risk Engine's `write_profile` and currently discarded. **First-wave edit to `modules/risk_engine`** (not a pure table/endpoint seam — this is a listed cross-module dependency):

- `risk_engine/persist.py` `write_profile(...)`: mint `risk_profile_id` in Python (a ULID, replacing the in-SQL `F.expr("uuid()")`) and **return it** (signature `-> None` → `-> str`).
- `risk_engine/orchestration/score_customer.py` `score_customer(...)`: return `(RiskScoreResult, risk_profile_id)`.
- `risk_engine/orchestration/rescore_on_trigger.py` `rescore_customer(...)`: thread the id through, return `(RiskScoreResult, risk_profile_id)`.
- **Forbidden:** the `_latest_profile_id`/timestamp-reread path as a way to fill the FK (rule 6 + race). It stays only as the champion-chain `previous` link it already is.

All existing callers of `score_customer`/`rescore_customer` (onboarding + batch) unpack the new tuple; the RiskScoreResult they read is unchanged.

## Shared re-CDD spine (the reuse contract — #1 and #2 both call it, per-customer)

**Execution model:** #1 runs a **per-customer loop** over the due set (not set-based) — `decide()` (`decision.py:37`) and `rescore_customer()` are already per-customer, so the only mismatch is the screen step. The prior plan's "reuse `extract_screens.py`" is **miswired**: `extract_screens` (`extract_screens.py:98`) is the **agent-message parser** — a scheduled job has no LangGraph messages. Fix: factor a non-agent per-customer screen helper.

`screen_customer(spark, catalog, customer_id) -> list[screen dict]` — **lane-aware** (this is the substantive scope refinement):
- Read the name(s) from `v_customers_current`. Route the PEP screen **per-lane**: the **wealth** lane calls `enhanced_pep_screening` (NOT `pep_screening`) to match onboarding behavior (`policy.py` LANE_OVERLAYS) — else a periodic re-screen under-catches the near-miss hits that lane exists to find.
- For the **corporate** lane, screen the company **AND every resolved beneficial owner** (read the resolved UBO set via `resolve_ubo`/`v_ownership_structures_current`), matching the corporate onboarding overlay — a periodic re-CDD that skips resolved UBOs is under-inclusive on the highest-risk lane.
- Retail (the bulk of the periodic book) screens the primary name only — unaffected.
- Returns the `{list_type, match_status, matched_entry_id, match_score, screened_against_version}` shape `persist_*` already consume.

Single new module `modules/kyc/kyc/orchestration/re_cdd.py`:
```
run_re_cdd(spark, catalog, customer_id, *, cdd_trigger_type,
          rescore_trigger_type, rescore_reason,
          trigger_screening_id=None, trigger_alert_id=None,
          trigger_risk_profile_id=None) -> cdd_id
```
Steps (identical for periodic and event-driven; the **only** branch is the enum values the caller passes): (1) guard against an existing open review (read `v_cdd_current` + no `in_progress` row); (2) open an `in_progress` `cdd_records` row **with `next_review_date=NULL`** + the trigger type + trigger FK; (3) `screen_customer(...)`; (4) `(result, risk_profile_id) = rescore_customer(..., rescore_trigger_type=<caller's>, rescore_reason=<caller's>)` via the tables/endpoint seam — **the returned `risk_profile_id` is the value captured**; (5) `decide()`; (6) `write_cdd_record()` (`persist_batch.py:124`) passing `next_review_date` **and** `trigger_risk_profile_id = risk_profile_id` from step 4 (the row the decision scored against — rule 6).

**Trigger provenance is threaded, not hardcoded (reuse-seam fix):** `run_re_cdd` is shared by #1 and #2, so `rescore_trigger_type` must be the **caller's**, not a hardcoded `'periodic_review'`. Map at the caller: periodic path → `periodic_review`; event-driven → `screening_hit`/`alert`/… matching the actual event. `rescore_customer` already requires `rescore_trigger_type`+`rescore_reason` — thread them.

**Fail-closed orchestration (rule 4):** on rescore/screen failure, leave the row `in_progress` (or force `escalate` with reasons); **never** clear the decision or roll `next_review_date` forward. `decide()` is already fail-closed on an unscored input.

---

## First-wave contract edit (ONE regenerate for #5 + #2 + F1)

Bundle all `01_customers.yaml` edits into a **single** contract→DDL→ERD regeneration:

**(a) New table `cdd_dispositions`** — `kind: event` (append-only), `writer: kyc`. It is the **`screening_dispositions` mirror PLUS two decision-provenance columns** (`from_decision`/`to_decision` — present on neither `screening_dispositions` nor `case_dispositions`; they pass Invariant A because they are not in `MACHINE_OUTPUT_COLUMNS`, so are safe to add):
```
description: "Reviewer dispositions of CDD/EDD decisions (KYC-014, AMLR/AMLD6) — a human's
  judgement of a machine verdict; append-only events, the latest disposition per cdd_record is
  its current human outcome. The machine verdict on cdd_records stays immutable. Dedup key (cdd_id, reviewed_at)."
columns:
  disposition_id STRING pk (ULID)
  cdd_id STRING fk cdd_records.cdd_id not_null
  disposition_outcome STRING not_null enum:[concur, override, reroute, senior_approval]   # senior_approval = SMO sign-off (Item 4)
  from_decision STRING       # machine verdict as-found (provenance — not in screening_dispositions)
  to_decision STRING         # human verdict (provenance — not in screening_dispositions)
  rationale STRING not_null pii   # mandatory — never dismissed without a reason
  reviewed_by STRING not_null     # enforced human-disposition column name; the human sign-off lives HERE, only here
  reviewed_at TIMESTAMP not_null
```
> The **`Dedup key (cdd_id, reviewed_at)`** sentence is mandatory — generator Invariant E (`generate_ddl_erd_from_contracts.py:177-181`) hard-fails any `kind:event` table whose description omits it, so the regenerate would **ERROR** without it.

**(b) `cdd_records.trigger_risk_profile_id`** (F2, rule 6):
```
{name: trigger_risk_profile_id, type: STRING, fk: customer_risk_profiles.risk_profile_id,
 comment: "The exact risk-profile row this decision was SCORED AGAINST (pins the version used, rule 6) —
           populated on every batch/periodic/event-driven row from the id score_customer/rescore_customer now
           return. Also the causal link when cdd_trigger_type=event_driven from a tier change.
           NULL only on the LIVE path until a live score is persisted (F2a)."}
```
F2a: the live path reads the endpoint tier (not persisted) so the FK is NULL there — folded into the same capture mechanism (the live path has no persisted profile id to return yet; batch/periodic capture the returned id from step 4). The verify.py invariant below is written fail-closed-on-batch/periodic, exempting live-origin rows.

**(c) `cdd_records.decision_rationale`** (F1, High — Decision 2): `{name: decision_rationale, type: STRING, pii: true, comment: "Machine decision reasoning (decide().reasons / evidence_summary) — the 'why', distinct from the human rationale on cdd_dispositions; both required for an AMLR/AMLD6 audit"}`. **Default home = this column**; if the audit-domain owner prefers `audit.decision_summaries`, that is Decision 2's alternative and moves the write there instead. Both persist paths must **write** it (batch currently discards `decision.reasons`; live validates then drops `evidence_summary`).

**(d) `cdd_records.reviewer` semantics (audit-finding closure):** retained as **machine routing metadata** (`decision.routed_to` — which escalation queue), documented as such in the comment; the human sign-off lands **exclusively** in `cdd_dispositions.reviewed_by`.

**(e) `cdd_id` ULID (first-wave writer fix):** mint `cdd_id` as a ULID in both `persist_batch.py` and `persist_live.py`; correct the false `comment: ULID` on the contract to match reality (now true).

Regenerate once. Then the per-item builds below touch only writers/jobs/UC-functions.

---

## Item 1 — Perpetual-KYC periodic review job (KYC-041) · L

**Config (`modules/kyc/kyc/core/policy.py`):** `REVIEW_MONTHS_BY_TIER = {low: 36, medium: 24, substantial: 12, high: 12}` — institution-configurable DEFAULTS pending AMLA RTS, versioned in module config. **Art. 26(2) caps (fail-loud config-validation invariant):** startup asserts no configured interval > 60, and that every EDD-scoped customer (Item 7 EDD factors, not only numeric tier=high) maps to ≤ 12. A future editor setting `medium: 72` must **abort startup**, not silently breach the 5-year cap.

**`next_review_date` population (close the NULL hook on all paths):**
- `persist_batch.py:124 write_cdd_record` — compute `completed_at + REVIEW_MONTHS_BY_TIER[tier]` for `onboard`/`complete` rows; **write NULL on `in_progress`**.
- `orchestration/batch_onboard.py` row-build (hardcodes `None`) — wire the computed value.
- `persist_live.py:258` — wire the computed value; `in_progress` stays NULL.

**Job:** `modules/kyc/notebooks/periodic_review.py` + `modules/kyc/resources/kyc_periodic_review_job.yml` (daily quartz cron, serverless **client "5"**, `environment_key: kyc_env`, `notebook_path: ../notebooks/periodic_review.py` — mirrors `kyc_batch_job.yml`). **DAB registration is automatic**: the include is a glob (`modules/*/resources/*.yml`, `databricks.yml:10`).

**Due-selection (over `v_cdd_current`):** rows where `cdd_status='complete'` **and** `next_review_date <= current_date`, and the customer has no `in_progress` `cdd_records` row → `run_re_cdd(..., cdd_trigger_type='periodic_review', rescore_trigger_type='periodic_review')`. The guard is tight only because the spine writes `next_review_date=NULL` on the in-progress open (step 2) — enforced by a verify.py invariant below, not assumed.

**Depends on:** first-wave regenerate (#5 human sign-off; #2 FK; ULID `cdd_id`) **and the Risk Engine return-contract change** (step 4's captured id). The automated re-run doesn't hard-block on #5, but the "human signed off" story does.

**Tests:** interval-by-tier correctness; **config-cap invariant aborts on >60mo / >12mo-for-EDD**; due-selection reads `v_cdd_current`, picks latest-complete only (ULID tie-break picks genuine latest on same-day ties); `trigger_risk_profile_id` non-null on every completed **batch/periodic** row and equals the step-4 returned id; rescore/screen failure leaves `in_progress` + does **not** advance `next_review_date` (fail-closed); a completed review writes a new row, never mutates the prior. **Effort: L.**

## Item 2 — Event-driven refresh (KYC-040, KYC-044) · L — ✅ BUILT (2026-07-29, reworked)

**Architecture (see `docs/kyc-040-event-driven-design.md`):** one principle — **a trigger decides WHO to
re-check; the CDD decides WHAT.** ONE table-update-triggered dispatcher job (`afc_kyc_event_refresh`,
`notebooks/refresh_dispatch.py`) watches every change table; when one commits it reads
`{{job.trigger.table_update.updated_tables}}`, builds the affected cohort from that source's delta, and
runs the SAME set-based CDD the batch uses via `orchestration/refresh_cohort.py` (guard → rescore? →
re-screen all lists → `decide` → set-based write). No per-trigger verdict logic (decide() already maps
sanctions→fail, pep→review), no whole-book scan, no per-customer loop, no per-list job.

**Three built triggers, each a delta cohort:**
- **risk profile change** (`customer_risk_profiles`) — champion tier moved past the profile the current
  CDD pinned; `rescore=False` (score already moved).
- **customer attribute change** (`customers_individuals`/`_legal_entities`) — current scored attributes
  drifted from the champion score's baseline snapshot (contract-mandated diff; onboard-immune since a
  fresh customer's current == scored); `rescore=True` (an input moved).
- **screening list update** (`sanctions_lists`/`pep_lists`/`watchlists`) — previously-clear customers
  matching a designation added since the prior list version (delta ⨝ book, one pass); `rescore=False`.

**SEAM (KYC-044):** `event_refresh.refresh_on_alerts(customer_ids, reason)` — the push entry point a
monitoring module (Module 3, not built) calls; ships tested, fail-closed on missing provenance.

**Boundary:** the list match uses KYC's exact/`LIKE` screening functions; fuzzy-at-scale (SCR-003) and
the formal customer-base re-screen (SCR-002) are Module 2's — documented, not hidden.

**Enabling refactor:** `batch_onboard`'s screen + decide passes extracted as
`_review_cohort(cohort_table=…)` + `persist_cohort_decisions(items, cdd_trigger_type)` — one set-based
engine shared by onboarding and refresh.

**Tests:** `test_kyc_refresh_cohort.py` — the alert seam fail-closed guards; `persist_cohort_decisions`
threads each cohort item's trigger FK (screening/alert/risk-profile) + derives cdd_status from the
lifecycle-agnostic verdict. verify.py `event_driven_without_trigger` (every event_driven row pins a
screening/alert/risk-profile FK). **Effort: L.**

## Item 3 — Stale-CDD + review-completion tracking (KYC-042, KYC-043) · M

**Cite:** staleness = **Art. 26 (ongoing monitoring)**.
- `v_cdd_stale` = **GENERATED** in `emit_views()` (customers whose `v_cdd_current.next_review_date < current_date`).
- `v_cdd_review_completion` = **KYC-owned** reporting view (due-in-window vs completed-`periodic_review` count) in `modules/kyc/notebooks/kyc_gold_views.py`.
- **Wiring:** add a task that **runs** `kyc_gold_views.py` (fold into the periodic-review job or setup task); the generated `v_cdd_stale`/`v_cdd_current` are created by the existing DDL-setup task that runs `99_views.py`, so only the reporting view needs a runner.
- Surface `v_cdd_stale` as a `verify.py` invariant + optional AMLA-RTS completion-rate metric. **Depends on #1.** **Effort: M.**

## Item 4 — SMO approval + former-PEP decay (KYC-025, KYC-027) · M

**Former-PEP decay — UC-function change, BOTH functions, no schema change:** extend `pep_screening` **and** `enhanced_pep_screening` (`screening.py:59-73` and `:76-100`) `RETURNS TABLE(...)` + `SELECT` to surface `public_function_end_date` **and** `pep_status` (both read `pep_lists WHERE effective_to IS NULL` — the currently-effective version; a current→former transition is a NEW effective version of the same `pep_entry_id`, so the decision reads/pins the version it evaluated, rule 8). `02_screening.yaml:49 public_function_end_date` and `:50 pep_status current|former` already exist — no schema change. Confirm the synthetic seed populates `public_function_end_date` for `former` PEPs. Decay rule in `decision.py`, **Art. 45(2) as an absolute floor**: (1) inside `public_function_end_date + 12mo` → **never** downgrade, even if the risk engine agrees; (2) only when past the floor **and** the risk engine's fresh judgment agrees → downgrade hit to informational. Date-only downgrade = fail-open. Linked family/close-associates (`linked_pep_entry_id`) decay **with** the principal.

**SMO sign-off:** `senior_approval` disposition-outcome on `cdd_dispositions` (#5), not a new column. **Honest limitation:** no users table by design — SMO is enforced by disposition-**type** convention, not authenticated seniority. Cite Art. 42(1)(a) (Art. 26(4)(e) lists senior-mgmt approval among EDD measures). KYC-026 (mandatory verified SoW for PEPs) stays **PARTIAL**. **Depends on #5.** **Effort: M.**

## Item 5 — Human case pack + append-only disposition (KYC-014, fixes the top audit finding) · M

Contract edit is in the **first-wave regenerate** above (table `cdd_dispositions` + `reviewer` semantics). **Invariant (`verify.py`):** no `escalate`/`reject` acted on by a human without a matching `cdd_dispositions` row. **Case pack:** define the contract (identity + screens + docs + score + narrative) here; it is the **review module's** read surface — confirm with the review-module owner (Bart). **Sequence-critical:** first in build order — unblocks #1 human sign-off, #4 SMO, #8. **Effort: M.**

## Item 6 — UBO threshold + chain walk (KYC-006, KYC-007) · M — **carries Decision 1**

**Config:** `OWNERSHIP_THRESHOLD` in `policy.py` (default 0.25, settable 0.15 — Art. 52).

**Resolver location (corrected):** recursive chain-walk lives in the **resolver** — `resolve_ubo`/`ownership_lookup` UC functions (`functions/enrichment.py`) as a recursive CTE, or a dedicated Python resolver feeding them — **not** in `ownership_analysis.py` (the pure opacity scorer, unchanged). **Indirect stake multiplied down the chain THEN thresholded**, never edge-thresholded.

**The fork (Decision 1):**
- **Option A (contract change):** add to `beneficial_owners` a `control_via_other_means` flag (Art. 53) + a senior-official-fallback designation; resolve by ownership (Art. 52) **OR** control (Art. 51/53); when no natural person is found, apply the **Art. 22(2) SMO fallback** rather than returning "unresolved."
- **Option B (interim):** percentage + chain-walk only; **explicitly document** the missing control limb + Art. 22(2) fallback as a tracked gap. Under-inclusive; returns "unresolved" where the law requires a fallback (fail-open) — accepted-risk call for the user.

**Verify seed** populates `ownership_percentage` + owner-type per edge. **Effort: M.**

## Item 7 — Tiered high-risk-country EDD + factor triggers (KYC-030, KYC-032) · M

**Article map:** three EU **lists** — Art. 29 (strategic deficiencies), Art. 30 (compliance weaknesses), Art. 31 (specific serious threat). **Responses** — Art. 34 (**scope of EDD**, incl. risk-factor-driven) and Art. 35 (**countermeasures**, incl. relationship refusal). FATF grey/black **feed** the EU lists but are not themselves automatic tiers. Map the designation → graded response in `decision.py` using `check_sanctioned_country`'s returned tier: listed country → Art. 34 EDD measures → Art. 35 countermeasure/refusal. **The Art. 35 countermeasure set (incl. the "refuse/restrict" rung) is READ from the reference_effective country-designation record — never invented by `decision.py`** — so the bank applies exactly the countermeasure the delegated act mandates, no more, no less. Add an explicit EDD-trigger factor set (PEP, high-risk-country nexus, complex ownership, net-worth) that forces `cdd_type='edd'` independent of the numeric tier (Art. 34 scope) — and that same EDD-scoped set feeds Item 1's ≤12mo review cap. **Effort: M.**

## Item 8 — Correspondent-banking EDD (KYC-031) · M · **gated on #4/#5**

Corporate-lane sub-flow: respondent-institution questionnaire capture + written-rationale + SMO approval (**Art. 36** EDD assessment), the **payable-through-account CDD-satisfaction check** where the corporate lane offers such accounts (Art. 36), plus shell-institution **hard block (Art. 39)**. Evidence as `edd_evidence` document type. **Blocking dep: #4/#5 (SMO + disposition).** **Effort: M.**

## Item 9 — eIDAS identity (KYC-005) · M · **gated on procurement**

Alternative verification source writing `customer_identity_verifications` with `verification_source='eidas'` (enum + NULL-`document_id` path already modelled). **Art. 22(6)(b).** Scope as an external-IdP connector. **Blocking dep: external eIDAS provider selection (procurement/design) — the largest external unknown.** **Effort: M.**

## Item 10 — BO-register change monitoring (KYC-045) · M · **gated on register feed**

Scheduled diff of `beneficial_owners` vs a (mock or real) central-register feed; on divergence, open an `event_driven` refresh (reuse #2) and record `beneficial_owner_verifications.verification_outcome='discrepancy_found'` — **fail-loud, never silently reconcile**. **Art. 24 discrepancy REPORTING to the registrar is a reporting-module handoff — out of this module.** **Blocking dep: register feed source (mock for the accelerator); #2 spine.** **Effort: M.**

---

## Build sequence

1. **First-wave contract regenerate + Risk Engine return-contract change** (ONE data-model cycle + one cross-module edit): `cdd_dispositions` (#5) + `trigger_risk_profile_id` (#2/F2) + `decision_rationale` (F1) + `reviewer` semantics + `cdd_id`→ULID in both writers + generated `v_cdd_current`/`v_cdd_stale`; **and** `write_profile`/`score_customer`/`rescore_customer` return the persisted `risk_profile_id`. Small, closes all three HIGH findings on the table and makes step-4's rule-6 capture buildable before anything is edited further.
2. **#1 periodic review** (spine `re_cdd.py` with the lane-aware `screen_customer` + threaded trigger provenance + `next_review_date` wiring + law-cap invariant + daily job) — headline KYC-041, delivers pKYC end-to-end.
3. **#2 event-driven** + **#3 stale/completion** — complete the pKYC suite (KYC-040/042/043/044).
4. **#4 PEP/SMO** (both PEP screens extended), **#6 UBO** *(after Decision 1)*, **#7 tiered EDD** — depth items, parallelizable.
5. **#8 correspondent**, **#9 eIDAS**, **#10 BO-register** — longer-lead, each externally gated (SMO chain / procurement / register feed).

**Out of scope:** KYC-033 (crypto EDD). `create_account` correctly dropped — the `cdd_records` row **is** the outcome.

**Cross-module / external gates:** **Risk Engine return-contract change (first-wave, in-repo)**; #2 alert-loop → Module 3 (monitoring, not built); #8 → #4/#5; #9 → eIDAS procurement; #10 → register feed + reporting-module handoff for Art. 24 filing. **Decision 2 (F1 home)** → audit-domain owner, non-gating.