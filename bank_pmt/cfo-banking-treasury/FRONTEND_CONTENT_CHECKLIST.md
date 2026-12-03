# CFO Treasury - Frontend Content Verification Checklist

Use this checklist to manually verify that each tab renders with correct data.

---

## Tab 1: Command Center

**When you click:** Sidebar > Command Center (should be default on load)

### Expected Content

#### Top Banner
- [ ] Title: "Treasury Command Center"
- [ ] Subtitle: "One governed view — liquidity, ALM, capital & real-time settlement"
- [ ] Time selector: "Last 2 Days" (dropdown)
- [ ] Timestamp: "As of Jul 20, 2026, 06:03 PM EDT"
- [ ] Refresh button

#### Market Ticker Row (7 rates with direction arrows)
- [ ] Fed Funds: **4.50%** (flat arrow →)
- [ ] SOFR: **4.32%** (flat arrow →)
- [ ] UST 2Y: **3.95%** (up arrow ↑)
- [ ] UST 10Y: **4.25%** (up arrow ↑)
- [ ] 2s10s spread: **+30bp** (up arrow ↑)
- [ ] Prime: **7.50%** (flat arrow →)
- [ ] SOFR 1M: **4.30%** (down arrow ↓)

#### 6 KPI Tiles (with sparkline trend charts)
| KPI | Value | Status | Trend | Sub-text |
|-----|-------|--------|-------|----------|
| Fed Reserve Balance | $3.20B | Green | Up trend 📈 | intraday • +$180M from open |
| LCR | 122% | Green | Down trend 📉 | HQLA ÷ 30d outflow • floor 100% |
| CET1 Ratio | 12.8% | Green | Flat trend → | floor 7.0% • well above |
| NSFR | 114% | Green | Down trend 📉 | ASF ÷ RSF • floor 100% |
| Uninsured Deposits | 37% | **Yellow** | Up trend 📈 | ceiling 40% • watch (+0.9 WoW) |
| Net Interest Margin | 3.35% | Green | Down trend 📉 | NII $2.40B (12M) • −$50M vs plan |

#### Fed Reserve Intraday Chart
- X-axis: Time (8AM, 10AM, 12PM, 2PM, 4PM, EOD)
- Y-axis: Balance ($B)
- **Actual balance line** (dark): 3.02 → 3.11 → 3.20 → 3.05 → 3.14 → (EOD)
- **Projected balance line** (light): Similar pattern, EOD 3.22B
- **Floor reference line** (red): 2.5B
- Trough: 2.94B at 2PM (labeled with headroom to floor)

#### AI Alert Rail (4 alerts, color-coded by severity)
- **Alert 1 (RED - HIGH):** "Uninsured deposits 37% · nearing 40% ceiling"
  - Metric: A-2041
  - Action: "Launch targeted retention pricing..."
  - Owner: Head of Liquidity

- **Alert 2 (ORANGE - MEDIUM):** "NII −$50M vs. plan · deposit beta 0.46"
  - Metric: A-2042
  - Action: "Add $1.5B received-fixed swaps..."
  - Owner: Head of ALM

- **Alert 3 (ORANGE - MEDIUM):** "CCAR 2026 cycle · submission in 47 days"
  - Metric: A-2043
  - Action: "Review the CRE stress assumptions..."
  - Owner: Capital Planning

- **Alert 4 (BLUE - LOW):** "Fed master account $3.20B · settling normally"
  - Metric: A-2044
  - Action: "No action — monitored live..."
  - Owner: Treasury Operations

#### Genie Assistant Panel (at bottom)
- [ ] Panel title: "Genie" or "Smart Assist"
- [ ] User prompt: "If the Fed cuts 50bps and 12% of non-maturity deposits run off, what happens to NIM and where does LCR land?"
- [ ] AI response: "NIM compresses ~9bps... [full response]"
- [ ] Input field for new questions
- [ ] Send/submit button

#### Deposit Tracker (side/bottom panel - optional)
- [ ] Insured deposits: **$36.2B** (63%)
- [ ] Uninsured deposits: **$21.3B** (37%)
- [ ] Total: **$57.5B**
- [ ] Trend: 7-day history showing uninsured rising from 36.1% to 37.0%

---

## Tab 2: ALM / Interest-Rate Risk

**When you click:** Sidebar > ALM / Interest-Rate Risk

### Expected Content

#### Section Title
- [ ] Page title or heading indicating ALM/Interest-Rate Risk focus

#### 5 KPI Tiles
| KPI | Value | Status | Sub-text |
|-----|-------|--------|----------|
| Net Interest Income (12M) | $2.40B | Yellow | −$50M vs. $2.45B plan |
| Net Interest Margin | 3.35% | Green | NII ÷ avg earning assets |
| ΔEVE (+200bp) | −7.8% | Green | ceiling 15% • in limit |
| Blended Deposit Beta | 0.46 | Green | observed, cycle-to-date |
| 1Y Repricing Gap | +$5.8B | Green | asset-sensitive |

#### Loan Portfolio Table/Chart (6 categories)
| Loan Type | Balance | % Float | RW% | Yield |
|-----------|---------|---------|-----|-------|
| CRE | $14.4B | 45% | 100% | 6.9% |
| C&I | $12.5B | 62% | 100% | 7.1% |
| Resi mortgage | $11.0B | 22% | 50% | 5.4% |
| Auto | $4.5B | 5% | 100% | 7.4% |
| HELOC | $2.8B | 88% | 75% | 8.2% |
| Consumer/card | $2.8B | 35% | 100% | 9.5% |
| **TOTAL** | **$48.0B** | | | |

#### Repricing Schedule (bar chart or table)
- 0-30d: **$7.4B**
- 30-90d: **$6.1B**
- 90-365d: **$9.8B**
- 1-3y: **$13.2B**
- 3-5y: **$7.5B**
- 5y+: **$4.0B**

#### NII Sensitivity to Rate Shocks (line or bar chart)
- −300bp: **−$340M**
- −200bp: **−$220M**
- −100bp: **−$110M**
- Base (0bp): **$0M** (reference)
- +100bp: **+$100M**
- +200bp: **+$190M**
- +300bp: **+$260M**

#### Deposit Beta Trend Chart (6-quarter history)
- Q1-25: 0.38
- Q2-25: 0.41
- Q3-25: 0.43
- Q4-25: 0.45
- Q1-26: 0.46
- Q2-26: 0.46
- **Annotation:** "Rising trend; now at ceiling 0.50"

#### NIM Trend Chart (6-quarter history)
- Q1-25: 3.28%
- Q2-25: 3.31%
- Q3-25: 3.38%
- Q4-25: 3.42%
- Q1-26: 3.38%
- Q2-26: 3.35%
- **Annotation:** "Compressed 7bps vs 1M; pressure from deposit beta"

#### Repricing Gap Analysis (by maturity band)
- 0-3m: +$7.2B (asset-sensitive)
- 3-12m: +$4.1B (asset-sensitive)
- 1-3y: −$2.4B (liability-sensitive)
- 3-5y: −$3.8B (liability-sensitive)
- 5y+: −$1.9B (liability-sensitive)
- **Note:** Overall +$5.8B sensitivity

---

## Tab 3: Liquidity & Funding

**When you click:** Sidebar > Liquidity & Funding

### Expected Content

#### 4 KPI Tiles
| KPI | Value | Status | Sub-text |
|-----|-------|--------|----------|
| LCR | 122% | Green | HQLA ÷ 30d stressed outflow • floor 100% |
| NSFR | 114% | Green | ASF ÷ RSF • floor 100% |
| Uninsured Deposits | 37% | Yellow | ceiling 40% • watch |
| HQLA Buffer | $13.5B | Green | L1 78% / L2 22% |

#### Deposit Stability Pie/Stacked Chart (5 categories)
- [ ] Insured: **63%** (green segment) = $36.2B
- [ ] Uninsured: **37%** (yellow segment) = $21.3B
- [ ] Operational overlay: **41%** (annotation)
- [ ] Core (sticky): **74%** (annotation)
- [ ] Top-20 concentration: **16%** (annotation)

#### Funding Mix Table/Chart (5 sources with rates)
| Source | Balance | Rate |
|--------|---------|------|
| Core deposits | $47.9B | 2.1% |
| FHLB advances | $4.5B | 4.65% |
| Brokered deposits | $2.4B | 4.85% |
| Repo | $3.0B | 4.55% |
| Senior debt | $2.0B | 5.1% |
| **TOTAL LIABILITIES** | **~$60B** | |

#### HQLA Composition
- [ ] Level 1 (UST, reserves): **$10.5B** (78%)
- [ ] Level 2A (agency MBS): **$2.3B** (17%)
- [ ] Level 2B (corp/muni): **$0.7B** (5%)
- [ ] **TOTAL HQLA:** **$13.5B**

#### 30-Day LCR Stress Scenarios (3-line chart)
**Y-axis:** LCR % (0-140%)  
**X-axis:** Days (Today, D+5, D+10, D+15, D+20, D+25, D+30)

- **Baseline (stable):** 122% → 119% (minimal decline)
- **Adverse (yellow):** 122% → 109% (moderate stress)
- **Severely-adverse (red):** 122% → 100% (hits floor at day 30)
- **Floor line:** 100% (horizontal red line)

#### Deposit Trend (7-day history)
- [ ] Day -6: 57.9B total / Uninsured 36.1%
- [ ] Day -5: 57.8B total / Uninsured 36.3%
- [ ] Day -4: 57.7B total / Uninsured 36.5%
- [ ] Day -3: 57.6B total / Uninsured 36.6%
- [ ] Day -2: 57.6B total / Uninsured 36.8%
- [ ] Day -1: 57.5B total / Uninsured 36.9%
- [ ] Today: 57.5B total / Uninsured 37.0%
- **Trend:** Stable total, rising uninsured (+90bps WoW)

#### Regulatory Filing Status
- [ ] Form: **FR 2052A** (Complex-institution liquidity monitoring)
- [ ] Cadence: **Daily**
- [ ] Last submitted: **Today 06:12 ET**
- [ ] Status: **Submitted** ✓

---

## Tab 4: Capital

**When you click:** Sidebar > Capital

### Expected Content

#### 5 KPI Tiles
| KPI | Value | Status | Sub-text |
|-----|-------|--------|----------|
| CET1 Ratio | 12.8% | Green | floor 7.0% • well above (190bp headroom) |
| Tier 1 Capital | 13.9% | Green | CET1 + AT1 |
| Total Capital | 15.6% | Green | incl. Tier 2 |
| Leverage Ratio | 9.2% | Green | Tier 1 ÷ total exposure |
| RWA Density | 72% | Green | RWA $54B ÷ assets $75B |

#### RWA Composition Pie/Bar Chart ($54B total)
- [ ] Credit — CRE: **$18.0B** (33%)
- [ ] Credit — C&I: **$14.0B** (26%)
- [ ] Credit — other: **$16.0B** (30%)
- [ ] Market RWA: **$3.0B** (6%)
- [ ] Operational RWA: **$3.0B** (6%)

#### CCAR 2026 Cycle Status
- [ ] Status: **Active**
- [ ] Submission due in: **47 days**
- [ ] Scenario type: **Supervisory stress test** (9-quarter projection)

#### 9-Quarter CET1 Projection Chart (3 scenarios)
**Y-axis:** CET1 % (0-15%)  
**X-axis:** Quarters (Q1 through Q9)  
**Floor line:** 7.0% (red, horizontal)

**Baseline (green line):**
- Q1-Q4: 12.8% → 13.1%
- Q5-Q9: 13.2% → 13.6%
- Trend: Steady increase

**Adverse (orange line):**
- Q1-Q4: 12.8% → 11.6%
- Q5-Q9: 11.2% → 11.1%
- Trough: Q7-Q8 around 10.8-10.9%

**Severely-adverse (red line):**
- Q1-Q4: 12.8% → 10.4%
- Q5-Q6: 9.6% → **8.9% (TROUGH)** ← 190bp above floor
- Q7-Q9: 9.0% → 9.7%
- Trend: V-shaped recovery

#### Scenario Attribution (Severely-Adverse)
- [ ] Pre-provision net revenue: **+210bps** (income)
- [ ] Credit losses (CRE-led): **−420bps** (major drag)
- [ ] AOCI / securities marks: **−180bps** (rate impact)
- [ ] RWA migration: **−110bps** (portfolio shift)
- [ ] **Net CET1 change to trough: −390bps** (total impact)

#### Capital Actions Simulation (3 scenarios)
| Action | CET1 After | Delta | Detail |
|--------|-----------|-------|--------|
| +10% loan growth | 11.6% | −120bps | RWA +$5.4B |
| $500M buyback | 11.9% | −90bps | CET1 −$0.5B |
| Rate +100bp AOCI shock | 12.1% | −70bps | CET1 numerator −$0.4B |

---

## Tab 5: ALCO / Governance

**When you click:** Sidebar > ALCO / Governance

### Expected Content

#### Page Title/Heading
- [ ] "ALCO / Governance" or similar
- [ ] Subtitle: "Weekly risk governance with live limit tracking"

#### Limit Utilization Table (7 rows)
Show as table with columns: **Limit | Current | Type | Floor/Ceiling | Status | Owner | Utilization**

| # | Limit | Current | Type | Floor/Ceiling | Status | Owner | Util% |
|---|-------|---------|------|---------------|--------|-------|-------|
| 1 | LCR | 122% | Floor | 100% | ✓ OK (green) | Head of Liquidity | 82% |
| 2 | NSFR | 114% | Floor | 100% | ✓ OK (green) | Head of Liquidity | 88% |
| 3 | CET1 | 12.8% | Floor | 7.0% | ✓ OK (green) | Capital Planning | 55% |
| 4 | ΔEVE sensitivity | 7.8% | Ceiling | 15% | ✓ OK (green) | Head of ALM | 52% |
| 5 | Uninsured deposits | 37% | Ceiling | 40% | ⚠ NEAR (yellow) | Head of Liquidity | 93% |
| 6 | Deposit beta | 0.46 | Ceiling | 0.50 | ⚠ NEAR (yellow) | Head of ALM | 92% |
| 7 | Intraday overdraft | $0.0B | Ceiling | $2.5B | ✓ OK (green) | Treasury Ops | 0% |

#### Status Pill Legend
- [ ] Green pill: "OK" — Limit has headroom
- [ ] Yellow pill: "NEAR" — Limit utilization above 90%
- [ ] Red pill: "BREACH" — Limit exceeded (none in this case)

#### Decision Log (2 recent decisions, ordered newest first)

**Decision #1: DEC-118**
- [ ] Date/Time: **Today 09:40 ET**
- [ ] Owner: **Treasurer**
- [ ] Decision: "Approved $1.5B received-fixed swap overlay (5Y) to defend NIM"
- [ ] From Alert: **A-2042**
- [ ] Outcome: "ΔEVE moves to −6.9%; 12M NII gap narrows ~$18M. Executed via markets desk."

**Decision #2: DEC-117**
- [ ] Date/Time: **Yesterday 15:20 ET**
- [ ] Owner: **Head of Liquidity**
- [ ] Decision: "Launched retention pricing on 3 top-20 institutional relationships"
- [ ] From Alert: **A-2041**
- [ ] Outcome: "Uninsured trajectory flattened; re-assess at next ALCO."

#### Pre-Read Narrative Section
- [ ] Quarter: **Q2 2026**
- [ ] Cadence: **ALCO meets weekly · pre-read auto-drafted from governed tables**
- [ ] Key sections listed:
  - Executive Summary
  - Liquidity (LCR / NSFR / ILST)
  - Deposit Stability & Concentration
  - Interest-Rate Risk (NII / EVE)
  - Capital & CCAR Position
  - Limit Utilization & Breaches
  - Decisions & Action Items

- [ ] Insight statement: "One page replaces three teams reconciling three spreadsheets: every limit, owner, and decision is live and traceable to source via Unity Catalog lineage."

---

## Tab 6: FedNow Control Tower

**When you click:** Sidebar > FedNow Control Tower

### CRITICAL: Interactive Buffer Slider Test

#### Buffer Sizing Section
- [ ] **Buffer slider visible** (horizontal slider or dial)
- [ ] Current position indicator: **$900M** (default) or **$820M** (recommended)
- [ ] Slider range: **$400M (min) to $1,600M (max)**
- [ ] **TEST:** Click and drag slider from left to right
  - [ ] Slider moves smoothly
  - [ ] No JavaScript errors in console (F12 > Console)
  
#### Real-Time Updates on Slider Movement (CRITICAL)
When you drag the slider, verify these numbers update:
- [ ] "Risk" metric: Should decrease as buffer increases
- [ ] "NIM drag" metric: Should change (positive benefit shown)
- [ ] **NO console errors** should appear while dragging

#### Buffer Recommendation Box
- [ ] Recommended buffer: **$820M**
- [ ] Current intraday position: **$1.42B**
- [ ] Peak outflow: **$375M**
- [ ] Benefit statement: "releases ~$80M idle cash — about +0.6bps NIM vs. the defensive default"
- [ ] Opportunity yield: **3.1%**

#### 4 KPI Tiles
| KPI | Value | Status | Sub-text |
|-----|-------|--------|----------|
| Intraday position (Fed master) | $1.42B | Green | rolling • updated on last event 0.4s ago |
| LCR (real-time) | 128% | Green | −6pts vs. 1h ago |
| NSFR | 115% | Green | structural funding intact |
| Outflow velocity | $47M/hr | Yellow | 2.1x normal • weekend peak |

#### 12-Hour Intraday Position Projection Chart
**X-axis:** Time (+0h through +12h, hourly)  
**Y-axis:** Position ($B, 0-2B range)

- [ ] **Position line** (main): 1.42B → dips to 1.12B at +6h → recovers to 1.44B
  - Details: 1.42 → 1.29 → 1.15 → 1.12 → 1.19 → 1.33 → 1.44

- [ ] **Minimum required line** (red/orange): 1.1B (horizontal, below position)

- [ ] **Trough marker:** 1.12B at +6h (labeled)

- [ ] **Status annotation:** "Minimum required $1.1B; current plan maintains $1.12B cushion"

#### Payment Rails Status (4 cards/tiles)
Display as 4 equal cards showing status for each rail:

**Fedwire Card**
- [ ] Status: **NORMAL** ✓
- [ ] Volume today: **$9.1B**
- [ ] Transaction count: **1,980**
- [ ] Color: Green

**FedNow Card**
- [ ] Status: **ELEVATED** ⚠
- [ ] Volume today: **$310M**
- [ ] Transaction count: **512**
- [ ] Color: Yellow (elevated vs normal)

**RTP Card**
- [ ] Status: **NORMAL** ✓
- [ ] Volume today: **$220M**
- [ ] Transaction count: **388**
- [ ] Color: Green

**ACH Card**
- [ ] Status: **NORMAL** ✓
- [ ] Volume today: **$1.74B**
- [ ] Transaction count: **61,200**
- [ ] Color: Green

#### Runoff Velocity Scenarios (base vs stress)
Show as stacked or dual-line chart:

**Base Runoff** (green/normal):
- 0h: 0%
- 1h: 3%
- 2h: 7%
- 3h: 12%
- 4h: 18%
- 5h: 25%
- 6h: 33%

**Stress Runoff** (red/elevated):
- 0h: 0%
- 1h: 8%
- 2h: 19%
- 3h: 33%
- 4h: 48%
- 5h: 62%
- 6h: 74%

#### Real-Time Data Pipeline Documentation
- [ ] Section title: "Data architecture"
- [ ] **Ingest stage:** "Lakeflow / Structured Streaming — FedNow & RTP events, master-account balance, deposit flows"
- [ ] **Reconcile stage:** "Declarative Pipelines with data-quality expectations — continuous, catches breaks instantly"
- [ ] **Forecast stage:** "Mosaic AI + Lakebase — intraday forecast and dynamic buffer sizing"
- [ ] **Act stage:** "AI/BI + Genie on Unity Catalog — one governed view across treasury, payments, risk"

---

## Navigation & General UI

### Sidebar (Left, width ~223px)
- [ ] Databank logo at top
- [ ] "Databank" company name
- [ ] "Treasury Command Center" heading
- [ ] Section 1: "TREASURY FUNCTIONS"
  - [ ] "Command Center" (with green dot/LIVE indicator)
  - [ ] "ALM / Interest-Rate Risk"
  - [ ] "Liquidity & Funding"
  - [ ] "Capital"
- [ ] Section 2: "RISK & REAL-TIME"
  - [ ] "ALCO / Governance"
  - [ ] "FedNow Control Tower"
- [ ] Section 3: "SMART ASSIST"
  - [ ] "Genie One"
- [ ] "Return to CFO Hub" link
- [ ] Settings button
- [ ] User profile: "SC" / "Sarah Chen" / "Treasurer / CFO"

### Header (Top banner)
- [ ] Breadcrumb or page title
- [ ] Time range selector (e.g., "Last 2 Days")
- [ ] Timestamp ("As of [date/time] EDT")
- [ ] Refresh button

### Console Check (F12 > Console tab)
After navigating each tab, check:
- [ ] No red error messages
- [ ] No "Cannot read property" errors
- [ ] No "undefined" errors
- [ ] No React/Recharts rendering errors
- [ ] Any yellow warnings are acceptable (deprecation notices, etc.)

---

## Completion Checklist

Print this section and check off as you verify each tab:

```
TAB VERIFICATION CHECKLIST
==========================

Tab 1: Command Center
[ ] Title and subtitle render
[ ] 7 market rates visible with correct values and arrows
[ ] 6 KPI tiles show values, trends, and status colors
[ ] Fed intraday chart displays correctly
[ ] 4 alerts visible in alert rail
[ ] Genie panel shows prompt and answer
[ ] No console errors

Tab 2: ALM / Interest-Rate Risk
[ ] Tab navigation works (clicked and page loaded)
[ ] 5 KPI tiles visible with status colors
[ ] Loan portfolio shows 6 categories with correct balances
[ ] NII sensitivity chart shows rate scenarios
[ ] Deposit beta trend shows 6 quarters
[ ] Repricing gap analysis visible
[ ] No console errors

Tab 3: Liquidity & Funding
[ ] Tab navigation works
[ ] 4 KPI tiles: LCR, NSFR, Uninsured, HQLA
[ ] Deposit stability chart shows 63% / 37% breakdown
[ ] Funding mix shows 5 sources with rates
[ ] 30-day LCR stress scenarios visible
[ ] Regulatory filing status shown (FR 2052A submitted)
[ ] No console errors

Tab 4: Capital
[ ] Tab navigation works
[ ] 5 KPI tiles show capital ratios
[ ] RWA composition pie/chart displays
[ ] 9-quarter CCAR projection shows 3 scenarios
[ ] Floor line (7.0%) marked on chart
[ ] Severely-adverse trough at 8.9% (Q6)
[ ] Capital actions table visible
[ ] No console errors

Tab 5: ALCO / Governance
[ ] Tab navigation works
[ ] Limit utilization table shows 7 rows
[ ] Status pills: 5 green, 2 yellow (not red)
[ ] Owners assigned to each limit
[ ] Decision log shows DEC-118 and DEC-117
[ ] Pre-read narrative section visible
[ ] No console errors

Tab 6: FedNow Control Tower
[ ] Tab navigation works
[ ] Buffer slider VISIBLE and DRAGGABLE
[ ] Slider range: $400M-$1,600M
[ ] Try dragging slider:
    [ ] Slider moves smoothly
    [ ] "Risk" number updates
    [ ] "NIM drag" number updates
    [ ] NO console errors appear while dragging
[ ] 4 KPI tiles visible
[ ] 12-hour position chart shows projection
[ ] Payment rails status (4 cards) visible
[ ] Runoff velocity scenarios visible
[ ] No console errors

OVERALL STATUS
[ ] All 6 tabs navigate without errors
[ ] Data matches expected values
[ ] FedNow slider is fully functional
[ ] No console errors found
[ ] Ready for UAT/demo
```

---

## Troubleshooting

### If a tab shows blank content:
1. **Check console:** F12 > Console tab
2. **Look for error messages:** "Cannot read property", "undefined", etc.
3. **If 404 error:** Backend not running on port 8099
4. **If blank with no errors:** Backend API OK but frontend component not rendering
   - Try refreshing page (Cmd+R or F5)
   - Check if you're on correct URL: http://127.0.0.1:8099

### If FedNow slider doesn't work:
1. **Check console:** Should have no errors
2. **Try clicking on slider:** Should allow drag
3. **Verify numbers update:** Watch for "risk" and "NIM drag" changes
4. **If no response:** Frontend may need rebuild
   - From terminal: `cd /path/to/cfo-banking-treasury/frontend && npm run build`
   - Then reload page

### If data shows old values or zeros:
1. **Refresh page:** Cmd+R or F5
2. **Check backend:** Flask should be running on 127.0.0.1:8099
3. **Verify API:** Open http://127.0.0.1:8099/api/dashboard?timeframe=2d in browser
   - Should show JSON response with data
   - If 404, Flask backend is down

---

**Test Document Version:** 1.0  
**Last Updated:** July 20, 2026  
**Status:** Ready for manual verification
