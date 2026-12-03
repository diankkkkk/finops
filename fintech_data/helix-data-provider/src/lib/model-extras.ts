/**
 * Use Cases / Benefits / Features copy for each Helix model (Analytics
 * Models + Enrichment Services). Surfaced in the Key Information panel
 * on /models/[id].
 *
 * Kept separate from MODELS in models.ts for the same reason as
 * PRODUCT_EXTRAS — the data model file holds schema-shaped facts; this
 * file holds marketing copy that iterates faster.
 */

export type ModelExtras = {
  useCases: string[];
  benefits: string[];
  features: string[];
};

export const MODEL_EXTRAS: Record<string, ModelExtras> = {
  /* ── Enrichment Services (REST API, lookup pattern) ─────────────── */
  "portfolio-enrichment": {
    useCases: [
      "Append GICS sector, ESG, climate, and factor reference columns to your holdings table.",
      "Pre-trade compliance screens against ESG and climate exclusion lists.",
      "Portfolio-level carbon footprint and intensity computation.",
      "Risk-decomposition pipelines requiring uniform reference data.",
    ],
    benefits: [
      "One-call lookup — send tickers + weights, receive enriched rows.",
      "Privacy-enhancing: portfolio composition never leaves the private compute environment.",
      "Eliminates the per-vendor reference-data integration project.",
      "Per-invocation audit log captures inputs, outputs, latency, and billing.",
    ],
    features: [
      "Input: ticker + weight list (JSON array).",
      "Output: appended reference columns (GICS, ESG, climate, factor).",
      "Run via the private execution environment; no portfolio data sits in a JSON request body.",
      "Open sharing protocol input (Delta Sharing / Iceberg REST) or secure SFTP upload.",
      "Output rows land in subscriber Unity Catalog with per-call audit trail.",
    ],
  },
  "issuer-reference": {
    useCases: [
      "Resolve issuer entities across SEC CIK, LEI, ticker, and Helix issuer IDs.",
      "Cross-reference parent/subsidiary structures for risk aggregation.",
      "Map third-party identifiers in legacy systems to a canonical issuer key.",
      "AI agent grounding for issuer-level questions.",
    ],
    benefits: [
      "Synchronous REST API — millisecond response, suitable for inline pipeline calls.",
      "No clean-room contract overhead — provision an API key and go.",
      "Covers issuer-level identifiers across the major standards bodies.",
      "Inherits Helix issuer-coverage updates automatically.",
    ],
    features: [
      "REST POST endpoint, JSON request/response.",
      "Bearer-token API key with per-key scope restrictions.",
      "Rate limits: 100 rps (Standard) / 1,000 rps (Enterprise).",
      "p95 latency under 250ms.",
      "13-month audit-log retention.",
    ],
  },
  "identifier-resolution": {
    useCases: [
      "Normalize a mixed bag of tickers, ISINs, CUSIPs, FIGIs, and SEDOLs to a single canonical ID.",
      "ETL preprocessing for ingestion from multiple upstream vendors.",
      "De-duplicating watchlists assembled across desks.",
      "Reconciling identifiers between OMS, accounting, and risk systems.",
    ],
    benefits: [
      "Single API surface for every identifier type — no per-standard adapter code.",
      "Returns all known identifiers per resolved entity, not just the lookup target.",
      "Public-identifier safe — no sensitive subscriber data crosses the boundary.",
      "Stable Helix entity ID for cross-call joins.",
    ],
    features: [
      "REST POST endpoint, JSON request/response.",
      "Supported inputs: Ticker, ISIN, CUSIP, SEDOL, FIGI, OpenFIGI, LEI, CIK.",
      "Output: canonical Helix entity ID + all known identifiers + active/historical flag.",
      "Sub-100ms p95 latency.",
      "Daily refresh on identifier change events.",
    ],
  },
  "index-membership": {
    useCases: [
      "Daily index reconstitution for benchmark-replicating funds.",
      "Backtest-time historical membership lookup (\"was AAPL in the S&P 500 on 2018-06-30?\").",
      "Constituent-weight alignment for performance attribution.",
      "Index-event signal generation around add/delete dates.",
    ],
    benefits: [
      "Point-in-time membership without scanning back-history yourself.",
      "REST API — wire into reconstitution jobs directly.",
      "Covers major US indices out of the box; additional indices on request.",
      "No clean-room overhead.",
    ],
    features: [
      "Indexed by (index_id, as_of_date) for fast point-in-time queries.",
      "Returns constituent set with effective_from / effective_to dates.",
      "Membership weight where the index publishes one.",
      "Supports S&P 500, NASDAQ-100, Russell 2000/3000.",
      "Daily refresh.",
    ],
  },

  /* ── Analytics Models (Privacy-Enhancing / Clean Room) ──────────── */
  "climate-var": {
    useCases: [
      "NGFS-aligned climate stress testing across portfolios.",
      "Climate risk disclosure (TCFD, ISSB) inputs and supporting documentation.",
      "Transition-risk capital planning under Net Zero / Disorderly / Hot House scenarios.",
      "Physical risk exposure scoring at the issuer and sector level.",
    ],
    benefits: [
      "Run against your real portfolio without exposing holdings — clean-room boundary.",
      "Methodology calibrated against NGFS scenario paths (no in-house climate team required).",
      "Annual NGFS pathway refresh + quarterly model calibration.",
      "Audit-grade per-run trail for regulator-facing disclosures.",
    ],
    features: [
      "Inputs: portfolio (ticker × weight × notional).",
      "Outputs: temperature-rise impact per issuer + portfolio aggregate.",
      "Scenarios: Net Zero, Delayed Transition, Hot House (NGFS-aligned).",
      "Physical + Transition risk decomposition.",
      "Quarterly recalibration, annual NGFS pathway refresh.",
    ],
  },
  "factor-risk-model": {
    useCases: [
      "Factor decomposition of portfolio return and risk.",
      "Style-tilt monitoring (Value, Momentum, Quality, Low Vol, Size).",
      "Risk-budgeting against target factor exposures.",
      "Performance attribution across style + sector + idiosyncratic.",
    ],
    benefits: [
      "Multi-factor model with sector + style decomposition out of the box.",
      "Clean-room execution — your holdings never sit on Helix infrastructure.",
      "Same methodology as Helix internal research — apples-to-apples with our published views.",
      "Daily refresh on factor returns; monthly model calibration.",
    ],
    features: [
      "Inputs: portfolio holdings (ticker × weight).",
      "Outputs: factor exposures, factor returns, attributed P&L, specific risk.",
      "Style factors: Value, Momentum, Quality, Low Vol, Size, Growth.",
      "Sector factors mapped to GICS classification.",
      "Monthly recalibration, daily factor return refresh.",
    ],
  },
  "esg-forward-score": {
    useCases: [
      "Forward-looking ESG views in addition to backward-looking ratings.",
      "Engagement and screening workflows targeting issuers on improving trajectories.",
      "Climate transition leaders/laggards identification.",
      "ESG-momentum factor construction.",
    ],
    benefits: [
      "Forward-looking — supplements published ESG ratings with projected trajectories.",
      "Issuer-level scores in a privacy-preserving clean-room flow.",
      "Methodology aligned to ISSB and SFDR disclosure frameworks.",
      "Per-component (Environmental / Social / Governance) breakdown.",
    ],
    features: [
      "Inputs: portfolio holdings (ticker × weight).",
      "Outputs: forward ESG score per issuer + portfolio aggregate.",
      "E / S / G component decomposition.",
      "Sector-adjusted scoring (within-sector quartile).",
      "Quarterly refresh tied to disclosure cycles.",
    ],
  },
};

export function getModelExtras(id: string): ModelExtras | undefined {
  return MODEL_EXTRAS[id];
}
