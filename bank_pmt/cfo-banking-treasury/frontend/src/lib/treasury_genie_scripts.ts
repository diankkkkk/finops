/**
 * Scripted Genie-style conversations (same shape as Harbor Sentinel / insurance demo: r, t, optional tbl, optional act).
 * Used when opening the assistant from tiles.
 */

export type GenieTable = { cols: string[]; rows: string[][] }

export type GenieScriptMsg = {
  r: "user" | "assistant"
  t: string
  tbl?: GenieTable
  act?: string
}

const T = (cols: string[], rows: string[][]): GenieTable => ({ cols, rows })

/** Human-readable surface name for the drawer header */
export const TREASURY_GENIE_LABELS: Record<string, string> = {
  genie_assistant: "Genie Assistant",
  treasury_overview: "Treasury overview",
  fed_reserve: "Fed Reserve Balance",
  consolidated_cash: "Consolidated Cash",
  core_deposits: "Core Deposits",
  regulatory_headroom: "Regulatory Headroom",
  active_alerts: "Active Alerts",
  insights_alerts: "Insights & Alerts",
  market_context: "Market Rates",
  bs_deposit_composition_type: "Deposit Composition by Type",
  bs_insurance_concentration: "Insurance & Concentration",
  bs_deposit_trends_cost: "Deposit Trends & Cost",
  bs_net_flows_channel: "Net Flows by Channel",
  bs_net_flows_segment: "Net Flows by Segment",
  bs_uninsured_trend: "Uninsured Deposit % Trend",
  bs_deposit_mix_stacked: "Deposit Mix by Segment",
  ls_loan_portfolio: "Loan Portfolio Summary",
  ls_rate_repricing: "Rate Repricing Timeline",
  ls_securities_hqla: "Securities Portfolio (HQLA)",
  ls_valuation_gl: "Valuation & Unrealized G/L",
  ls_encumbrance: "Encumbrance Status",
  ls_hqla_composition: "HQLA Composition",
  fc_fhlb_advances: "FHLB Advances",
  fc_fed_discount_window: "Fed Discount Window",
  fc_repo_credit_lines: "Repo & Credit Lines",
  fc_contingent_funding: "Total Contingent Funding",
  fc_ilst_projection: "ILST Projection",
  fc_recommended_actions: "Recommended Actions",
  lcr_ratio_walk: "LCR Ratio Walk",
  lcr_inflow_outflow: "Inflow / Outflow Buckets",
  lcr_currency_mismatch: "Currency Mismatch & Haircuts",
  scen_severe_outflow: "Severe Outflow",
  scen_rates_contingent: "Rates + Contingent Liquidity",
  scen_idiosyncratic_credit: "Idiosyncratic Credit",
  intra_grid_net: "Grid Net Position",
  intra_payment_windows: "Critical Payment Windows",
  intra_fed_wire_cluster: "FedWire Cluster Risk",
}

function script(...pairs: GenieScriptMsg[]): GenieScriptMsg[] {
  return pairs
}

export const TREASURY_GENIE_SCRIPTS: Record<string, GenieScriptMsg[]> = {
  genie_assistant: script(
    {
      r: "user",
      t: "Give me a one-minute treasury health read across liquidity, deposits, and funding.",
    },
    {
      r: "assistant",
      t: "Fed cash is tracking **above** intraday forecast, uninsured deposits sit **below** the 35% policy line, and contingent funding covers **>3×** a severe week-one outflow.",
      tbl: T(
        ["Theme", "Signal"],
        [
          ["Liquidity", "Green — ~30+ day runway (base internal test)"],
          ["Deposits", "Yellow — watch brokered / rate-chasing mix"],
          ["Funding", "Green — FHLB + discount window headroom"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why should I still care about brokered CDs if headline deposits are stable?",
    },
    {
      r: "assistant",
      t: "Brokered CDs reprice fast and sit outside relationship **core** funding — they can spike your marginal cost of funds even when total balances look flat.",
    },
    {
      r: "user",
      t: "Draft the ALCO opener for tomorrow.",
    },
    {
      r: "assistant",
      t: 'Suggested line: "Liquidity stack is adequate; focus the hour on pricing discipline on uninsured and brokered, and confirm HQLA deployment rules under stress."',
      act: "Copy ALCO talking points",
    }
  ),

  treasury_overview: script(
    {
      r: "user",
      t: "Summarize how Fed balance, consolidated cash, and regulatory headroom fit together right now.",
    },
    {
      r: "assistant",
      t: "Fed reserve is **supporting** daylight liquidity, consolidated cash is **inside** policy limits, and LCR sits **above** board minimum with NSFR comfortable.",
      tbl: T(
        ["Metric", "Zone"],
        [
          ["Fed reserve vs forecast", "Ahead"],
          ["Cash vs internal limit", "Inside"],
          ["LCR vs Board 105%", "Above"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why would LCR still look fine if uninsured deposits are creeping up?",
    },
    {
      r: "assistant",
      t: "LCR is **outflow-weighted** and HQLA-heavy; uninsured growth hurts **confidence** and **funding cost** before it necessarily breaches LCR if HQLA stacks up.",
    },
    {
      r: "user",
      t: "What should treasury watch on tomorrow’s opening?",
    },
    {
      r: "assistant",
      t: "Watch **wire outflows** versus retail behavior if markets move on a **rates** headline. If wires spike, prioritize **intraday** Fed balance and daylight overdraft headroom—not just the quarter-end LCR snapshot.",
      act: "Pin to morning brief",
    }
  ),

  fed_reserve: script(
    {
      r: "user",
      t: "How is the Fed master account balance tracking versus this morning’s forecast path?",
    },
    {
      r: "assistant",
      t: "Actual is **above** the blended forecast path since open—roughly **$40–60M** in aggregate versus plan—mostly from **lower-than-expected** outgoing wires versus the model.",
      tbl: T(
        ["Window", "Actual ($B)", "Forecast ($B)"],
        [
          ["Open", "2.38", "2.36"],
          ["Midday", "2.46", "2.41"],
          ["Now", "2.52", "2.47"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why would wires be light on a normal business day?",
    },
    {
      r: "assistant",
      t: "Holiday-affected **B2B** payables at two large corporates plus a **same-day** ACH batch that shifted to tomorrow — ops confirmed with payments.",
    },
    {
      r: "user",
      t: "Any daylight overdraft risk before cut-off?",
    },
    {
      r: "assistant",
      t: "Headroom vs daylight OD cap is **~$40M** at stressed wire timing; recommend **pre-fund** if afternoon treasury tax flows surprise high.",
      act: "Notify Payments lead",
    }
  ),

  consolidated_cash: script(
    {
      r: "user",
      t: "Break down consolidated cash by pool and flag anything drifting from policy.",
    },
    {
      r: "assistant",
      t: "Fed + operating are **in policy**; correspondent is **elevated** vs 30d avg; sweep is stable.",
      tbl: T(
        ["Pool", "Balance", "vs 30d avg"],
        [
          ["Fed reserve", "$2.45B", "+2.1%"],
          ["Operating", "$1.85B", "+0.4%"],
          ["Correspondent", "$2.12B", "+6.8%"],
          ["Sweep", "$2.30B", "−0.2%"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is correspondent elevated if Fed is already high?",
    },
    {
      r: "assistant",
      t: "Two **foreign** NBFI clients parked balances ahead of a **FX** settlement cycle — expect mean reversion in 48h unless they roll.",
    },
    {
      r: "user",
      t: "Suggested action?",
    },
    {
      r: "assistant",
      t: "Shorten **duration** on idle correspondent balances via overnight Fed or sweep down to operating if FX clears clean.",
      act: "Open cash pooling ticket",
    }
  ),

  core_deposits: script(
    {
      r: "user",
      t: "What is happening to core deposits week-over-week and where is mix shifting?",
    },
    {
      r: "assistant",
      t: "Core deposits are **down modestly** WoW; mix is tilting toward **MMDA** from non-interest bearing as short rates stay sticky.",
      tbl: T(
        ["Bucket", "WoW"],
        [
          ["Retail core", "−0.8%"],
          ["MMDA / savings", "+1.1%"],
          ["Brokered / specials", "+0.3%"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why would MMDA grow if we did not raise posted rates?",
    },
    {
      r: "assistant",
      t: "Competitor **teaser** campaigns in-market are pulling **rate-sensitive** retail; your indexed MMDA is picking up **switchers** without a headline price move.",
    },
    {
      r: "user",
      t: "What is the treasury play?",
    },
    {
      r: "assistant",
      t: "Pair **targeted** promo on relationship core with **cap** on brokered — protect NIM while keeping liquidity scorecard clean.",
      act: "Share with Deposits Committee",
    }
  ),

  regulatory_headroom: script(
    {
      r: "user",
      t: "Where do LCR, NSFR, and ILST sit versus board and ALCO limits?",
    },
    {
      r: "assistant",
      t: "LCR is **above** ALCO line, NSFR is **comfortable**, ILST base case is **30+** days; stress ILST compresses toward **18** days.",
      tbl: T(
        ["Metric", "Value", "vs ALCO"],
        [
          ["LCR", "127%", "+12 pts"],
          ["NSFR", "115%", "+5 pts"],
          ["ILST stress", "18d", "Watch"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why does ILST tighten faster than LCR under the same scenario?",
    },
    {
      r: "assistant",
      t: "ILST is **cash-timing** and **operational**; LCR is **30-day** horizon with HQLA credit — a week-one **wire** shock hits ILST first.",
    },
    {
      r: "user",
      t: "One risk sentence for the board pack?",
    },
    {
      r: "assistant",
      t: '"Regulatory ratios remain **green**; watch **intraday** liquidity if uninsured outflows coincide with HQLA settlement friction."',
      act: "Insert into board draft",
    }
  ),

  active_alerts: script(
    {
      r: "user",
      t: "Prioritize the active alert stack by severity and owner impact.",
    },
    {
      r: "assistant",
      t: "Two **critical** funding-line alerts, one **warning** on uninsured trend, remainder informational.",
      tbl: T(
        ["Alert", "Severity", "Owner"],
        [
          ["FHLB line test", "Critical", "Treasury"],
          ["Correspondent limit", "Critical", "Liquidity"],
          ["Uninsured %", "Warning", "Deposits"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why are two criticals firing on the same day?",
    },
    {
      r: "assistant",
      t: "Collateral **revaluation** on agency MBS hit FHLB advance capacity while a **correspondent** draw approached its single-bank cap — linked to the same rates move.",
    },
    {
      r: "user",
      t: "Next step?",
    },
    {
      r: "assistant",
      t: "Run **joint** collateral optimization (Securities + Treasury) and post updated **limits** to ops before wire cut-off.",
      act: "Schedule treasury huddle (30m)",
    }
  ),

  insights_alerts: script(
    {
      r: "user",
      t: "Turn the insights rail into three concrete treasury actions.",
    },
    {
      r: "assistant",
      t: "Escalated items map to **collateral**, **pricing**, and **contingent** funding — sequence matters if markets gap.",
      tbl: T(
        ["Insight theme", "Action"],
        [
          ["Escalated", "Freeze discretionary HQLA sales"],
          ["Action required", "Tighten brokered pricing band"],
          ["Under review", "Refresh ILST assumptions"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why freeze HQLA sales if LCR still looks fine on paper?",
    },
    {
      r: "assistant",
      t: "Escalations often flag **operational** settlement risk; paper LCR can lag **same-day** settlement fails on sold securities.",
    },
    {
      r: "user",
      t: "Close with a single sentence for the CFO.",
    },
    {
      r: "assistant",
      t: '"We are **green** on ratios but executing a **defensive** liquidity posture until escalations clear."',
      act: "Copy for CFO briefing",
    }
  ),

  market_context: script(
    {
      r: "user",
      t: "Summarize the Treasury curve and key-rate moves for the ALCO deck.",
    },
    {
      r: "assistant",
      t: "The Treasury curve is **inverted** at the front (short yields above long); the **2-year vs 10-year** spread is **negative**; volatility in the **5–7 year** sector is **elevated** versus its 30-day average.",
      tbl: T(
        ["Point", "Read"],
        [
          ["2Y vs 10Y spread", "Inverted"],
          ["1M T-bill", "Volatile"],
          ["10Y", "Anchoring long end"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why does an inverted curve matter for our deposit beta assumptions?",
    },
    {
      r: "assistant",
      t: "Retail **beta** typically lags policy when the curve is inverted — customers anchor to **absolute** savings yields; commercial reprice faster.",
    },
    {
      r: "user",
      t: "Translate to NII hedging?",
    },
    {
      r: "assistant",
      t: "On incremental balance-sheet hedges, favor **receive-fixed** (benefit if short rates **fall**) while limiting exposure if the curve **re-steepens** quickly after cuts.",
      act: "Open ALM hedge worksheet",
    }
  ),

  bs_deposit_composition_type: script(
    {
      r: "user",
      t: "How concentrated are we in CDs versus transactional balances?",
    },
    {
      r: "assistant",
      t: "CD stack is **~$11.6B** across buckets; transactional (checking + MMDA) still carries the **core** relationship book.",
      tbl: T(
        ["Bucket", "$B"],
        [
          ["CDs <90d", "5.0"],
          ["MMDA & savings", "18.2"],
          ["Brokered", "4.2"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is brokered still 4.2B if we tightened pricing last month?",
    },
    {
      r: "assistant",
      t: "Legacy **brokered** rolls have not fully matured; new production is **down**, but runoff is slower than modeled.",
    },
    {
      r: "user",
      t: "One metric to track weekly?",
    },
    {
      r: "assistant",
      t: "**Brokered / total deposits** — keep below internal **12%** guardrail through the roll-off window.",
      act: "Add weekly KPI watch",
    }
  ),

  bs_insurance_concentration: script(
    {
      r: "user",
      t: "Quantify insured vs uninsured and top-depositor concentration.",
    },
    {
      r: "assistant",
      t: "Uninsured is **32%** of deposits; top **20** names are **35%** of total — both are policy **yellow** zones.",
      tbl: T(
        ["Metric", "Value"],
        [
          ["FDIC insured", "68%"],
          ["Uninsured", "32%"],
          ["Top 20 concentration", "35%"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is top-20 concentration not automatically red if uninsured is only yellow?",
    },
    {
      r: "assistant",
      t: "Concentration counts **insured** whales too; red triggers when **either** uninsured policy **or** single-name limits trip.",
    },
    {
      r: "user",
      t: "Mitigation?",
    },
    {
      r: "assistant",
      t: "Pair **relationship** coverage calls on top 10 with **sweep** offers to insured products where eligible.",
      act: "Generate call list",
    }
  ),

  bs_deposit_trends_cost: script(
    {
      r: "user",
      t: "What does the deposit trend chart imply for cost of funds over the next quarter?",
    },
    {
      r: "assistant",
      t: "Slow **bleed** in balances with **sticky** MMDA mix implies COF drifts **up** ~8–12 bps unless mix improves.",
      tbl: T(
        ["Driver", "COF impact"],
        [
          ["MMDA mix shift", "+6 bps"],
          ["CD specials rolling", "+4 bps"],
          ["Core checking", "−2 bps"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why would checking help COF if balances are falling?",
    },
    {
      r: "assistant",
      t: "Checking is **low-beta** and cheap; losing it raises **marginal** funding cost faster than average COF suggests.",
    },
    {
      r: "user",
      t: "Action for ALCO?",
    },
    {
      r: "assistant",
      t: "Approve **selective** retention promos on core checking before chasing brokered.",
      act: "Add ALCO agenda item",
    }
  ),

  bs_net_flows_channel: script(
    {
      r: "user",
      t: "Which channels are driving the 30-day net flow deficit?",
    },
    {
      r: "assistant",
      t: "**Wire** and **online** are the largest **outflows**; branch is mildly positive.",
      tbl: T(
        ["Channel", "30d net ($M)"],
        [
          ["Wire", "−260"],
          ["Online", "−85"],
          ["Branch", "+12"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why would online be negative while retail sentiment is stable?",
    },
    {
      r: "assistant",
      t: "Two **fintech** sweep partners rebased balances post **NII** repricing — not broad retail flight.",
    },
    {
      r: "user",
      t: "What to tell distribution?",
    },
    {
      r: "assistant",
      t: "Focus on **partner** contract renegotiation and **not** a systemic deposit run narrative.",
      act: "Draft partner memo",
    }
  ),

  bs_net_flows_segment: script(
    {
      r: "user",
      t: "Which client segments are bleeding balances this month?",
    },
    {
      r: "assistant",
      t: "**Institutional** and **brokered** segments show the largest **negative** flows; retail small biz is flat.",
      tbl: T(
        ["Segment", "30d net ($M)"],
        [
          ["Institutional", "−280"],
          ["Brokered", "−55"],
          ["Retail", "+10"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is institutional leading outflows?",
    },
    {
      r: "assistant",
      t: "Money-market **funds** yields crossed your **sweep** offer threshold for several **treasury** clients.",
    },
    {
      r: "user",
      t: "Counter?",
    },
    {
      r: "assistant",
      t: "Short-term **structured** products with **FDIC** pass-through for eligible balances.",
      act: "Share RM talking points",
    }
  ),

  bs_uninsured_trend: script(
    {
      r: "user",
      t: "How close is the uninsured trend to policy limit and what is the slope?",
    },
    {
      r: "assistant",
      t: "Uninsured is **32%** vs **35%** policy; slope is **+40 bps** over 90d — **3 points** of headroom if trend holds.",
      tbl: T(
        ["Date", "Uninsured %"],
        [
          ["90d ago", "28.0"],
          ["Now", "32.0"],
          ["Policy", "35.0"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is slope accelerating even without headline outflows?",
    },
    {
      r: "assistant",
      t: "**Denominator** effect — insured balances fell slightly while **large** uninsured accounts were stable.",
    },
    {
      r: "user",
      t: "Trigger plan?",
    },
    {
      r: "assistant",
      t: "Pre-stage **insured sweep** offers at **33%** and executive outreach at **34%**.",
      act: "Activate playbook stage 2",
    }
  ),

  bs_deposit_mix_stacked: script(
    {
      r: "user",
      t: "Compare insured vs uninsured mix by segment after the latest re-stack.",
    },
    {
      r: "assistant",
      t: "Retail remains **insured-heavy**; institutional carries the **uninsured** barbell.",
      tbl: T(
        ["Segment", "Insured $B", "Uninsured $B"],
        [
          ["Retail", "22.5", "4.2"],
          ["Institutional", "1.8", "5.4"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why does institutional stay uninsured despite pricing incentives?",
    },
    {
      r: "assistant",
      t: "Operating accounts for **NBFI** clients often **cannot** split balances without operational friction — pricing alone will not flip them.",
    },
    {
      r: "user",
      t: "Risk statement?",
    },
    {
      r: "assistant",
      t: '"Institutional uninsured is a **concentration** tail, not a broad retail **run** tail."',
      act: "Add to risk committee slide",
    }
  ),

  ls_loan_portfolio: script(
    {
      r: "user",
      t: "Summarize loan mix and weighted coupon risk.",
    },
    {
      r: "assistant",
      t: "Residential is **72%** fixed; C&I is **floating-heavy**; card book is small but **high** coupon.",
      tbl: T(
        ["Book", "Balance", "Wtd rate"],
        [
          ["Residential", "$8.2B", "5.85%"],
          ["C&I", "$6.2B", "6.80%"],
          ["Card", "$0.9B", "18.9%"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is ARM share still 28% with fixed rates elevated?",
    },
    {
      r: "assistant",
      t: "Older **originations** with deep **discounts** to market; new production is overwhelmingly **fixed**.",
    },
    {
      r: "user",
      t: "Hedging angle?",
    },
    {
      r: "assistant",
      t: "Layer **pay-fixed** on incremental ARM production to cap basis risk if short rates **re-accelerate**.",
      act: "Open hedge ticket template",
    }
  ),

  ls_rate_repricing: script(
    {
      r: "user",
      t: "Where is repricing risk concentrated in the next 12 months?",
    },
    {
      r: "assistant",
      t: "**6–12m** bucket is the largest notional; parallel +100bp still **positive** NII but **sensitive** at the margin.",
      tbl: T(
        ["Bucket", "$B"],
        [
          ["<3 mo", "4.2"],
          ["6–12 mo", "4.8"],
          [">3 yr", "4.4"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is NII still up in +100bp if deposits reprice faster?",
    },
    {
      r: "assistant",
      t: "Asset **beta** on C&I and cards **outruns** retail deposit beta in your modeled mix.",
    },
    {
      r: "user",
      t: "Stress to watch?",
    },
    {
      r: "assistant",
      t: "**Deposit beta overshoot** if competitors lift MMDA **50bp** in a week.",
      act: "Save stress scenario",
    }
  ),

  ls_securities_hqla: script(
    {
      r: "user",
      t: "How much of the securities book counts as HQLA after haircuts?",
    },
    {
      r: "assistant",
      t: "Treasuries and agencies dominate **L1/L2A**; corporates sit in **L2B** with larger haircuts.",
      tbl: T(
        ["Bucket", "Notional", "HQLA tier"],
        [
          ["UST", "$2.8B", "L1"],
          ["Agency", "$2.1B", "L2A"],
          ["Corp IG", "$0.8B", "L2B"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why keep any L2B corporates if haircuts are punitive?",
    },
    {
      r: "assistant",
      t: "Yield **pickup** vs treasuries funds **NIM** while staying inside LCR **eligible** caps.",
    },
    {
      r: "user",
      t: "Deployment guidance?",
    },
    {
      r: "assistant",
      t: "Prioritize **L1** for intraday buffers; use **L2B** only for **term** LCR slots.",
      act: "Share with portfolio manager",
    }
  ),

  ls_valuation_gl: script(
    {
      r: "user",
      t: "Explain AFS mark-to-market versus HTM stance.",
    },
    {
      r: "assistant",
      t: "AFS shows **−$185M** unrealized; HTM is **not** marked — **OCI** volatility sits in AFS only.",
      tbl: T(
        ["Book", "Unrealized"],
        [
          ["AFS", "−$185M"],
          ["HTM", "n/a"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why not reclassify AFS to HTM to avoid the optics?",
    },
    {
      r: "assistant",
      t: "Reclassification carries **accounting and capital-market** constraints (including limits on subsequent sales)—it only makes sense with a **documented** change in investment intent.",
    },
    {
      r: "user",
      t: "CFO line?",
    },
    {
      r: "assistant",
      t: '"Marks are **economic** not liquidity; LCR stack remains **intact**."',
      act: "Copy CFO footnote",
    }
  ),

  ls_encumbrance: script(
    {
      r: "user",
      t: "What is pledged where and what remains free?",
    },
    {
      r: "assistant",
      t: "**FHLB** and **Fed** lines consume most encumbered securities; **$2.8B** free for liquidity maneuvers.",
      tbl: T(
        ["Pledge", "$B"],
        [
          ["FHLB", "2.1"],
          ["Fed DW", "1.8"],
          ["Repo", "0.6"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is unencumbered lower than last quarter if balances grew?",
    },
    {
      r: "assistant",
      t: "You **added** FHLB advances for loan fundings and posted **incremental** collateral.",
    },
    {
      r: "user",
      t: "Freed-up tactic?",
    },
    {
      r: "assistant",
      t: "Review **pledge and netting terms** with counsel, and rotate **lower-yield** collateral into FHLB/Fed baskets where advance **loan-to-value** still permits.",
      act: "Open collateral optimization",
    }
  ),

  ls_hqla_composition: script(
    {
      r: "user",
      t: "Summarize HQLA levels after regulatory haircuts.",
    },
    {
      r: "assistant",
      t: "**L1** dominates; **L2B** is a small slice — overall HQLA **$4.8B** post-haircut.",
      tbl: T(
        ["Level", "$B", "Share"],
        [
          ["L1", "3.1", "65%"],
          ["L2A", "1.3", "27%"],
          ["L2B", "0.4", "8%"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why does a few hundred basis points in L2B still matter?",
    },
    {
      r: "assistant",
      t: "L2B caps in the **rule** can bind before notional runs out — it is the **marginal** bucket for incremental LCR.",
    },
    {
      r: "user",
      t: "Stress takeaway?",
    },
    {
      r: "assistant",
      t: "If L2B approaches cap, **rotate** into L2A agency **TBA** settle to preserve capacity.",
      act: "Simulate L2B cap",
    }
  ),

  fc_fhlb_advances: script(
    {
      r: "user",
      t: "What is usable FHLB capacity after collateral coverage?",
    },
    {
      r: "assistant",
      t: "Advances **$1.25B** outstanding with **168%** coverage — **$850M** incremental within policy.",
      tbl: T(
        ["Item", "Value"],
        [
          ["Outstanding", "$1.25B"],
          ["Coverage", "168%"],
          ["Incremental", "$850M"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why would coverage drop if advance balances are flat?",
    },
    {
      r: "assistant",
      t: "Agency MBS **marks** moved collateral value **lower** even though par balances unchanged.",
    },
    {
      r: "user",
      t: "Next step?",
    },
    {
      r: "assistant",
      t: "Post **fresh** marks to FHLB portal and request **line reaffirmation** before next draw.",
      act: "Create FHLB checklist",
    }
  ),

  fc_fed_discount_window: script(
    {
      r: "user",
      t: "Is discount window actually usable in a stress window?",
    },
    {
      r: "assistant",
      t: "Pledged **$1.8B** with **$1.5B** usable capacity; **communications and governance** around discount-window use are documented; the last operational test **succeeded**.",
      tbl: T(
        ["Check", "Status"],
        [
          ["Legal docs", "Current"],
          ["Collateral ops", "Tested"],
          ["Comms plan", "Ready"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why keep DW readiness if we prefer FHLB historically?",
    },
    {
      r: "assistant",
      t: "DW is **same-day** capacity when FHLB **collateral rotation** cannot clear intraday.",
    },
    {
      r: "user",
      t: "Board line?",
    },
    {
      r: "assistant",
      t: '"The discount window is **contingent liquidity**, not **everyday** funding—it is **tested** and **available** if needed."',
      act: "Add to resilience appendix",
    }
  ),

  fc_repo_credit_lines: script(
    {
      r: "user",
      t: "Summarize repo and correspondent line headroom.",
    },
    {
      r: "assistant",
      t: "Repo is **unused**; correspondent lines show **$250M** available; total **$970M** with docs current.",
      tbl: T(
        ["Source", "Available"],
        [
          ["Repo", "$620M"],
          ["Correspondent", "$250M"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is repo unused if spreads are tight?",
    },
    {
      r: "assistant",
      t: "You are **optimizing** all-in cost — repo is **backup** when FHLB **pricing** spikes intraday.",
    },
    {
      r: "user",
      t: "Trigger to tap?",
    },
    {
      r: "assistant",
      t: "If FHLB **all-in** cost exceeds repo **spread over overnight funding** by **>15 bp** for more than **two** consecutive business days.",
      act: "Set pricing alert",
    }
  ),

  fc_contingent_funding: script(
    {
      r: "user",
      t: "Stack-rank contingent sources by speed and cost.",
    },
    {
      r: "assistant",
      t: "**Repo** fastest but smaller; **DW** largest same-day; **FHLB** best cost for term.",
      tbl: T(
        ["Source", "Speed", "Cost"],
        [
          ["Repo", "Hours", "Med"],
          ["DW", "Hours", "High"],
          ["FHLB", "1–2d", "Lower"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why rank speed ahead of cost in a deposit stress?",
    },
    {
      r: "assistant",
      t: "Day-one **survival** is about **settlement** certainty; cost optimization is **day-two**.",
    },
    {
      r: "user",
      t: "One chart for ALCO?",
    },
    {
      r: "assistant",
      t: "**Waterfall** timeline: repo → DW → FHLB term ladder with **capacity** bars.",
      act: "Export waterfall PNG",
    }
  ),

  fc_ilst_projection: script(
    {
      r: "user",
      t: "How does the 5–7 day ILST path look base vs stress?",
    },
    {
      r: "assistant",
      t: "The **base** case stays **above** internal threshold throughout. Under **stress**, the index falls to **~4.4** by day 7—still **above** the policy floor but close enough to warrant ALCO attention.",
      tbl: T(
        ["Day", "Base", "Stress"],
        [
          ["D1", "8.7", "8.7"],
          ["D7", "7.9", "4.4"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why does stress dive faster after day 3?",
    },
    {
      r: "assistant",
      t: "Assumes **correspondent** pulls + **delayed** wholesale maturities hitting together.",
    },
    {
      r: "user",
      t: "Action if stress breaches 5d threshold?",
    },
    {
      r: "assistant",
      t: "Prepare a **staggered high-quality liquid asset** sale ladder and **defer** discretionary capital actions (e.g. buybacks or supplemental dividends) until ALCO signs off.",
      act: "Arm contingency checklist",
    }
  ),

  fc_recommended_actions: script(
    {
      r: "user",
      t: "Turn the recommended actions rail into an ordered execution list.",
    },
    {
      r: "assistant",
      t: "Order: **pricing** on uninsured, **HQLA** deployment review, then **funding mix** shift.",
      tbl: T(
        ["Priority", "Action"],
        [
          ["1", "Deposit pricing guardrails"],
          ["2", "HQLA sale vs FHLB advance"],
          ["3", "Term out wholesale"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why pricing before HQLA sales?",
    },
    {
      r: "assistant",
      t: "Slowing **core** outflows reduces **need** to monetize HQLA at bad marks.",
    },
    {
      r: "user",
      t: "Owner?",
    },
    {
      r: "assistant",
      t: "**Treasury** leads pricing memo with **Deposits** co-own; **CFO** signs off on HQLA ladder.",
      act: "Assign RACI",
    }
  ),

  lcr_ratio_walk: script(
    {
      r: "user",
      t: "Walk me from yesterday’s LCR print to today’s projected close.",
    },
    {
      r: "assistant",
      t: "Ratio held **124%** yesterday; today’s path is **122–123%** as HQLA marks drift and inflows season weaker post-payroll.",
      tbl: T(
        ["Component", "Δ vs prior"],
        [
          ["HQLA numerator", "−0.4%"],
          ["Net outflows 30d", "+0.2%"],
          ["Inflows due <30d", "−0.1%"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why would a 1–2 point swing matter if we are still above 100%?",
    },
    {
      r: "assistant",
      t: "Internal **buffer** is 115% — you are crossing into **yellow** governance where ALCO wants pre-positioned **HQLA** trades documented.",
    },
    {
      r: "user",
      t: "Fastest stabilizer?",
    },
    {
      r: "assistant",
      t: "**Repo** against government securities versus selling outright—preserves high-quality liquid assets for the ratio and avoids **realized** loss volatility in earnings.",
      act: "Draft LCR bridge memo",
    }
  ),

  lcr_inflow_outflow: script(
    {
      r: "user",
      t: "Which 30-day buckets are driving net outflows in the LCR denominator?",
    },
    {
      r: "assistant",
      t: "**Retail** is stable; **wholesale** and **correspondent** balances are the movers—mostly maturing **listed-rate wholesale** CDs and a **brokered** roll-off still working through the book.",
      tbl: T(
        ["Bucket", "Run-off"],
        [
          ["Wholesale CDs", "$180M"],
          ["Correspondent", "$95M"],
          ["Operational deposits", "$12M"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why treat correspondent balances as less stable than retail in this window?",
    },
    {
      r: "assistant",
      t: "Two large **NBFI** clients showed **prior** volatility around quarter-end — model assigns higher **beta** until balances season for 10 days.",
    },
    {
      r: "user",
      t: "Mitigation?",
    },
    {
      r: "assistant",
      t: "Blend **term FHLB** with selective **deposit** specials on insured tiers to keep denominator smooth without maxing brokered.",
      act: "Open funding ladder ticket",
    }
  ),

  lcr_currency_mismatch: script(
    {
      r: "user",
      t: "Summarize FX mismatch risk inside the LCR numerator after today’s spot moves.",
    },
    {
      r: "assistant",
      t: "GBP and EUR **HQLA** haircuts widened slightly; mismatch remains **within** policy but **concentrated** in one legal entity.",
      tbl: T(
        ["CCY", "Haircut Δ", "Exposure"],
        [
          ["EUR", "+15 bps", "$420M"],
          ["GBP", "+10 bps", "$310M"],
          ["JPY", "flat", "$90M"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why does a small haircut change create outsized LCR noise?",
    },
    {
      r: "assistant",
      t: "Because **Level 1** liquid assets are already close to internal buffers—small **valuation** shifts flow straight through the numerator while modeled **30-day outflows** move more slowly this week.",
    },
    {
      r: "user",
      t: "Hedge or reposition?",
    },
    {
      r: "assistant",
      t: "Prefer **natural** hedge via cross-currency **repo** vs FX forwards to avoid basis risk with treasury’s existing hedge book.",
      act: "Book ALCO slot",
    }
  ),

  scen_severe_outflow: script(
    {
      r: "user",
      t: "Run interpretation of the severe retail + wholesale combined outflow scenario.",
    },
    {
      r: "assistant",
      t: "Day-1–3 survive on **HQLA** + **FHLB**; day-4 gap opens if **correspondent** pulls accelerate — ILST crosses internal **amber** on day 5.",
      tbl: T(
        ["Day", "Liquidity index"],
        [
          ["D1", "8.6"],
          ["D3", "7.4"],
          ["D5", "5.9"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why does the model accelerate outflows after day 3?",
    },
    {
      r: "assistant",
      t: "The model assumes **higher depositor sensitivity** after several days of stress (headline and market-driven behavior), layered with **wholesale maturities** and correspondent sweeps landing in the same window.",
    },
    {
      r: "user",
      t: "First playbook move?",
    },
    {
      r: "assistant",
      t: "Confirm **FHLB** advance capacity with counsel and ops, and align with large correspondents on **intraday** wire expectations before the scenario’s tightest window (day 3 onward).",
      act: "Arm stress playbook",
    }
  ),

  scen_rates_contingent: script(
    {
      r: "user",
      t: "Overlay a +100 bps parallel shift on contingent liquidity draws.",
    },
    {
      r: "assistant",
      t: "Higher **rates** lift **advance** costs but also **slow** deposit betas slightly — net effect is **neutral** to mildly negative on day-7 ILST.",
      tbl: T(
        ["Source", "Δ ILST d7"],
        [
          ["FHLB cost", "−0.2d"],
          ["Deposit beta", "+0.1d"],
          ["HQLA marks", "−0.3d"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why would deposit beta help ILST if balances are shrinking?",
    },
    {
      r: "assistant",
      t: "Slower **migration** of balances into rate-sensitive, high-beta products reduces the **speed** of uninsured outflows in the retail portion of the model.",
    },
    {
      r: "user",
      t: "Hedging angle?",
    },
    {
      r: "assistant",
      t: "Retain **receive-fixed** hedges on the wholesale funding mix; defer locking **all-in** fixed-rate funding until ALCO has **two weeks** of stable flow data.",
      act: "Share rates overlay",
    }
  ),

  scen_idiosyncratic_credit: script(
    {
      r: "user",
      t: "Stress the idiosyncratic CRE downgrades path for treasury liquidity.",
    },
    {
      r: "assistant",
      t: "Mark-driven **HQLA** hits are modest; real pain is **margin** calls on repo with two CRE funds — peaks on **T+2**.",
      tbl: T(
        ["Counterparty", "Peak call"],
        [
          ["Fund A", "$62M"],
          ["Fund B", "$41M"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is repo collateral not absorbing that spike?",
    },
    {
      r: "assistant",
      t: "Haircuts **stepped** after downgrade notices — desk needs fresh **cash** not just collateral shuffle.",
    },
    {
      r: "user",
      t: "Bridge?",
    },
    {
      r: "assistant",
      t: "Line up **DW** standby + **agency** repo roll-down; communicate **grid** limits to desk by noon.",
      act: "Notify credit desk",
    }
  ),

  intra_grid_net: script(
    {
      r: "user",
      t: "What is the aggregate grid net across Fed, nostro, and CHIPS as of last refresh?",
    },
    {
      r: "assistant",
      t: "In aggregate you are **+$210M** long at the Fed after CHIPS **prefunding**. **Nostro** accounts are flat overall—**modestly short Canadian-dollar** balances only.",
      tbl: T(
        ["Rail", "Net"],
        [
          ["Fed", "+$240M"],
          ["CHIPS", "−$18M"],
          ["Nostro", "−$12M"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is CHIPS negative if Fed is long?",
    },
    {
      r: "assistant",
      t: "**Settlement timing**: CHIPS **releases** trail Fed **credits** from the morning **clearing / DTCC** cycle—so Fed can look long before CHIPS catches up.",
    },
    {
      r: "user",
      t: "Watch item next hour?",
    },
    {
      r: "assistant",
      t: "Two **large** CHIPS releases at **:20** and **:45** — pre-stage **Fed** sends if nostro CAD does not cover by **:15**.",
      act: "Set payment reminder",
    }
  ),

  intra_payment_windows: script(
    {
      r: "user",
      t: "List critical payment windows where we are tightest on intraday credit.",
    },
    {
      r: "assistant",
      t: "Tightest between **14:00–15:30 ET** when **corporate** wires overlap **muni** sweeps; daylight cushion **$55M** at worst point.",
      tbl: T(
        ["Window", "Cushion"],
        [
          ["11:30–12:30", "$120M"],
          ["14:00–15:30", "$55M"],
          ["16:00–17:00", "$90M"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why is the afternoon window worse than open?",
    },
    {
      r: "assistant",
      t: "**Retail** ACH returns batch plus **two** large **FX** fixes hit before Fed **close** — predictable but heavy.",
    },
    {
      r: "user",
      t: "Action?",
    },
    {
      r: "assistant",
      t: "Request **early** Fed pass from ops and cap **discretionary** wires from trading desks during **14–15** window.",
      act: "Ping ops lead",
    }
  ),

  intra_fed_wire_cluster: script(
    {
      r: "user",
      t: "Do we have a FedWire cluster risk from the three megacap clients today?",
    },
    {
      r: "assistant",
      t: "Yes — combined **out** wires could reach **$480M** in a 20-minute band if all three execute **same** templates as last month.",
      tbl: T(
        ["Client", "Indicative"],
        [
          ["Client 1", "$190M"],
          ["Client 2", "$150M"],
          ["Client 3", "$140M"],
        ]
      ),
    },
    {
      r: "user",
      t: "Why stagger client messaging instead of just pre-funding?",
    },
    {
      r: "assistant",
      t: "Pre-funding **locks** HQLA path and can **hurt** LCR if not recycled same day — **stagger** reduces peak velocity with minimal numerator cost.",
    },
    {
      r: "user",
      t: "Who calls clients?",
    },
    {
      r: "assistant",
      t: "**Relationship managers** lead client outreach with **treasury copied**; use a short **stagger** between payment times so peaks spread out—without referencing other clients’ schedules.",
      act: "Send RM script",
    }
  ),
}

export function getTreasuryGenieScript(scriptId: string | null | undefined): GenieScriptMsg[] {
  const id = scriptId && scriptId in TREASURY_GENIE_SCRIPTS ? scriptId : "genie_assistant"
  return TREASURY_GENIE_SCRIPTS[id] ?? TREASURY_GENIE_SCRIPTS.genie_assistant
}

export function getTreasuryGenieSurfaceTitle(scriptId: string | null | undefined): string {
  const id = scriptId && scriptId in TREASURY_GENIE_LABELS ? scriptId : "genie_assistant"
  return TREASURY_GENIE_LABELS[id] ?? "Genie Assistant"
}
