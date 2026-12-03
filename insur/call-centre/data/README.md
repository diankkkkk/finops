# Demo data assets — Claims Call Centre real-time PoC

Phase 1 data foundation (PDR milestones M0.1a, M0.1b, M0.2, M0.4). All content is
**fictional** — invented insurer, customers, policies, claims and policy wordings.

## Regenerate

```bash
python3 scripts/generate_synthetic_data.py
```

Standard library only, no dependencies. Deterministic (seeded) so demo runs are repeatable.

## Authored inputs

| File | Purpose | PDR |
|---|---|---|
| `../docs/call-scripts/home-insurance-call-scripts.md` | 4 call scripts + fact blocks | M0.1a |
| `scenarios.json` | Structured customers, policies, claims, interaction history, expected demo behaviour | M0.1b |
| `product_catalog.json` | 8 Home add-on products with eligibility rules | M0.2 |
| `policy_wordings/` | RAG corpus — escape of water, storm, theft | M0.4 |
| `claims_playbooks/` | RAG corpus — vulnerability/Consumer Duty, fraud indicators | M0.4 |

## Generated outputs (`generated/`)

| File | Consumed by |
|---|---|
| `transcripts.json` | Replay harness (US-G1) — nested per call |
| `transcripts.jsonl` | Streaming source — one utterance per line |
| `c360_profile.json` | Lakebase `c360_profile` (US-D3p1, US-A1) |
| `interaction_history.json` | Lakebase `interaction_history` — timeline (US-A3/A4) |
| `policies.json`, `claims.json` | Lakebase / Delta reference data |
| `product_catalog_vs.json` | Vector Search product index (US-C3) |
| `eligibility_matrix.json` | Pre-computed eligibility + propensity (US-C3, US-C6) |
| `elevenlabs_manifest.json` | Per-utterance TTS render plan (US-G2) |
| `validation_report.txt` | Consistency checks — read this after regenerating |

## RAG corpus → script coverage

Every clause a script relies on exists in the corpus, so retrieval has something real to find:

| Script moment | Clause |
|---|---|
| "am I covered for the flooring?" | `EOW 1.2` — permanently fixed flooring is buildings |
| "What's trace and access?" | `EOW 2.1–2.4` — definition and limits |
| "the excess comes off the settlement?" | `EOW 4.2` — deducted, not paid up front |
| Missed surveyor allocation | `EOW 5.2` — escalate as priority |
| Roof tiles + water ingress | `STM 1.3` — consequential damage, one excess |
| "keep any receipts" | `STM 2.2` — emergency protection reimbursed |
| Fences not covered | `STM 1.4` — requires Garden cover |
| Jewellery not specified | `THF 2.2–2.4` — £2,000 single article limit |
| "it was a gift" / no receipt | `THF 3.2–3.3` — alternative evidence, don't decline on proof alone |
| Adjuster referral | `THF 6.2` — mandatory over £10,000 |
| Bank detail change | `THF 7.1–7.4` — independent verification, handled procedurally |
| Hardship disclosure | `VUL 2.3`, `VUL 3.1–3.2`, `VUL 4.1–4.4` |
| **Renewal question during hardship** | `VUL 5.3–5.5` — acknowledge, defer, redirect |
| **Show-with-warning rationale** | `VUL 6.1–6.4` — advisory, handler decides, both logged |
| Fraud indicator clustering | `FRD 2.1–2.4`, referral `FRD 3.1(b)` |

## Validation

The generator cross-checks that the data and dialogue agree. Current state — all pass:

- Spoken claim references match the claims data (reconstructs digit-by-digit speech,
  e.g. "H C, eight eight two one four" → `HC-88214`)
- Utterance cadence suits a 1–3s replay (avg ~4.4s/turn, calls 4.3–5.6 min)
- Scenario 3 carries the vulnerability flag **and** has warned products — without both,
  US-C4 has nothing to demonstrate
- Scenario 2 is clean **and** has ≥2 eligible products
- Scenario 4 has ≥2 fraud indicators to meet referral threshold `FRD 3.1(a)`
- Every hero customer has ≥5 interactions for the US-A3 timeline

## Known gap for the NBA engine

Eligibility is not the same as appropriateness. Rachel (scenario 1) is *eligible* for 8
products, but the intended behaviour is **no product recommendation** — she's mid-service-
failure and it would be tone-deaf. Same for Vincent (scenario 4, active fraud referral).

Eligibility rules can't express this; it needs a **context guardrail** in US-C0a — suppress
product recommendations during an active service failure or fraud referral. `scenarios.json`
records the intended behaviour per scenario under `expected_demo_behaviour` so this can be
tested. Worth adding as a 6th guardrail.

## Before customer-facing use

Per PDR R10, have someone with UK Home-insurance domain knowledge review the scripts and
the policy wordings. The mechanics are plausible but the specific thresholds
(£10,000 adjuster referral, £2,000 single article limit, storm wind-speed definition) were
invented. See the reviewer checklist at the end of the call-scripts file.
