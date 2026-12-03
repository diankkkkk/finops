# Real-time FSI Credit Decisioning with Lakebase — Demo Script

## Overview

This demo shows how **Databricks Lakebase** collapses a fragmented, three-system credit decisioning stack — separate training environment, external feature store, and model serving layer — into a single unified platform. The result is sub-15ms p95 feature lookups, native Unity Catalog lineage from raw data to regulatory audit, and a champion/challenger model governance framework, all without external infrastructure.

**Sub-industry:** Banking & Payments (with an Insurance / Bancassurance extension)
**Primary Databricks products:** Lakebase, Delta Lake, MLflow (Unity Catalog model registry), Databricks Workflows, Databricks Apps, Unity Catalog
**Demo duration:** ~5 minutes (banking segment); ~5 minutes additional for insurance/bancassurance extension

---

## Pre-Demo Checklist

Before presenting, confirm the following:

- [ ] The Databricks App is deployed and accessible via browser
- [ ] Open the app and run the **APPROVE scenario** customer first — this warms the model cache and connection pool
- [ ] Confirm both status indicators in the app sidebar show green: **Model** and **Lakebase**
- [ ] Have the reference architecture diagram ready to share (fullscreen) for the architecture beat
- [ ] Decide which segment to lead with: **Banking** or **Insurance**
- [ ] Know your audience persona: Credit/Risk Officer, Head of Data Science, or CRO

---

## Demo Script — Banking Segment (~5 Minutes)

### [0:00 – 0:30] Opening: The Problem

**What to show:** The app landing page with the segment selector.

**What to say:**

> "Most banks running credit decisioning today are operating across three separate systems: a training platform, an external feature store — Redis, Cassandra, or a managed service — and a model serving layer. That means three on-call rotations, three observability stacks, and three separate audit logs to correlate when a regulator asks why a specific customer was declined. Lineage is reconstructed after the fact, not native.
>
> What we're going to show is how Databricks Lakebase collapses all three into one platform — one catalog, one lineage graph, one team to operate."

**Value to emphasize:** Operational simplicity, audit readiness, elimination of external infrastructure.

---

### [0:30 – 1:30] Step 1: APPROVE Decision — Technical Analyst View

**What to show:** Select **Banking** on the landing page → click **Technical Analyst** → enter the APPROVE scenario customer ID (e.g., customer `62850` as an illustrative example).

**What to say:**

> "The moment I enter a customer ID, the app fires a feature lookup against Lakebase — that's a PostgreSQL-compatible endpoint backed by a B-tree index on the customer key. Feature retrieval comes back in roughly 4 milliseconds. Compare that to 80–300 milliseconds on an external bureau API or a Redis-backed feature store. That latency gap is exactly why training-serving skew exists in traditional stacks: the features the model was trained on and the features served at inference time come from different systems with different freshness guarantees. Here, they're the same table."

**Point out on screen:**

- **Tier and KYC chips** — labeled inline: Tier: PREMIUM, KYC: PASS, PEP: CLEAR, Fraud Velocity: LOW. Emphasize that model risk teams need labels, not just colors, for audit documentation.
- **Score vs. cutoff display** — the raw model probability against a defined cutoff (e.g., 0.849 vs. 0.500). Clarify: *"This is not '85% model confidence' — it's the estimated repayment probability. The decision is made against the cutoff, not a percentage."*
- **5 Cs of Credit grouping** — Character, Capacity, Capital, Conditions, Profile. *"We didn't invent new vocabulary. We mapped the feature vector onto the framework a credit underwriter already uses."*
- **Open Banking income verification** — income confidence percentage shown inline. *"This is the thin-file use case: a customer with limited bureau tradelines resolved via transaction data. Open Finance in Brazil alone has 62 million active consents."*
- **Model Governance panel** — model name, version, alias (`champion`), MRM status visible on the decision screen. *"SR 26-2 requires a model inventory with materiality tracking. This is it — on the decision screen, not in a separate report the model risk team maintains offline."*
- **Cross-sell panel** (appears on APPROVE) — propensity scores for Credit Protection, Auto Insurance, Life Insurance. *"Same feature vector, no separate batch run. The features are already in Lakebase. This is how bancassurance digital leaders run next-best-offer: credit approval triggers real-time product propensity."*

**Value to emphasize:** Feature consistency between training and serving, explainability for ECOA/GDPR/LGPD adverse action notices, MRM governance on the decision screen.

---

### [1:30 – 2:00] Step 2: Champion/Challenger — Model Selector

**What to show:** Switch the model selector in the sidebar from **LightGBM** to **XGBoost**, then to **Logistic Reg (calibrated)**. Re-run the same customer.

**What to say:**

> "Same customer, same feature vector, different model. The model comparison panel shows scores from all three models side by side — LightGBM as champion, XGBoost and calibrated Logistic Regression as challengers. The active model is highlighted. This is SR 26-2 and CMN 4.557 champion/challenger infrastructure. Not a slide — a working implementation.
>
> The logistic regression uses isotonic calibration. When the capital team asks whether a predicted 5% probability of default means 5% actual default rate — isotonic calibration is the answer. IFRS 9 provisioning and Basel IV IRB require calibrated PD estimates, not just ranking scores. The Brier Score in the governance panel measures exactly that calibration quality."

**Value to emphasize:** Champion/challenger governance, IFRS 9 / CECL calibration requirements, model comparison without exporting data to a separate environment.

---

### [2:00 – 2:30] Step 3: KYC Flag — Compliance Override

**What to show:** Enter the KYC FAIL scenario customer ID (e.g., customer `941` as an illustrative example).

**What to say:**

> "This customer's model score clears the threshold — the model would approve. But three derogatory marks trip the KYC compliance gate. Declined, regardless of model score. The audit trail shows both outcomes side by side: the model recommended approve, the compliance rule declined. Both captured, both traceable to the same Lakebase feature vector.
>
> This separation matters for regulators. The model risk team can validate model performance independently of compliance outcomes. The compliance team can see exactly which feature triggered the gate. One URL, one audit entry."

**Value to emphasize:** Separation of model risk and compliance risk in the audit trail, BACEN BCB 303 / FCRA adverse action documentation, FATF Recommendation 12 (PEP is EDD, not auto-decline).

---

### [2:30 – 3:30] Step 4: Risk Officer Portfolio View

**What to show:** Navigate back to the landing page → click **Risk Officer**.

**What to say:**

> "Same Lakebase tables. Every decision you just ran shows up here in real time — no ETL, no overnight batch, no stale numbers. The analyst and the risk officer are looking at the same data."

**Point out on screen:**

- **Score Distribution** — x-axis in FICO bands (300–850), not raw model scores. *"Risk officers read FICO, not logit outputs. We translated the model score into the vocabulary the CRO already uses."*
- **Approval Rate trend** — automatic flag when rate drops more than 5 percentage points over recent decisions. *"Anomaly detection built into the portfolio view — the risk officer sees a signal before it becomes a problem."*
- **Decision Mix donut** — click APPROVE or DECLINE to drill into top reason codes. *"The CRO sees what's driving declines without scrolling a live feed. RC01 — credit score below threshold — is the top driver. That's an actionable insight for product and underwriting policy."*
- **Live decision feed and manual review queue** — borderline decisions surfaced automatically.

**Value to emphasize:** Real-time portfolio visibility, no separate BI layer required, regulatory-ready reason code reporting.

---

### [3:30 – 4:30] Step 5: Architecture Walk

**What to show:** Open the reference architecture diagram fullscreen.

**What to say:**

> "Let me show you what's actually happening under the hood. One PostgreSQL-compatible endpoint, three Lakebase tables: a feature table for real-time lookup with a B-tree primary key index, a credit limits table for the limit check, and a decision log written at decision time to both Delta and Lakebase simultaneously.
>
> The full decision loop — feature lookup, limit check, LightGBM inference, reason codes — runs at p99 under 22 milliseconds at 100 concurrent requests. The SLA target is 50 milliseconds. That's a benchmark notebook you can run in your own environment.
>
> Unity Catalog lineage covers the entire chain: raw synthetic data through the bronze and silver Delta tables, through the feature sync to Lakebase, through the MLflow-registered model, to the decision log. One lineage graph in Catalog Explorer. When the regulator asks 'show me where this decision came from,' that's a single URL."

**Value to emphasize:** Sub-50ms SLA with headroom, end-to-end UC lineage as the audit artifact, no external infrastructure required.

---

### [4:30 – 5:00] Closing: The Pitch in One Sentence

**What to say:**

> "Train on Delta, serve real-time features from Lakebase in under 15 milliseconds p95, log every decision back to Delta, audit the full pipeline through Unity Catalog lineage — without a single external system. Three on-call rotations become one. Three audit logs become one lineage graph. That's the Databricks unified platform for FSI decisioning."

---

## Extension: Insurance Segment (~5 Additional Minutes)

If the audience includes insurance or bancassurance stakeholders, extend the demo after the banking segment.

### [+0:00 – +0:30] Segment Switch

**What to show:** Return to the landing page → select **Insurance**.

**What to say:**

> "The same Lakebase architecture, the same MLflow model registry, the same Unity Catalog lineage — but the domain framing shifts to actuarial underwriting. Underwriting today is a batch overnight process. The adjuster gives a quote 24 hours after application. Competitors with real-time scoring are closing before the callback."

---

### [+0:30 – +1:30] Underwriting Decision

**What to show:** Click **Underwriting Analyst** → enter the same APPROVE scenario customer.

**What to say:**

> "Lakebase feature lookup in 4 milliseconds. Actuarial score computed from age, adverse financial events, and premium payment reliability. Open Insurance data pulled in parallel: three years of cross-insurer claims history, policy count, realized loss ratio — from the OPIN program under SUSEP Circular 662, live since 2024. Most carriers have not ingested this into their underwriting flow yet."

**Point out on screen:**

- **Actuarial Score and Risk Class chip** — Preferred / Standard / Substandard. *"Score in the Substandard band triggers an automatic rate-up of +20%. Decision: APPROVE (Rated Up). We don't decline elevated-risk customers — we price them correctly."*
- **Open Insurance panel** — claims count, policy count, loss ratio. *"A loss ratio above 1.0 means the insurer paid out more in claims than it collected in premiums. That's a strong adverse underwriting signal, and it's now in the real-time decision loop."*
- **Underwriting Risk Profile grouping** — actuarial groups, not the 5 Cs. *"The framing the actuary uses, not the credit underwriter."*

---

### [+1:30 – +2:00] Calibration for Insurance Pricing

**What to show:** Switch model selector to **Logistic Reg (calibrated)**.

**What to say:**

> "For insurance pricing, calibration is not optional — it's a regulatory requirement. A model that ranks risks correctly but predicts a 5% loss ratio when the actual is 12% will mis-price the book. CNSP 321 and Solvency II ORSA actuarial technical note requirements explicitly address this. The isotonic calibration panel shows the curve. The actuarial team can validate it directly here — no export to R, no separate environment."

---

### [+2:00 – +2:30] Bancassurance Cross-Sell Callback

**What to say:**

> "When we go back to the banking segment and look at an approved customer, the cross-sell propensity panel shows scores for Credit Protection, Auto Insurance, and Life Insurance — computed at decision time from the same feature vector already in Lakebase. No separate batch run, no overnight job. This is how Nubank runs NuSeguros: credit approval triggers an immediate product recommendation. Every life event — new credit approval, mortgage origination, travel spend detected on statement — is detectable from the transaction feature vector already in Lakebase. No new data pipeline. Just a new model on existing features."

---

## Key Regulatory Hooks by Audience

| Audience | Regulation to mention | Where it shows in demo |
|---|---|---|
| US Banking (OCC/Fed) | SR 26-2 (April 2026) — model inventory, champion/challenger | Model governance panel + model selector |
| Brazil Banking (BACEN) | CMN 4.966/2021 (IFRS 9 BR) — PD calibration, auditability | Score vs. cutoff + model comparison |
| Any jurisdiction | ECOA / FCRA / GDPR Art. 22 / LGPD Art. 20 — right to explanation | Feature vector + reason codes per decision |
| Brazil Insurance (SUSEP) | CNSP 321/2015 — actuarial technical note | Model governance panel + calibration |
| Brazil Open Finance | BCB Open Finance — 62M consents, 2.3B API calls/week | Open Banking income signal |
| EU Insurance | EU AI Act Annex III (Aug 2026) — high-risk AI conformity | Full audit trail + model lineage |

---

## Scenario Quick Reference

| Scenario | Customer (illustrative) | Segment | Outcome | Key talking point |
|---|---|---|---|---|
| Clean APPROVE | e.g., `62850` | Banking | APPROVE — PREMIUM tier | Full pipeline, cross-sell panel, 5 Cs grouping |
| Model DECLINE | e.g., `13298` | Banking | DECLINE | RC01 + RC03 + RC05 reason codes |
| KYC Override | e.g., `941` | Banking | DECLINE (KYC FAIL) | Model approved, compliance declined — audit separation |
| Insurance Rate-Up | e.g., `62850` | Insurance | APPROVE (Rated Up +20%) | Actuarial score → Substandard → priced, not declined |

---

## Common Objections and Responses

**"We already have a feature store — why replace it?"**
> "You don't have to replace it immediately. The point is that Lakebase gives you a PostgreSQL-compatible endpoint with the same governance as your Delta tables and MLflow models — one lineage graph instead of three. The migration path is additive."

**"How does this handle the 80–300ms bureau API latency in production?"**
> "The Lakebase feature lookup is 4–15ms. The bureau call is the external bottleneck — that's true regardless of your feature store. What Lakebase eliminates is the feature store hop. The benchmark notebook measures the full decision loop including mock bureau latency; you can run it in your own environment."

**"What about model drift and retraining?"**
> "The MLflow model registry in Unity Catalog handles versioning and alias promotion. The champion/challenger infrastructure you just saw is the retraining workflow: train a challenger, compare AUC/Brier/KS in the governance panel, promote to champion alias. The app picks up the new champion on the next request — no redeployment."

**"Is this production-ready or a demo?"**
> "The architecture is production-grade: Lakebase is a serverless PostgreSQL endpoint with autoscaling, Unity Catalog is the governance layer for production workloads, and MLflow UC registry is how Databricks customers manage production models today. The synthetic data in this accelerator is the only demo-specific element — the platform components are the same ones your production workloads would use."