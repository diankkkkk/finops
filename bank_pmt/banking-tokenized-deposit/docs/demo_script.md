# Demo Script — Live Flow for Sibos Executive Audience

**~7 minutes, 10 steps, ending on "Tokenization moved the money. It didn't move the hard part."**

---

## Setup

**Audience**: C-suite treasurers, operations heads, compliance officers (50–100 people)  
**Stage**: Large screen, Databricks workspace + app open  
**Props**: 
- Browser with Genie space + Databricks Apps (executive dashboard open)
- Lakebase instance (aml_cases visible)
- Two wireless mics (presenter + SME for Q&A)

**Timing**: Strict 7 minutes; hit each step's talking point in order.

---

## STEP 1 (0:00–0:30) — SET THE SCENE

**Presenter takes stage.**

> "Good morning. I'm [name], and I want to tell you a story about how Atlas Global Bank moved $50 million in seconds, and how we caught a criminal with a single query.
>
> The traditional world: SWIFT, FEDWIRE, ACH. Fast for their era. But measured in hours. Measured in friction. Measured in compliance overhead.
>
> The blockchain world: Instant settlement. Transparent. Final. But... does it play nice with your core banking system? With your AML monitors? With your liquidity managers?
>
> We asked: **What if you didn't have to choose?** What if you could run both rails—at the same time—from a single control tower?"

**ACTION**: Show title slide or logo (Tokenized Deposit Control Tower).

**Talking Point**: Establish the problem (legacy = slow; blockchain = fast but unmonitored; solution = unified).

---

## STEP 2 (0:30–1:15) — THE ARCHITECTURE

**Presenter clicks to architecture diagram.**

> "Here's what we built. On the left: customers—Acme, Nova Shipping, 98 others. On the right: our settlement infrastructure.
>
> Top tier: **Core banking** and **blockchain smart contracts**. Separate ledgers, 1:1 backed.
>
> Middle tier: **Raw events**—blockchain transactions, SWIFT wires, ACH transfers, FX trades, all landing in a data lake.
>
> Here's the magic: We **normalize all of it**. SWIFT, FEDWIRE, ACH, tokenized—all in one schema. One set of AML rules. One liquidity model.
>
> Bottom tier: **Gold analytics tables**. Pre-joined. Pre-scored. Pre-aggregated. Ready for the last mile: **Genie, our AI analyst**, and **dashboards** that show you what matters."

**ACTION**: Point to each layer. Move left-to-right, top-to-bottom.

**Talking Point**: Architecture enables unified monitoring; Genie = AI translator.

---

## PERSONA BEAT — ONE CONTROL TOWER, EVERY DESK (persona switch)

**Placement**: right after the architecture, before the scenario. ~30 seconds. You can also flip desks live at any point in the flow below — the switcher is always top-right.

> "Before we follow the money, notice *who* this is for. A new rail doesn't touch one team—it lands on every desk at once. So the control tower has one lens per role, over the same governed data."

**ACTION**: Use the persona switcher (top-right of the header).
- **Executive** (default): point to the **"One control tower, every desk"** cards — CFO, AML officer, Operations lead, Head of digital assets.
- Click **CFO** — the sidebar regroups to *Your desk · CFO* (Overview, Liquidity, Payments, Tx 360); the overview leads with position and tokenized-vs-traditional volume.
- Click **AML** — it regroups to the investigator's tabs (AML, Tx 360, Ask Genie); the overview leads with critical and cross-rail alerts.
- (Ops leads with reconciliation exposure; Product leads with adoption — mention, don't dwell.)
- Land back on **Executive** (or CFO) and proceed into the scenario.

> "Same platform, same governed truth—the CFO, the AML officer, and operations each get their own view. That's the *dashboard for all*, not one screen for one department. And notice: every tab stays reachable. The lens changes emphasis, never access."

**Talking Point**: One governed foundation, many personas. This is the app-side of the deck's "every desk" slide. Each role also has a **signature question** wired to Ask Genie (the "Ask: …" button) — a one-click way to show the persona asking in plain language.

---

## STEP 3 (1:15–1:45) — THE BENIGN TRANSACTION

**Presenter opens the app dashboard. Navigates to "Transaction 360" view.**

> "Let's start with the easy one. Acme Manufacturing—a good customer, LOW risk. They needed to move $50 million from their New York account to Singapore. Same entity, same currency, normal treasury move.
>
> They minted a tokenized deposit on the blockchain. Transaction settled in 5 seconds. On-chain finality. Immutable.
>
> By the same token—literally—it posted to their core account. Perfect match. One-to-one."

**ACTION**: Open transaction 0xSIBOSDEMO001 in the dashboard.
- Show: Acme Manufacturing, $50M, TOKENIZED rail, MATCHED reconciliation status, aml_risk_score = 20 (LOW).
- Point out: No alerts. Liquidity impact tracked. Both ledgers agree.

**SQL Query shown (optional)**: 
```
SELECT customer_name, amount, rail, reconciliation_status, aml_risk_score
FROM gold.transaction_360 WHERE transaction_id = '0xSIBOSDEMO001';
```

**Talking Point**: Tokenized + core = synchronized. Trustworthy. No friction.

---

## STEP 4 (1:45–2:15) — THE RED FLAG (AML Overview)

**Presenter clicks to "AML Dashboard" view.**

> "Now the hard part. Same day, different customer: **Nova Shipping Ltd.**
>
> They're MEDIUM risk—growing company, international operations. Nothing alarming on the surface. But watch what happened in 27 minutes."

**ACTION**: *(Optional persona move)* switch to the **AML** desk here — the nav collapses to the investigator's tabs, reinforcing "this is the middle office's view." Then open the AML Control Center.
- Show: 1 CRITICAL alert for Nova Shipping (aml_risk_score = 100).
- Click the Nova row — the detail opens inline, directly beneath it (chain, on-chain/off-chain signals, unified risk).

**Talking Point**: Instant detection. No false negatives. One AML engine, all rails.

---

## STEP 5 (2:15–3:00) — THE INVESTIGATION (Genie Query)

**Presenter types or clicks to ask Genie a question.**

**Genie UI**: Natural-language query box (or chat interface).

> "I want to ask Genie: **'Why was Nova Shipping flagged CRITICAL?'**"

**ACTION**:
- Type the question (or click a template if available).
- Genie translates to SQL internally.
- Results return (< 10 seconds).

**Genie's Response** (Narrative + Data):

> "Nova Shipping triggered a CRITICAL alert (score 100) due to six AML rules:
>
> 1. **LARGE_TRANSACTION** (+20): $8M transfer exceeded $5M threshold.
> 2. **RAPID_MOVEMENT** (+20): 3 transfers within 30 minutes by the same customer.
> 3. **STRUCTURING** (+20): Two transactions ($7.9M, $3.9M) just below the $10M monitoring threshold.
> 4. **HIGH_RISK_JURISDICTION** (+25): Traditional-rail counterparty located in a high-risk jurisdiction.
> 5. **NEW_WALLET** (+10): Wallet created 4 days prior (age < 7 days).
> 6. **CROSS_RAIL_MOVEMENT** (+20): Tokenized transfer followed by traditional SWIFT wire within 11 minutes.
>
> Activity volume (6× baseline) also triggered VELOCITY_ANOMALY (+15).
>
> [Total: 130 → capped at 100 = CRITICAL]"

**ACTION**: Show the narrative on screen. Point to the rules list. Highlight CROSS_RAIL as the key signal.

**Talking Point**: Genie doesn't guess; it retrieves verified data + applies business logic. Cross-rail = AML signal you can't see on one rail alone.

---

## STEP 6 (3:00–3:30) — THE PATTERN (Cross-Rail Activity)

**Presenter opens "Cross-Rail Activity" dashboard or Genie query result.**

> "Let me show you the pattern Genie uncovered. In 27 minutes:
>
> - Nova sends $8 million via tokenized rail to wallet B.
> - Then $7.9 million via tokenized rail to wallet C.
> - Then **splits**:
>   - $4 million stays on blockchain (tokenized transfer).
>   - $3.9 million **suddenly becomes** a SWIFT wire to a counterparty in a high-risk jurisdiction.
>
> Why is that suspicious?
>
> **Layering.** Potential money laundering technique. Move money on-chain (blockchain = opaque to many monitors). Then move the same money off-chain on a slower rail (SWIFT = harder to trace). Blur the audit trail across systems.
>
> Our system caught it because:
> 1. **One normalized schema**: Both rails in one table.
> 2. **Time-windowed rules**: We detect tokenized→traditional within 60 minutes.
> 3. **Cross-customer context**: We know Nova's baseline. 6× normal velocity + new wallet = red flag."

**ACTION**: 
- Show `cross_rail_activity` table: window_start, window_end, elapsed_minutes=27, tokenized_amount, traditional_amount, rails_used.
- Highlight the 11-minute gap between tokenized leg and SWIFT leg.

**SQL Query shown (optional)**:
```
SELECT customer_name, window_start, window_end, elapsed_minutes, 
       tokenized_amount, traditional_amount, rails_used, wallet_count
FROM gold.cross_rail_activity WHERE customer_name = 'Nova Shipping Ltd';
```

**Talking Point**: Cross-rail visibility is the differentiator. Traditional AML monitors see SWIFT, FEDWIRE, ACH but miss blockchain. Blockchain monitors see wallet addresses but miss the customer. We see both.

---

## STEP 7 (3:30–4:00) — THE CASE (Lakebase Integration)

**Presenter opens Lakebase (or shows a screenshot of aml_cases).**

> "The moment Genie flagged Nova, the system automatically opened an AML investigation case. Our compliance officer gets a notification. Clicks the case. And they see:
>
> - **Case ID**, **Priority: HIGH**, **Status: OPEN**
> - **Linked Alert**: CRITICAL, score 100, 6 rules
> - **AI-Generated Narrative**: The Genie analysis we just saw
> - **Action Items**: Investigate purpose, reach out to customer, determine disposition
>
> No manual alert writing. No email chains. AI-assisted triage, human-led investigation."

**ACTION**: Show aml_cases table or detailed case view in Lakebase.
- Show: case_id, alert_id, customer_id=Nova, status=OPEN, priority=HIGH.
- Show: aml_case_notes with auto-generated narrative from Genie.

**Talking Point**: Compliance automation. Humans make decisions; machines surface the evidence.

---

## STEP 8 (4:00–4:45) — THE LIQUIDITY IMPACT

**Presenter opens "Liquidity Dashboard".** *(Optional persona move: switch to the **CFO** desk — liquidity is the treasurer's home tab.)*

> "While all this is happening, we're also tracking something else: **Where did the money go?**
>
> Acme's $50M tokenized transfer? It **reduced New York's liquidity by $50M** and **increased Singapore's by $50M**. Both tracked, both visible to our treasury team.
>
> Nova's activity? $15.8M in motion across multiple wallets, multiple rails, multiple locations. Our ops team sees it in real-time. They can forecast stress:
>
> - Is Singapore below regulatory minimums?
> - Do we need to reposition funds?
> - Is there a counterparty risk we should hedge?
>
> One integrated view: **Settlement + Risk + Liquidity**."

**ACTION**:
- Show liquidity_positions by bank_location (New York, London, Singapore, Hong Kong).
- Show how tokenized_outflows reduced Singapore's available liquidity.
- Show forecast_liquidity for next-day stress.

**SQL Query shown (optional)**:
```
SELECT bank_location, currency, opening_liquidity, tokenized_outflows, current_liquidity
FROM gold.liquidity_positions WHERE as_of_date = '2026-09-15'
ORDER BY current_liquidity ASC;
```

**Talking Point**: Liquidity management is now data-driven, not reactive. Tokenized doesn't bypass compliance; it enhances it.

---

## STEP 9 (4:45–5:30) — THE METRICS (Executive KPI)

**Presenter opens "Executive Overview" (daily KPI snapshot).**

> "End of day, here's what the board sees:
>
> - **Tokenized volume**: $X million (out of $Y total)
> - **Tokenized share**: XX%
> - **Active wallets**: N
> - **AML alerts**: M (includes 1 CRITICAL—Nova)
> - **Reconciliation rate**: 99.8% (one expected exception seeded for demo)
> - **Liquidity**: All locations above regulatory floor
>
> Five years ago, this report took 3 days and 4 manual steps. Today, it's **automated and live**. You wake up and know: How much did we move? How fast? How safe? Any issues?
>
> **Data-driven governance.**"

**ACTION**: 
- Show executive_metrics row (metric_date = 2026-09-15).
- Point to tokenized_volume, tokenized_share, aml_alerts, reconciliation_rate.

**SQL Query shown (optional)**:
```
SELECT metric_date, tokenized_volume, traditional_volume, total_volume, 
       ROUND(tokenized_share * 100, 2) as tokenized_share_pct,
       aml_alerts, critical_aml_alerts, reconciliation_rate * 100 as recon_rate_pct
FROM gold.executive_metrics WHERE metric_date = '2026-09-15';
```

**Talking Point**: Real-time metrics, not retrospective. Board confidence in the platform.

---

## STEP 10 (5:30–7:00) — THE NARRATIVE & Q&A

**Presenter steps back. Takes a breath. Delivers closing.**

> "Here's what we've proven today:
>
> **Acme moved $50 million on a blockchain. Settled instantly. Reconciled perfectly. Triggered zero false alerts.**
>
> **Nova Shipping tried something suspicious. We caught it across two payment rails in 27 minutes. The moment it happened. Not 3 days later.**
>
> **Our treasurers and compliance officers now have a single dashboard for both rails—each through their own lens. The CFO, the AML officer, operations: one governed control tower, every desk. No manual reconciliation. No blind spots.**
>
> **What we've learned:**
>
> Tokenization moved the money. It moved it fast, transparent, immutable.
>
> But here's the thing: **Tokenization didn't move the hard part.**
>
> The hard part is *knowing* who's using your infrastructure, *understanding* what they're doing, *detecting* when they're breaking the rules, and *acting* fast.
>
> That hard part? **That's what this control tower solves.**
>
> We didn't build a blockchain app. We built a **compliance system that happens to use blockchain**. And the same control tower works for SWIFT, FEDWIRE, and ACH."

**ACTION**: 
- Stand silently for 2 seconds (let it land).
- Then: "Let's open it up. Questions?"

**Talking Points for Q&A (Anticipated)**:

| Q | Response |
|---|---|
| "How fast is the AML?" | Real-time. Genie answers in < 10 seconds. Lakebase case opens automatically. |
| "What if Genie is wrong?" | Genie doesn't guess; it queries verified data + applies transparent rules. We show you the SQL. You can audit it. |
| "Can we use this for non-custody?" | Yes. Any payment rail. Any customer. Any liquidity challenge. |
| "What about false positives?" | We tuned the rules over months. Nova was *real* suspicious (6 rules, cross-rail). False positives are tuned down. But showing you cross-rail patterns is free information. |
| "When can we go live?" | Genie + Databricks are production-ready. Your rules, your data, your timeline. We'll have a proposal by Friday. |

**Timing**: Use remaining time for Q&A (2–3 questions typical).

---

## Cleanup

**After Q&A:**

> "Thank you. If you want to see the internals—the SQL, the reconciliation logic, the liquidity calculations—we have a technical deep-dive at 2pm. Sign up at the desk.
>
> And if you want a coffee with our engineering lead to talk about your specific use cases, we'll be in the lounge all day.
>
> Control tower docs are on our website. Questions via email. Thank you."

**ACTION**: Shake hands. Invite people up to the stage to interact with the dashboards live.

---

## Visual Checklist

- [ ] Title slide: Tokenized Deposit Control Tower
- [ ] Architecture diagram (full system)
- [ ] Persona switcher: cycle Executive → CFO → AML on stage ("every desk")
- [ ] Transaction 360 view (Acme $50M)
- [ ] AML Dashboard (Nova CRITICAL)
- [ ] Genie chat (ask "Why is Nova CRITICAL?")
- [ ] Cross-Rail Activity table (Nova's 27-minute window)
- [ ] Lakebase case management (auto-opened investigation)
- [ ] Liquidity Dashboard (location, currency)
- [ ] Executive KPI snapshot (daily metrics)
- [ ] Closing slide: "Tokenization moved the money. It didn't move the hard part."

---

## Notes for Presenter

1. **Pacing**: Don't read slides verbatim. Tell the *story*. Let the data tell the rest.
2. **Jargon check**: "Tokenized," "cross-rail," "AML," "reconciliation" are all defined in the story. Don't overexplain.
3. **Confidence**: You're showing a real system with real data. Own it. Don't apologize for Nova being red-flagged; explain why it's right.
4. **Demo mode**: Pre-load all dashboards before going live. No surprises. No "let me click here..."
5. **Backup**: Have a Genie query pre-written on a separate tab in case the live one times out. Paste it into SQL editor as a fallback.
6. **Live data**: If the data hasn't loaded, acknowledge it: "We're still loading Nova's pattern data, but here's the narrative from Genie..." and move on. Don't let one missing query derail the rhythm.
7. **Persona switcher**: it's the top-right control; the active role persists across reloads (localStorage). Reset to **Executive** before you walk on. Use it as *punctuation*—one crisp Executive→CFO→AML cycle in the persona beat, then flip to a desk only when it reinforces the step you're on. Don't toggle constantly.

---

## Success Metrics

Audience should leave knowing:

- ✅ Blockchain settlement + traditional rails can coexist
- ✅ Unified AML monitoring is possible (and powerful)
- ✅ Cross-rail signals reveal money laundering patterns
- ✅ AI (Genie) can explain complex patterns to humans
- ✅ Compliance automation ≠ compliance abdication
- ✅ Real-time treasury dashboards are operational reality, not theory
