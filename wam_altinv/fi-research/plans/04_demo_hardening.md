# 04 · Demo Hardening — making the FI Research Intelligence demo *land*

> **Purpose:** the four screens are built, live, and individually correct (`03` A0–A6). This doc is the
> macro-level pass: what turns "four screens that work" into **one demo that lands in front of an
> executive audience** — narrative cohesion, repeatability, reliability, and the rough edges a live
> click-through surfaces.
> **Status:** PLAN. Written 2026-06-09 from a full click-through of the deployed/dev app.
> **Scope note:** app-side items live in `app/`; data-realism items are in the `data/` pipeline.

---

## 0. How to read this

Three lenses, in priority order:
1. **P0 — Correctness on screen.** Things currently rendering *wrong* or contradictory. These quietly
   destroy credibility in a demo. Fix first.
2. **P1 — Narrative & interaction completeness.** The demo is four standalone screens; the win is one
   continuous Boeing story + no dead-ends. Plus a clean reset so every run starts fresh.
3. **P2 — Polish.** FOUC, truncation, spacing, formatting — cumulative professionalism.

Plus a **Data-realism** track (separate repo area) and a **Macro "make it land"** section (the
strategic moves: guided run-of-show, demo reset, cross-screen links, reliability).

---

## 1. P0 — Correctness bugs (fix first)

- [ ] **Boolean-as-string coercion (cross-cutting, HIGH).** Analytics results return BOOLEAN / computed
  boolean columns as the **string `"false"`**, which is **truthy** in JS. Visible failure: S2 **IPS
  constraint checklist shows "Breach" on all 5 rows** — including the two that read "within policy" and
  the duration row that's *within* band (0.18y < 0.30y). This is a credibility-killer (a "Breach" badge
  next to "within policy"). Same root cause likely affects: S3 experiment-grid **NLP dots / NLP on-off
  filter**, S1 briefing **NLP** usage, S4 **is_ig / all_constraints_ok**. **Fix:** add a `bool(v)` helper
  (`v === true || v === 'true' || v === 't' || v === 1`) and apply to every boolean column read
  (mirrors the existing `n()` number and `asTags()` patterns). Audit all `useAnalyticsQuery` boolean uses.
- [ ] **S1 Research Briefing table is clipped (HIGH).** At the half-width card, the **Spread Δ7d,
  X-source, and "Start memo"** columns are cut off the right edge — so Boeing's cross-source **HIGH**
  signal and the **"Start memo"** CTA (a headline interaction) aren't visible without discovering a
  hidden horizontal scroll. **Fix:** make the briefing the full-width row (stack doc-intel above/below),
  OR drop to the essential columns at this width with the rest behind a row-expand, OR give the table a
  visible horizontal scroll. The flagged row's signals must be visible on load.
- [ ] **Demo doesn't start fresh (HIGH, repeatability).** Lakebase state persists across runs, so the
  app currently opens with S2 escalation **already "APPROVED & ROUTED"** (maker+checker from prior
  testing) and S3 Research Memory showing **"1 saved"**. The "approve → route" wow and the "save config"
  wow are already spent. **Fix:** a **demo-reset** path — clear `app.escalation_approvals` +
  `app.saved_experiments` (+ `app.audit_log`) before a demo. Options: a hidden `/api/demo/reset` route,
  a small reset control gated behind the DEMO badge, or a documented one-liner. (See §3 Macro.)

---

## 2. P1 — Narrative & interaction completeness

- [ ] **Inert green strategy cards (S2, MEDIUM).** The 4 green strategy cards look clickable but do
  nothing; only the RED Active Duration IG drives the workspace. Either (a) make a card click swap the
  workspace to that strategy (showing a clean "no breach — all constraints satisfied" state for green
  ones), or (b) visually mark them as status tiles, not buttons. Today it reads as a dead-end.
- [ ] **Dead action buttons (MEDIUM).** "Download PDF" (S4 one-pager), "Export PDF / For compliance"
  (S2 audit trail) do nothing on click. Either wire them to generate a real artifact (client-side
  PDF/markdown blob is enough) or make the no-op obvious. A presenter clicking a dead button mid-demo is
  a bad look. ("Send to CRM" greyed is fine — clearly disabled.)
- [ ] **No cross-screen Boeing through-line (MEDIUM→HIGH for the story).** Each screen is standalone;
  the demo's power is the *same Boeing arc* across all four (S1 flags it → S2 the mandate breach → S3 the
  alt-signal that caught it early → S4 manages its active risk down / excludes it). Add contextual
  **deep-links** ("see this in Strategy Sentinel →", "the signal that caught this →") and/or a short
  narrative ribbon so the audience feels one story, not four tools. (See §3.)
- [ ] **Research Memory tags show raw JSON (S3, LOW-MED).** Tags render as `["universe:IG_plus_HY"]`,
  `"objective:blended"`, `"nlp:on"]` — `asTags()` splits on comma but doesn't strip `[ ] "`.
  **Fix:** strip brackets/quotes (and ideally prettify `universe:IG_plus_HY` → `IG_plus_HY`).
- [ ] **"Start memo" / "Explain" / chat depth (MEDIUM).** S1 "Start memo" opens a templated dialog
  (good) but "Open full memo" is a dead button. S2 supervisor chat is single-turn only (no follow-ups —
  by design for cache, but a presenter may try a follow-up). Decide + label the boundaries.

---

## 3. Macro — what actually makes it land

> The strategic layer. These are the moves that change the *demo experience*, not just fix pixels.

- [ ] **Demo-reset & seed (P0-adjacent).** One action that returns the app to a pristine, repeatable
  start: clears Lakebase demo tables and (optionally) pre-warms the MAS answer cache for the scripted
  prompts so the first "Ask the supervisor" is instant. Without this, the 2nd demo of the day is worse
  than the 1st. Build `/api/demo/reset` + a tiny control (or a `make demo-reset`).
- [ ] **Guided run-of-show / presenter mode.** A lightweight "story" overlay or a `?tour=1` mode that
  sequences the Boeing arc across the four screens with one-line talking points per stop. Even a
  one-page `DEMO_SCRIPT.md` (open S1 → run screen → Boeing #1 → jump to S2 → run cascade → approve →
  S3 "what caught it" → S4 "manage it down") dramatically de-risks live delivery.
- [ ] **Cross-screen continuity.** Make Boeing the literal hyperlink spine (see §2). Bonus: a persistent
  "Boeing — fallen angel" context chip in the top bar that's clickable from any screen.
- [ ] **Reliability & perceived speed.** MAS is ~15–20s (sometimes 60s+). Ensure: (a) the answer cache +
  a **prefab fallback** for the exact scripted chip prompts so demoed questions are instant/guaranteed;
  (b) clear streaming/trace affordance (present) ; (c) graceful **error states** on every query (today a
  failed/slow analytics query shows a skeleton indefinitely — add timeout + retry/error copy).
- [ ] **"Real, not a mock" reinforcement.** Architecture-bar chips are great — make sure **every** chip
  resolves to a live asset (verify the dashboard chip target exists), and consider a small "data
  freshness / as-of 2026-06-03" stamp so the as-of date is explicit and consistent across screens.
- [ ] **Empty/initial states.** S4 opens to five tall empty step cards (lots of dead vertical space
  before "Run agent"); S1 opens pre-run with a long document list dominating. Tighten the pre-interaction
  state so the *first thing the audience sees* is inviting, not sparse-or-overwhelming.

---

## 4. P2 — Polish

- [ ] **Theme FOUC / inconsistency.** Navigating between screens showed inconsistent light/dark (a
  light flash before `next-themes` applies `.dark`). Add the blocking theme script / `suppressHydration`
  so theme is stable and persists cleanly across navigation.
- [ ] **Sidebar label truncation.** "Alternative Signal Engi…" is clipped in the sidebar — widen,
  shorten the label, or tooltip it.
- [ ] **Experiment grid not sortable (S3).** Column headers look sortable but aren't. Add click-to-sort
  (or remove the affordance). Same for the S1 briefing table.
- [ ] **Number/format consistency.** Audit signs, decimals, units (bps/%/y) across screens for a single
  house style.
- [ ] **S1 document list length.** 20+ docs push citations far down — cap to recent N with a "show all",
  or move citations above the fold.

---

## 5. Data-realism track (in `data/`, not the app)

- [ ] **S1 AND-query returns only Boeing** (covenant<0 AND spread>0 AND tone<0). The doc's wow expects
  **3 names**. Engineer **2 more deteriorating issuers** so the screen returns 3 (NEXT_STEPS #4).
- [ ] **Turnover 12% vs doc 6.2%** — reconcile `opt_summary.turnover_pct` with the PRD narrative.
- [ ] **"28 issuers" copy vs 44 actual.** Home/PRD say 28 IG/HY issuers; the watchlist has 44. Align the
  copy or the data so the number is consistent everywhere.
- [ ] **Delete 4 superseded API-built dashboards** (`01f15fbc…`) — registry cleanup (ASSETS.md).

---

## 6. Suggested sequence

1. **P0 bugs** (boolean coercion, S1 table clip, demo-reset) — half a day; biggest credibility lift.
2. **Macro: demo-reset + DEMO_SCRIPT.md + cross-screen links** — the "lands as one story" layer.
3. **P1 interaction gaps** (green cards, dead buttons, tags).
4. **P2 polish + data-realism** as time allows.

**Definition of "demo-ready+":** a presenter can open the app cold, run the Boeing arc end-to-end across
all four screens with zero dead-ends or contradictory UI, reset it in one action, and every "wow"
(ranked briefing, agent cascade + approve, the certified signal, the ESG re-run) fires reliably.
