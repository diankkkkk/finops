// Realistic synthetic banking data for RWA Reconciliation Demo
// Simulates Acme Bank GL vs Risk system reconciliation with Basel III/CRR-flavoured breaks.

// ---------- Reference data ----------
const counterparties = [
  { name: 'Tesco PLC', sector: 'Retail', country: 'GB', rating: 'BBB', lei: '213800VZMAGVIU6VE355' },
  { name: 'Vodafone Group', sector: 'Telecom', country: 'GB', rating: 'BBB+', lei: '213800TB53ELEUKM7Q61' },
  { name: 'BP PLC', sector: 'Energy', country: 'GB', rating: 'A-', lei: '213800LBQA1Y9L22JB70' },
  { name: 'GlaxoSmithKline', sector: 'Pharma', country: 'GB', rating: 'A', lei: '213800XRM8QH41ITL1P1' },
  { name: 'Barclays Bank', sector: 'Banking', country: 'GB', rating: 'A', lei: 'G5GSEF7VJP5I7OUK5573' },
  { name: 'HSBC Holdings', sector: 'Banking', country: 'GB', rating: 'AA-', lei: 'MP6I5ZYZBEU3UXPYFY54' },
  { name: 'Lloyds Banking Group', sector: 'Banking', country: 'GB', rating: 'A', lei: 'H7FNTJ4851HG0EXQ1Z70' },
  { name: 'HM Treasury', sector: 'Sovereign', country: 'GB', rating: 'AA', lei: '549300A7ACN7RWDDQA60' },
  { name: 'French Republic', sector: 'Sovereign', country: 'FR', rating: 'AA', lei: '969500TJ5KRTCJQSRN48' },
  { name: 'Federal Republic of Germany', sector: 'Sovereign', country: 'DE', rating: 'AAA', lei: '529900JZTYQOYXZJFV04' },
  { name: 'Toyota Motor Corp', sector: 'Auto', country: 'JP', rating: 'A+', lei: '5493006NNFXYQ7VV2L20' },
  { name: 'Samsung Electronics', sector: 'Tech', country: 'KR', rating: 'AA-', lei: '988400VZLDD76FZEDE91' },
  { name: 'BHP Group', sector: 'Mining', country: 'AU', rating: 'A', lei: 'WZE1WSENV6JSZFK0JC28' },
  { name: 'Rio Tinto', sector: 'Mining', country: 'AU', rating: 'A', lei: '213800YOEO5OQ72G2R82' },
  { name: 'Unilever PLC', sector: 'Consumer', country: 'GB', rating: 'A+', lei: '549300MKFYEKVRWML317' },
  { name: 'AstraZeneca', sector: 'Pharma', country: 'GB', rating: 'A-', lei: '213800TXHRBNXA3CMW10' },
  { name: 'Shell PLC', sector: 'Energy', country: 'GB', rating: 'A+', lei: 'BCNV0JP21PI9B1TRCH50' },
  { name: 'British Airways', sector: 'Aviation', country: 'GB', rating: 'BB+', lei: '213800LOFOUWJAFBZX25' },
  { name: 'Rolls-Royce Holdings', sector: 'Aerospace', country: 'GB', rating: 'BBB-', lei: '213800EC7997ZBL9ZG03' },
  { name: 'BAE Systems', sector: 'Defence', country: 'GB', rating: 'BBB+', lei: '213800BPCZQMVXGRB395' },
  { name: 'Sainsbury PLC', sector: 'Retail', country: 'GB', rating: 'BBB', lei: '213800HL67G9PC1CC072' },
  { name: 'Centrica PLC', sector: 'Utilities', country: 'GB', rating: 'BBB', lei: 'E26EDVBGJXF4NL34VP61' },
  { name: 'National Grid', sector: 'Utilities', country: 'GB', rating: 'A-', lei: '213800QFTX5I0LPDJU92' },
  { name: 'Diageo PLC', sector: 'Consumer', country: 'GB', rating: 'A', lei: '213800ZVIELEA1HT3E47' },
  { name: 'Reckitt Benckiser', sector: 'Consumer', country: 'GB', rating: 'A-', lei: '5493003JFSMOJG48V108' },
  { name: 'Republic of Italy', sector: 'Sovereign', country: 'IT', rating: 'BBB', lei: '8156006F9327A4BFC7A1' },
  { name: 'Kingdom of Spain', sector: 'Sovereign', country: 'ES', rating: 'A', lei: '959800DQQUAMV0K08004' },
  { name: 'Sumitomo Mitsui', sector: 'Banking', country: 'JP', rating: 'A', lei: 'L7JJDP49JSZ1RKQX0H06' },
  { name: 'Deutsche Bank AG', sector: 'Banking', country: 'DE', rating: 'A-', lei: '7LTWFZYICNSX8D621K86' },
  { name: 'BNP Paribas', sector: 'Banking', country: 'FR', rating: 'A+', lei: 'R0MUWSFPU8MPRO8K5P83' },
];

const assetTypes = [
  'Commercial Loan', 'Residential Mortgage', 'Sovereign Bond',
  'Corporate Bond', 'Interbank Loan', 'Trade Finance', 'Project Finance',
  'Revolving Credit', 'Term Loan', 'Letter of Credit', 'IRS Derivative', 'FX Forward'
];

const bookingEntities = ['Acme Bank Plc', 'Acme Markets Plc', 'Acme International', 'Acme Markets NV'];

const assignees = [
  'S. Chen', 'M. Okonkwo', 'R. Patel', 'L. Brennan', 'A. Khoury', 'J. Takahashi', 'T. Fitzgerald'
];

const exposureClassMap = {
  Sovereign: 'CRR Art 112(a) - Central governments',
  Bank: 'CRR Art 112(c) - Institutions',
  Corporate: 'CRR Art 112(g) - Corporates',
  'Secured Mortgage': 'CRR Art 112(i) - Residential property',
  Retail: 'CRR Art 112(h) - Retail',
  'Past Due': 'CRR Art 112(k) - Past due',
  Equity: 'CRR Art 112(p) - Equity',
};

// ---------- Deterministic PRNG ----------
function seededRandom(seed) {
  let s = seed;
  return () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; };
}
const rand = seededRandom(42);
function pick(arr) { return arr[Math.floor(rand() * arr.length)]; }
function randBetween(min, max) { return min + rand() * (max - min); }
function randInt(min, max) { return Math.floor(randBetween(min, max + 1)); }
function roundTo(n, d) { return Math.round(n * Math.pow(10, d)) / Math.pow(10, d); }
function randomDate(startYear, endYear) {
  const y = randInt(startYear, endYear);
  const m = randInt(1, 12);
  const d = randInt(1, 28);
  return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}
function shuffleCopy(arr) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

function generateAssetId(type, index) {
  const prefixes = {
    'Commercial Loan': 'CL', 'Residential Mortgage': 'RM', 'Sovereign Bond': 'SB',
    'Corporate Bond': 'CB', 'Interbank Loan': 'IL', 'Trade Finance': 'TF',
    'Project Finance': 'PF', 'Revolving Credit': 'RC', 'Term Loan': 'TL',
    'Letter of Credit': 'LC', 'IRS Derivative': 'DV', 'FX Forward': 'FX'
  };
  return `${prefixes[type] || 'XX'}-${String(index).padStart(4, '0')}`;
}

function getGLRiskCategory(cp, assetType) {
  if (cp.sector === 'Sovereign') return 'Sovereign';
  if (cp.sector === 'Banking') return 'Bank';
  if (assetType === 'Residential Mortgage') return 'Secured Mortgage';
  if (assetType === 'Interbank Loan') return 'Bank';
  return 'Corporate';
}

function getRiskWeight(category, rating) {
  if (category === 'Sovereign') {
    if (['AAA', 'AA', 'AA-', 'AA+'].includes(rating)) return 0;
    if (['A+', 'A', 'A-'].includes(rating)) return 20;
    return 50;
  }
  if (category === 'Bank') {
    if (['AAA', 'AA', 'AA-', 'AA+'].includes(rating)) return 20;
    if (['A+', 'A', 'A-'].includes(rating)) return 50;
    return 100;
  }
  if (category === 'Secured Mortgage') return 35;
  if (category === 'Retail') return 75;
  return 100;
}

function pdFromRating(rating) {
  const table = { AAA: 0.02, AA: 0.03, 'AA+': 0.03, 'AA-': 0.05, 'A+': 0.07, A: 0.10, 'A-': 0.15, 'BBB+': 0.25, BBB: 0.40, 'BBB-': 0.70, 'BB+': 1.20, BB: 2.00, 'BB-': 3.50, 'B+': 5.50, B: 8.00, 'B-': 12.00 };
  return table[rating] ?? 2.00;
}

function lgdFromCategory(category, secured) {
  if (secured) return 20;
  if (category === 'Sovereign') return 45;
  if (category === 'Bank') return 45;
  if (category === 'Corporate') return 45;
  if (category === 'Retail') return 65;
  return 45;
}

function formatGBP(value) {
  if (value >= 1000000000) return `£${(value / 1000000000).toFixed(1)}bn`;
  if (value >= 1000000) return `£${(value / 1000000).toFixed(1)}m`;
  if (value >= 1000) return `£${(value / 1000).toFixed(0)}k`;
  return `£${value}`;
}

// ---------- Constants ----------
const N_ASSETS = 260;
const AS_OF_DATE = '2026-04-14';
const fxRatesGL = { GBP: 1.0, USD: 0.7892, EUR: 0.8573, JPY: 0.005234 };

// ---------- Phase 1: generate positions ----------
const glPositions = [];
const riskPositions = [];   // will be mutated during break phase

for (let i = 0; i < N_ASSETS; i++) {
  const cp = pick(counterparties);
  const assetType = pick(assetTypes);
  const ccy = cp.country === 'GB' ? 'GBP' :
    cp.country === 'JP' ? 'JPY' :
    ['FR', 'DE', 'IT', 'ES'].includes(cp.country) ? 'EUR' : pick(['USD', 'EUR', 'GBP']);
  const notionalLocal = roundTo(randBetween(5, 250) * 1000000, 0);
  const glFxRate = fxRatesGL[ccy];
  const glFxDate = '2026-04-10';
  const notionalGBP = roundTo(notionalLocal * glFxRate, 0);
  const glCategory = getGLRiskCategory(cp, assetType);
  const correctRW = getRiskWeight(glCategory, cp.rating);
  const bookingDate = randomDate(2022, 2025);
  const maturityDate = randomDate(2026, 2032);
  const assetId = generateAssetId(assetType, i + 1);
  const isSecured = ['Residential Mortgage', 'Commercial Loan', 'Project Finance'].includes(assetType) && rand() > 0.3;
  const collateralId = isSecured ? `COL-${String(i + 1).padStart(4, '0')}` : null;
  const collateralValue = isSecured ? roundTo(notionalGBP * randBetween(0.6, 1.2), 0) : 0;
  const bookingEntity = pick(bookingEntities);
  const book = ['IRS Derivative', 'FX Forward'].includes(assetType) ? 'Trading' : (rand() > 0.85 ? 'Trading' : 'Banking');
  const maturityYears = roundTo(randBetween(0.5, 7), 1);
  const pd = pdFromRating(cp.rating);
  const lgd = lgdFromCategory(glCategory, isSecured);
  const ead = roundTo(notionalGBP * randBetween(0.9, 1.05), 0);

  const base = {
    asset_id: assetId, counterparty: cp.name, lei: cp.lei,
    sector: cp.sector, country: cp.country, rating: cp.rating,
    asset_type: assetType, currency: ccy, notional_local: notionalLocal,
    fx_rate: glFxRate, fx_rate_date: glFxDate, notional_gbp: notionalGBP,
    booking_date: bookingDate, maturity_date: maturityDate, maturity_years: maturityYears,
    risk_category: glCategory,
    exposure_class: exposureClassMap[glCategory] || exposureClassMap.Corporate,
    risk_weight_pct: correctRW,
    is_secured: isSecured, collateral_id: collateralId, collateral_value_gbp: collateralValue,
    booking_entity: bookingEntity, book,
    pd_pct: pd, lgd_pct: lgd, ead_gbp: ead,
    rwa_amount: roundTo(notionalGBP * (correctRW / 100), 0),
  };
  glPositions.push(base);
  riskPositions.push({ ...base });
}

// ---------- Phase 2: pick eligible indices per break type (disjoint across types) ----------
const allIndices = glPositions.map((_, i) => i);
const shuffled = shuffleCopy(allIndices);
const taken = new Set();

function sample(filterFn, count) {
  const out = [];
  for (const i of shuffled) {
    if (out.length >= count) break;
    if (taken.has(i)) continue;
    if (!filterFn(glPositions[i])) continue;
    out.push(i);
    taken.add(i);
  }
  return new Set(out);
}

const collateralGapIndices = sample(p => p.is_secured, 24);
const crmIneligibleIndices = sample(p => p.is_secured, 14);
// FX / maturity breaks only matter on positions with non-zero RW; otherwise RWA = notional × 0% = 0.
// Real recon engines drop such nil-impact breaks below a materiality threshold.
const MATERIALITY_GBP = 100_000;
const fxMismatchIndices = sample(p => p.currency !== 'GBP' && p.risk_weight_pct >= 20, 18);
const maturityMismatchIndices = sample(p => p.risk_weight_pct >= 20, 14);
const misclassificationIndices = sample(() => true, 12);
const leiMappingIndices = sample(p => ['Banking', 'Corporate', 'Telecom', 'Energy', 'Pharma'].includes(p.sector), 10);

// ---------- Phase 3: apply breaks, mutate risk positions ----------
const breaks = [];
let breakId = 1;

function daysBetween(a, b) {
  return Math.round((new Date(b) - new Date(a)) / (1000 * 60 * 60 * 24));
}

function slaForSeverity(sev) {
  return sev === 'Critical' ? 1 : sev === 'High' ? 2 : 5;
}

function makeAuditTrail(detectedDate, status) {
  const trail = [
    { ts: `${detectedDate} 02:14`, actor: 'System (recon-batch)', action: 'Break detected by overnight reconciliation' },
    { ts: `${detectedDate} 08:30`, actor: 'Controllers Team', action: 'Triaged and severity assigned' },
  ];
  if (status === 'Under Investigation' || status === 'Escalated' || status === 'Resolved') {
    trail.push({ ts: `${detectedDate} 11:05`, actor: pick(assignees), action: 'Assigned for investigation' });
  }
  if (status === 'Escalated') {
    trail.push({ ts: `${detectedDate} 15:40`, actor: 'Head of Controllers', action: 'Escalated — critical RWA impact' });
  }
  if (status === 'Resolved') {
    trail.push({ ts: `${detectedDate} 16:22`, actor: pick(assignees), action: 'Root cause confirmed; correction applied in source system' });
    trail.push({ ts: `${detectedDate} 23:58`, actor: 'System (recon-batch)', action: 'Resolution verified — break cleared on next run' });
  }
  return trail;
}

function enrichBreak(brk) {
  const sla = slaForSeverity(brk.severity);
  const days = Math.max(0, daysBetween(brk.detected_date, AS_OF_DATE));
  return {
    ...brk,
    assignee: brk.status === 'Open' ? null : pick(assignees),
    sla_days: sla,
    days_outstanding: days,
    sla_breached: brk.status !== 'Resolved' && days > sla,
    audit_trail: makeAuditTrail(brk.detected_date, brk.status),
  };
}

function copyIdentity(p) {
  return {
    asset_id: p.asset_id, counterparty: p.counterparty, lei: p.lei,
    sector: p.sector, country: p.country, booking_entity: p.booking_entity,
    book: p.book, currency: p.currency, asset_type: p.asset_type,
    notional_gbp: p.notional_gbp,
  };
}

for (let i = 0; i < N_ASSETS; i++) {
  const gl = glPositions[i];
  const risk = riskPositions[i];

  // --- COLLATERAL GAP ---
  if (collateralGapIndices.has(i)) {
    risk.collateral_id = null;
    risk.collateral_value_gbp = 0;
    risk.is_secured = false;
    const oldRW = gl.risk_weight_pct;
    if (gl.risk_category === 'Secured Mortgage') { risk.risk_category = 'Corporate'; risk.risk_weight_pct = 100; }
    else risk.risk_weight_pct = 100;
    risk.rwa_amount = roundTo(risk.notional_gbp * (risk.risk_weight_pct / 100), 0);
    const rwaCorrect = roundTo(gl.notional_gbp * (oldRW / 100), 0);
    const rwaCurrent = risk.rwa_amount;
    const detected = randomDate(2026, 2026);
    const excess = rwaCurrent - rwaCorrect;
    const severity = excess > 50_000_000 ? 'Critical' : excess > 20_000_000 ? 'High' : 'Medium';
    breaks.push(enrichBreak({
      break_id: `BRK-${String(breakId++).padStart(3, '0')}`,
      ...copyIdentity(gl),
      break_type: 'COLLATERAL_GAP',
      description: `Missing collateral ${gl.collateral_id} in risk system. GL shows secured loan (${gl.risk_category}, ${oldRW}% RW) but risk system has no collateral record, applying ${risk.risk_weight_pct}% RW.`,
      gl_value: `Secured: ${gl.collateral_id} (${formatGBP(gl.collateral_value_gbp)})`,
      risk_value: 'No collateral record',
      gl_risk_category: gl.risk_category, risk_risk_category: risk.risk_category,
      gl_risk_weight: oldRW, risk_risk_weight: risk.risk_weight_pct,
      rwa_current: rwaCurrent, rwa_correct: rwaCorrect, rwa_excess: excess,
      status: pick(['Open', 'Open', 'Open', 'Under Investigation', 'Escalated']),
      resolution_path: 'Link collateral record from GL to risk system. Verify collateral valuation and eligibility under CRR Article 197.',
      detected_date: detected, severity,
    }));
  }

  // --- FX MISMATCH ---
  if (fxMismatchIndices.has(i)) {
    const dateDrift = randInt(1, 5);
    risk.fx_rate_date = '2026-04-' + String(10 - dateDrift).padStart(2, '0');
    const drift = randBetween(-0.05, 0.05);
    risk.fx_rate = roundTo(gl.fx_rate * (1 + drift), 6);
    risk.notional_gbp = roundTo(gl.notional_local * risk.fx_rate, 0);
    risk.rwa_amount = roundTo(risk.notional_gbp * (risk.risk_weight_pct / 100), 0);
    const rwaCurrent = risk.rwa_amount;
    const rwaCorrect = roundTo(gl.notional_gbp * (gl.risk_weight_pct / 100), 0);
    const detected = randomDate(2026, 2026);
    const excess = Math.abs(rwaCurrent - rwaCorrect);
    const severity = excess > 10_000_000 ? 'High' : 'Medium';
    if (excess >= MATERIALITY_GBP) breaks.push(enrichBreak({
      break_id: `BRK-${String(breakId++).padStart(3, '0')}`,
      ...copyIdentity(gl),
      break_type: 'FX_MISMATCH',
      description: `FX rate mismatch for ${gl.currency}/GBP. GL uses rate ${gl.fx_rate} (${gl.fx_rate_date}) but risk system uses ${risk.fx_rate} (${risk.fx_rate_date}). Exposure differs by ${formatGBP(Math.abs(risk.notional_gbp - gl.notional_gbp))}.`,
      gl_value: `${gl.fx_rate} (${gl.fx_rate_date})`,
      risk_value: `${risk.fx_rate} (${risk.fx_rate_date})`,
      gl_risk_category: gl.risk_category, risk_risk_category: risk.risk_category,
      gl_risk_weight: gl.risk_weight_pct, risk_risk_weight: risk.risk_weight_pct,
      gl_notional_gbp: gl.notional_gbp, risk_notional_gbp: risk.notional_gbp,
      rwa_current: rwaCurrent, rwa_correct: rwaCorrect, rwa_excess: excess,
      status: pick(['Open', 'Open', 'Under Investigation']),
      resolution_path: 'Standardise FX rate source to ECB daily fixing. Align valuation date to T+0 COB across both systems.',
      detected_date: detected, severity,
    }));
  }

  // --- MISCLASSIFICATION ---
  if (misclassificationIndices.has(i)) {
    const originalCategory = gl.risk_category;
    const originalRW = gl.risk_weight_pct;
    if (originalCategory === 'Sovereign') { risk.risk_category = 'Corporate'; risk.risk_weight_pct = 100; }
    else if (originalCategory === 'Bank') { risk.risk_category = 'Corporate'; risk.risk_weight_pct = 100; }
    else if (originalCategory === 'Secured Mortgage') { risk.risk_category = 'Corporate'; risk.risk_weight_pct = 100; }
    else { risk.risk_category = 'Past Due'; risk.risk_weight_pct = 150; }
    risk.rwa_amount = roundTo(risk.notional_gbp * (risk.risk_weight_pct / 100), 0);
    const rwaCorrect = roundTo(gl.notional_gbp * (originalRW / 100), 0);
    const rwaCurrent = risk.rwa_amount;
    const excess = rwaCurrent - rwaCorrect;
    const detected = randomDate(2026, 2026);
    const severity = excess > 80_000_000 ? 'Critical' : excess > 30_000_000 ? 'High' : 'Medium';
    breaks.push(enrichBreak({
      break_id: `BRK-${String(breakId++).padStart(3, '0')}`,
      ...copyIdentity(gl),
      break_type: 'MISCLASSIFICATION',
      description: `Asset classified as "${risk.risk_category}" in risk system but GL shows "${originalCategory}". Risk weight: ${risk.risk_weight_pct}% applied instead of correct ${originalRW}%.`,
      gl_value: `${originalCategory} (${originalRW}% RW)`,
      risk_value: `${risk.risk_category} (${risk.risk_weight_pct}% RW)`,
      gl_risk_category: originalCategory, risk_risk_category: risk.risk_category,
      gl_risk_weight: originalRW, risk_risk_weight: risk.risk_weight_pct,
      rwa_current: rwaCurrent, rwa_correct: rwaCorrect, rwa_excess: excess,
      status: pick(['Open', 'Open', 'Under Investigation', 'Escalated']),
      resolution_path: `Reclassify asset to "${originalCategory}" in risk system. Update counterparty master data and verify against CRR Article 112 exposure class definitions.`,
      detected_date: detected, severity,
    }));
  }

  // --- CRM INELIGIBLE ---
  if (crmIneligibleIndices.has(i)) {
    const reasons = [
      { kind: 'CURRENCY_MISMATCH', hl: 25, txt: `Collateral denominated in USD but exposure in ${gl.currency}. No 8% FX haircut applied in risk system per CRR Art 224.` },
      { kind: 'MATURITY_MISMATCH', hl: 30, txt: `Collateral matures before exposure (residual ${roundTo(gl.maturity_years * 0.6, 1)}y vs exposure ${gl.maturity_years}y). Maturity-adjustment factor not applied.` },
      { kind: 'CONCENTRATION',    hl: 20, txt: `Single-issuer concentration exceeds 15% cap for equity collateral under CRR Art 207(4).` },
      { kind: 'VOLATILITY',       hl: 35, txt: `Equity collateral outside main index — 25% haircut required per CRR Art 224(1) not applied.` },
    ];
    const reason = pick(reasons);
    const correctCollateral = roundTo(gl.collateral_value_gbp * (1 - reason.hl / 100), 0);
    const exposureAfterCRMCorrect = Math.max(0, gl.notional_gbp - correctCollateral);
    const exposureAfterCRMCurrent = Math.max(0, gl.notional_gbp - gl.collateral_value_gbp);
    const rwaCorrect = roundTo(exposureAfterCRMCorrect * (gl.risk_weight_pct / 100) + (gl.notional_gbp - exposureAfterCRMCorrect) * 0.35, 0);
    const rwaCurrent = roundTo(exposureAfterCRMCurrent * (gl.risk_weight_pct / 100) + (gl.notional_gbp - exposureAfterCRMCurrent) * 0.35, 0);
    const excess = Math.abs(rwaCorrect - rwaCurrent);
    const detected = randomDate(2026, 2026);
    const severity = excess > 30_000_000 ? 'Critical' : excess > 12_000_000 ? 'High' : 'Medium';
    breaks.push(enrichBreak({
      break_id: `BRK-${String(breakId++).padStart(3, '0')}`,
      ...copyIdentity(gl),
      break_type: 'CRM_INELIGIBLE',
      description: `Credit-risk-mitigation eligibility fail: ${reason.txt} Risk system credits full collateral value; correct treatment requires ${reason.hl}% haircut.`,
      gl_value: `CRM haircut: ${reason.hl}% applied`,
      risk_value: `CRM haircut: 0% applied`,
      gl_risk_category: gl.risk_category, risk_risk_category: risk.risk_category,
      gl_risk_weight: gl.risk_weight_pct, risk_risk_weight: risk.risk_weight_pct,
      rwa_current: Math.max(rwaCorrect, rwaCurrent),
      rwa_correct: Math.min(rwaCorrect, rwaCurrent),
      rwa_excess: excess,
      status: pick(['Open', 'Under Investigation', 'Under Investigation', 'Escalated']),
      resolution_path: `Apply ${reason.hl}% haircut per CRR Art 224/207. Update CRM eligibility engine rules and reconcile collateral master data with Collateral Management System.`,
      detected_date: detected, severity,
      crm_reason: reason.kind,
    }));
  }

  // --- MATURITY MISMATCH ---
  if (maturityMismatchIndices.has(i)) {
    const diff = randBetween(-1.5, 2.0);
    const newMaturity = Math.max(0.25, roundTo(gl.maturity_years + diff, 1));
    risk.maturity_years = newMaturity;
    const mFactorGL = Math.min(5, Math.max(1, gl.maturity_years));
    const mFactorRisk = Math.min(5, Math.max(1, newMaturity));
    const rwaCorrect = roundTo(gl.notional_gbp * (gl.risk_weight_pct / 100) * mFactorGL / 2.5, 0);
    const rwaCurrent = roundTo(gl.notional_gbp * (gl.risk_weight_pct / 100) * mFactorRisk / 2.5, 0);
    const excess = Math.abs(rwaCurrent - rwaCorrect);
    const detected = randomDate(2026, 2026);
    const severity = excess > 25_000_000 ? 'Critical' : excess > 8_000_000 ? 'High' : 'Medium';
    if (excess >= MATERIALITY_GBP) breaks.push(enrichBreak({
      break_id: `BRK-${String(breakId++).padStart(3, '0')}`,
      ...copyIdentity(gl),
      break_type: 'MATURITY_MISMATCH',
      description: `Residual maturity mismatch: GL shows ${gl.maturity_years}y, risk system shows ${newMaturity}y. IRB maturity adjustment (M-factor ${mFactorGL.toFixed(2)} vs ${mFactorRisk.toFixed(2)}) produces divergent RWA.`,
      gl_value: `${gl.maturity_years}y (M=${mFactorGL.toFixed(2)})`,
      risk_value: `${newMaturity}y (M=${mFactorRisk.toFixed(2)})`,
      gl_risk_category: gl.risk_category, risk_risk_category: risk.risk_category,
      gl_risk_weight: gl.risk_weight_pct, risk_risk_weight: risk.risk_weight_pct,
      rwa_current: Math.max(rwaCorrect, rwaCurrent),
      rwa_correct: Math.min(rwaCorrect, rwaCurrent),
      rwa_excess: excess,
      status: pick(['Open', 'Open', 'Under Investigation']),
      resolution_path: 'Align residual maturity source of truth. Typically GL is correct (amortisation schedule); rebuild risk system feed from facility master data with prepayment assumptions.',
      detected_date: detected, severity,
    }));
  }

  // --- LEI MAPPING GAP ---
  if (leiMappingIndices.has(i)) {
    const aliasLei = gl.lei.slice(0, -2) + String(randInt(10, 99));
    risk.lei = aliasLei;
    const aggregatedExposure = roundTo(gl.notional_gbp * randBetween(1.1, 2.2), 0);
    const limit25 = roundTo(41_200_000_000 * 0.25, 0);
    const excess = Math.max(0, aggregatedExposure - limit25) > 0
      ? roundTo((aggregatedExposure - limit25) * 1.0, 0)
      : roundTo(gl.notional_gbp * 0.15, 0);
    const detected = randomDate(2026, 2026);
    const severity = excess > 50_000_000 ? 'Critical' : excess > 15_000_000 ? 'High' : 'Medium';
    breaks.push(enrichBreak({
      break_id: `BRK-${String(breakId++).padStart(3, '0')}`,
      ...copyIdentity(gl),
      break_type: 'LEI_MAPPING_GAP',
      description: `${gl.counterparty} appears under LEI ${gl.lei} in GL but LEI ${aliasLei} in risk system. Exposures not aggregated for CRR Article 395 large-exposure reporting; risk of breaching 25% CET1 single-obligor limit.`,
      gl_value: `LEI: ${gl.lei}`,
      risk_value: `LEI: ${aliasLei}`,
      gl_risk_category: gl.risk_category, risk_risk_category: risk.risk_category,
      gl_risk_weight: gl.risk_weight_pct, risk_risk_weight: risk.risk_weight_pct,
      rwa_current: roundTo(gl.notional_gbp * (gl.risk_weight_pct / 100), 0) + excess,
      rwa_correct: roundTo(gl.notional_gbp * (gl.risk_weight_pct / 100), 0),
      rwa_excess: excess,
      status: pick(['Open', 'Escalated', 'Escalated']),
      resolution_path: 'Map both counterparty IDs to authoritative LEI. Rebuild large-exposure aggregation view; file CRR Art 395 variance note with PRA if limit breach exceeds 10%.',
      detected_date: detected, severity,
      aggregated_exposure_gbp: aggregatedExposure,
    }));
  }
}

// ---------- Capital baseline ----------
const capital = {
  cet1_capital_gbp: 41_200_000_000,
  rwa_baseline_clean_gbp: 284_000_000_000,
  total_exposure_gbp: 720_000_000_000,
  cet1_target_ratio: 0.145,
  cet1_regulatory_minimum: 0.11,
};

// ---------- Trend data ----------
const totalRWAExcess = breaks.reduce((s, b) => s + b.rwa_excess, 0);

const breakTrend = [
  { month: 'Nov 2025', collateral: 24, fx: 18, misclass: 14, crm: 15, maturity: 11, lei: 7, total_rwa_excess: 3_100_000_000 },
  { month: 'Dec 2025', collateral: 22, fx: 16, misclass: 13, crm: 14, maturity: 11, lei: 7, total_rwa_excess: 2_780_000_000 },
  { month: 'Jan 2026', collateral: 22, fx: 16, misclass: 12, crm: 13, maturity: 10, lei: 7, total_rwa_excess: 2_550_000_000 },
  { month: 'Feb 2026', collateral: 21, fx: 15, misclass: 11, crm: 13, maturity: 10, lei: 7, total_rwa_excess: 2_320_000_000 },
  { month: 'Mar 2026', collateral: 20, fx: 15, misclass: 11, crm: 13, maturity: 10, lei: 8, total_rwa_excess: 2_100_000_000 },
  {
    month: 'Apr 2026',
    collateral: breaks.filter(b => b.break_type === 'COLLATERAL_GAP').length,
    fx: breaks.filter(b => b.break_type === 'FX_MISMATCH').length,
    misclass: breaks.filter(b => b.break_type === 'MISCLASSIFICATION').length,
    crm: breaks.filter(b => b.break_type === 'CRM_INELIGIBLE').length,
    maturity: breaks.filter(b => b.break_type === 'MATURITY_MISMATCH').length,
    lei: breaks.filter(b => b.break_type === 'LEI_MAPPING_GAP').length,
    total_rwa_excess: totalRWAExcess,
  },
];

// Muted, institutional palette — a coordinated navy-family set (low saturation,
// legible on white) rather than a bright rainbow.
const BREAK_TYPE_META = {
  // Chart mark colors — validated categorical palette for a dark surface
  // (dataviz skill slots 1-6: blue, orange, aqua, yellow, magenta, green;
  //  all >=3:1 on dark, worst adjacent CVD ΔE 8.4). Badge TEXT is lifted
  //  separately in styles.css so it stays readable as small text.
  COLLATERAL_GAP:    { label: 'Collateral Gap',      color: '#3987e5', short: 'Collateral' },
  FX_MISMATCH:       { label: 'FX Mismatch',         color: '#d95926', short: 'FX' },
  MISCLASSIFICATION: { label: 'Misclassification',   color: '#199e70', short: 'Misclass' },
  CRM_INELIGIBLE:    { label: 'CRM Ineligibility',   color: '#c98500', short: 'CRM' },
  MATURITY_MISMATCH: { label: 'Maturity Mismatch',   color: '#d55181', short: 'Maturity' },
  LEI_MAPPING_GAP:   { label: 'LEI / Large-Exposure',color: '#008300', short: 'LEI' },
};

const riskWeights = {
  'Sovereign-AAA': 0, 'Sovereign-AA': 0, 'Sovereign-A': 20, 'Sovereign-BBB': 50,
  'Bank-AAA': 20, 'Bank-AA': 20, 'Bank-A': 50, 'Bank-BBB': 50,
  'Corporate': 100, 'Retail': 75, 'Secured Mortgage': 35,
  'Commercial RE': 100, 'Past Due': 150
};

export {
  glPositions, riskPositions, breaks, breakTrend,
  formatGBP, riskWeights, capital, BREAK_TYPE_META,
  AS_OF_DATE, assignees, bookingEntities,
};
