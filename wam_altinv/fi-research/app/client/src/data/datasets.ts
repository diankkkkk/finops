// Governed dataset catalog backing the Alternative Signal Engine.
//
// Every entry is a REAL Unity Catalog table in
// `state_street_demo_catalog.fi_demo` — the full Bronze → Silver → Gold lineage
// that produces the NLP signals, the factor-model lift, and the alt-data
// forward-risk flags shown on this page. The "Datasets" tab renders these as a
// governed catalog (transparency into the data behind the engine); the detail
// view pulls the LIVE schema + sample rows + exact row count from the warehouse
// via /api/datasets/:id/preview.
//
// `rows` here is a cached count for fast card render; the detail view shows the
// live exact count. Counts captured 2026-06-12 against the demo warehouse.

const CATALOG = 'state_street_demo_catalog';
const SCHEMA = 'fi_demo';

export type Layer = 'Feeds' | 'Bronze' | 'Silver' | 'Gold';

// How the detail view's "Sample" should render. 'table' = the generic row grid;
// the rest get a native, format-aware viewer (see datasetViewers.tsx). The point:
// Databricks ingests and governs ALL of it — structured or not.
export type DatasetKind = 'table' | 'timeseries' | 'social' | 'news' | 'documents' | 'json' | 'geo';

export interface DatasetAccess {
  genie: boolean;
  mcp: boolean;
  rest: boolean;
}

export interface Dataset {
  id: string; // url-safe slug + server whitelist key
  table: string; // bare table name within fi_demo
  name: string; // friendly display name
  layer: Layer;
  source: string; // upstream system / producer
  summary: string; // one-line, used on the card
  description: string; // fuller paragraph, used in the detail header
  tags: string[];
  access: DatasetAccess;
  rows: number; // cached row count for the card
  synced: string; // editorial freshness label
  health: 'Healthy';
  useCases: string[];
  benefits: string[];
  features: string[];
  /** Native render kind for the Sample tab. Defaults to 'table' when omitted. */
  kind?: DatasetKind;
  /** Maps logical viewer roles (author, text, date, value, headline, payload, …)
   *  to actual column names so the format-aware viewers stay data-driven. */
  fields?: Record<string, string>;
}

/** Fully-qualified table name for a dataset. */
export function fqtn(d: Dataset): string {
  return `${CATALOG}.${SCHEMA}.${d.table}`;
}

const A_GENIE_REST: DatasetAccess = { genie: true, mcp: false, rest: true };
const A_ALL: DatasetAccess = { genie: true, mcp: true, rest: true };

export const DATASETS: Dataset[] = [
  // ── Bronze — raw landed source documents ─────────────────────────────────
  {
    id: 'bronze-documents',
    table: 'bronze_documents',
    name: 'Source Documents',
    layer: 'Bronze',
    source: 'SEC EDGAR · FOMC',
    summary:
      'Raw SEC EDGAR filings (8-K, 10-K) and FOMC minutes for 28 issuers across 4 FI sectors — the unstructured corpus the NLP signals are extracted from.',
    description:
      'Landed, untransformed source documents: real SEC EDGAR 8-K and 10-K filings plus FOMC minutes, one row per document with full text, filing metadata, issuer ticker, CIK, and filing date. This is the unstructured input the Alternative Signal Engine reads — nothing here is derived.',
    tags: ['SEC EDGAR', '8-K / 10-K', 'FOMC', 'Unstructured'],
    access: A_GENIE_REST,
    rows: 163,
    synced: '9h ago',
    health: 'Healthy',
    kind: 'documents',
    fields: { doc_type: 'doc_type', title: 'title', issuer: 'ticker', date: 'filed_date', url: 'source_url' },
    useCases: [
      'Trace any extracted signal back to its source filing (full auditability).',
      'Ground an AI agent on primary-source disclosure text.',
      'Re-run NLP extraction with a new prompt or model over the same corpus.',
    ],
    benefits: [
      'Primary-source documents — no third-party summarization in the loop.',
      'Every downstream signal links to a document_id here for explainability.',
      'Open Delta format — query in SQL, Genie, or pull via REST.',
    ],
    features: [
      'Full filing text retained per document.',
      'Issuer ticker + SEC CIK on every row for clean joins.',
      'Filing type and filing date for point-in-time reconstruction.',
    ],
  },

  // ── Silver — cleansed + NLP-engineered ───────────────────────────────────
  {
    id: 'silver-extracted-sentiment',
    table: 'silver_extracted_sentiment',
    name: 'Extracted Sentiment',
    layer: 'Silver',
    source: 'Foundation Model APIs',
    summary:
      'LLM-extracted sentiment, tone, and forward-looking risk per document — structured output from the Foundation Model API over the source corpus.',
    description:
      'Structured sentiment extracted from each source document by a Databricks Foundation Model API call: management tone, credit-relevant sentiment polarity, and forward-looking risk language, scored and normalized. One row per analyzed document, joined back to bronze_documents.',
    tags: ['NLP', 'FMAPI', 'Sentiment', 'Tone'],
    access: A_GENIE_REST,
    rows: 31,
    synced: '9h ago',
    health: 'Healthy',
    useCases: [
      'Feed management-tone scores into the factor model.',
      'Surface issuers whose disclosure tone is deteriorating.',
      'Compare model-extracted tone against realized spread moves.',
    ],
    benefits: [
      'Turns free text into model-ready numeric features.',
      'Reproducible — extraction prompt + model version are tracked.',
      'Joins to source documents for instant drill-back.',
    ],
    features: [
      'Per-document sentiment polarity and tone scores.',
      'Forward-looking risk language flagged separately.',
      'Foundation Model API used for extraction (no external NLP vendor).',
    ],
  },
  {
    id: 'silver-categorized-events',
    table: 'silver_categorized_events',
    name: 'Categorized Credit Events',
    layer: 'Silver',
    source: 'Foundation Model APIs',
    summary:
      'Disclosure events classified into a credit-relevant taxonomy (covenant, liquidity, litigation, guidance) with severity, one row per event.',
    description:
      'Each material disclosure is classified into a credit-relevant event taxonomy — covenant changes, liquidity events, litigation, guidance revisions — with a severity score. Built from the source corpus so the engine can weight signals by event type.',
    tags: ['Events', 'Taxonomy', 'Classification', 'Severity'],
    access: A_GENIE_REST,
    rows: 31,
    synced: '9h ago',
    health: 'Healthy',
    useCases: [
      'Filter signals to covenant- or liquidity-relevant events only.',
      'Build event-driven alerting on high-severity disclosures.',
      'Attribute spread moves to specific event categories.',
    ],
    benefits: [
      'Consistent credit-event taxonomy across all issuers.',
      'Severity scoring lets the model down-weight noise.',
      'Categorization is explainable and links to the source filing.',
    ],
    features: [
      'Credit-relevant event categories on every row.',
      'Severity score per event.',
      'Issuer + date for time-series construction.',
    ],
  },
  {
    id: 'silver-cross-source-agreement',
    table: 'silver_cross_source_agreement',
    name: 'Cross-Source Agreement',
    layer: 'Silver',
    source: 'Engineered',
    summary:
      'Daily corroboration metric measuring how strongly multiple sources agree on an issuer’s direction — a signal-quality / conviction filter.',
    description:
      'A daily, per-issuer corroboration score: how strongly independent sources (filings, FOMC context, market data) agree on the direction of credit risk. Used to weight the blended signal by conviction and suppress single-source noise.',
    tags: ['Corroboration', 'Signal Quality', 'Conviction', 'Daily'],
    access: A_GENIE_REST,
    rows: 7876,
    synced: '10h ago',
    health: 'Healthy',
    useCases: [
      'Weight the blended signal by cross-source conviction.',
      'Suppress alerts that rest on a single source.',
      'Diagnose why a signal fired (or didn’t).',
    ],
    benefits: [
      'Reduces false positives from isolated data points.',
      'Quantifies conviction instead of a binary flag.',
      'Daily granularity for time-series modeling.',
    ],
    features: [
      'Per-issuer, per-day agreement score.',
      'Designed as a multiplicative confidence weight.',
      'Joins to signal features by issuer + date.',
    ],
  },
  {
    id: 'silver-signal-features-daily',
    table: 'silver_signal_features_daily',
    name: 'Signal Features (Daily)',
    layer: 'Silver',
    source: 'Engineered',
    summary:
      'The daily, per-issuer feature matrix — covenant z-scores, tone, OAS momentum, cross-source agreement — that the factor model consumes.',
    description:
      'The model-ready feature store: one row per issuer per day with the full set of engineered alternative-signal features — covenant z-scores, management-tone scores, OAS momentum, and cross-source agreement — aligned to the trading calendar. This is the direct input to the factor model.',
    tags: ['Features', 'Daily', 'Issuer', 'Model Input'],
    access: A_ALL,
    rows: 39292,
    synced: '10h ago',
    health: 'Healthy',
    useCases: [
      'Train or backtest the factor model.',
      'Inspect the exact features behind any prediction.',
      'Prototype new signals against an established feature panel.',
    ],
    benefits: [
      'Point-in-time correct — no look-ahead leakage.',
      'One tidy panel covering every issuer and day.',
      'Stable schema the model contract depends on.',
    ],
    features: [
      'Covenant z-score, tone, OAS momentum, agreement per row.',
      '~39K issuer-days across the backtest window.',
      'Trading-calendar aligned.',
    ],
  },
  {
    id: 'silver-issuer-spread-daily',
    table: 'silver_issuer_spread_daily',
    name: 'Issuer Credit Spreads (Daily)',
    layer: 'Silver',
    source: 'FRED',
    summary:
      'Daily option-adjusted credit spreads (OAS) per issuer, derived from real FRED series — the ground-truth target the model predicts.',
    description:
      'Daily option-adjusted spread (OAS) per issuer, built from real Federal Reserve (FRED) credit-spread and Treasury series. This is the supervised target the factor model fits against and the realized series the alt-signals are validated to lead.',
    tags: ['FRED', 'OAS', 'Spreads', 'Target'],
    access: A_ALL,
    rows: 39292,
    synced: '10h ago',
    health: 'Healthy',
    useCases: [
      'Supervise the factor model (predict OAS).',
      'Validate that alt-signals lead realized spread moves.',
      'Benchmark issuer credit risk over time.',
    ],
    benefits: [
      'Grounded in real FRED data, not synthetic prices.',
      'Daily OAS aligned to the feature panel for clean joins.',
      'Serves as the objective ground truth for backtests.',
    ],
    features: [
      'Per-issuer daily OAS in basis points.',
      'Sourced from public FRED series.',
      '~39K issuer-days matching the feature store.',
    ],
  },

  // ── Gold — curated, serving-ready ────────────────────────────────────────
  {
    id: 'gold-altdata-signal-daily',
    table: 'gold_altdata_signal_daily',
    name: 'Blended Alt-Data Signal (Daily)',
    layer: 'Gold',
    source: 'Curated',
    summary:
      'The blended, z-scored alternative-data signal per day — the headline series shown leading Boeing’s OAS by ~46 days.',
    description:
      'The serving-ready blended alternative-data signal: a daily z-score combining supplier-credit stress, air-travel demand, and safety sentiment, calibrated to lead issuer spread blowouts. Powers the lead-overlay chart and the live forward-risk flag.',
    tags: ['Alt-Data', 'Blended', 'Z-Score', 'Daily'],
    access: A_ALL,
    rows: 1250,
    synced: '5h ago',
    health: 'Healthy',
    useCases: [
      'Overlay the alt-signal against realized OAS.',
      'Drive the live forward-risk flag.',
      'Quantify lead time ahead of spread events.',
    ],
    benefits: [
      'Single normalized series — directly chartable.',
      'Calibrated lead of ~46 days vs. the spread blowout.',
      'Refreshed daily via Lakeflow.',
    ],
    features: [
      'Daily blended z-score per issuer.',
      'Component sub-signals retained for attribution.',
      'Event markers align to the OAS series.',
    ],
  },
  {
    id: 'gold-experiment-runs',
    table: 'gold_experiment_runs',
    name: 'Experiment Grid',
    layer: 'Gold',
    source: 'MLflow',
    summary:
      'The 72-run backtest parameter sweep — universe × lookback × objective × NLP on/off — with Sharpe, drawdown, turnover, and IR per run.',
    description:
      'Every backtested configuration in the parameter sweep: 72 runs spanning universe, lookback, objective, and NLP-on/off, each with Sharpe, max drawdown, turnover, information ratio, and a recommended flag. Logged from MLflow and surfaced as the Experiment Grid and the Sharpe-vs-turnover frontier.',
    tags: ['MLflow', 'Backtest', 'Parameter Sweep', 'Sharpe'],
    access: A_ALL,
    rows: 72,
    synced: '8h ago',
    health: 'Healthy',
    useCases: [
      'Compare every config on the risk/turnover frontier.',
      'Justify the certified recommendation vs. alternatives.',
      'Filter to NLP-on vs. NLP-off to isolate the signal lift.',
    ],
    benefits: [
      'Full sweep retained — nothing hidden behind a single number.',
      'MLflow-tracked for reproducibility.',
      'Recommended config flagged in-table.',
    ],
    features: [
      '72 runs across 4 sweep dimensions.',
      'Sharpe, max DD, turnover, IR per run.',
      'is_recommended flag for the certified config.',
    ],
  },
  {
    id: 'gold-research-memory',
    table: 'gold_research_memory',
    name: 'Research Memory',
    layer: 'Gold',
    source: 'Curated',
    summary:
      'Queryable prior-experiment history with natural-language summaries and tags — the institutional memory behind the Research Memory sidebar.',
    description:
      'A queryable record of every prior experiment: run id, config, headline metrics, plus a natural-language summary and tags so researchers (and Genie) can ask “show me IG momentum with Sharpe > 0.8.” This is the institutional memory that lets new work start warm.',
    tags: ['Research Memory', 'Genie', 'NL Summary', 'Tags'],
    access: A_ALL,
    rows: 72,
    synced: '8h ago',
    health: 'Healthy',
    useCases: [
      'Natural-language search over prior research.',
      'Start a new experiment from a known-good config.',
      'Avoid re-running work the team has already done.',
    ],
    benefits: [
      'Genie-ready: ask questions in plain English.',
      'Tags + summaries make runs discoverable.',
      'Persists institutional knowledge across cycles.',
    ],
    features: [
      'NL summary + tag array per run.',
      'Headline metrics inlined for ranking.',
      'Backs the Research Memory sidebar and Genie space.',
    ],
  },
  {
    id: 'gold-factor-model-metrics',
    table: 'gold_factor_model_metrics',
    name: 'Factor-Model Metrics',
    layer: 'Gold',
    source: 'MLflow',
    summary:
      'Baseline vs. +AltSig fit metrics (R², RMSE, obs) — the head-to-head that quantifies what the alternative signals add.',
    description:
      'The model-fit scorecard: R², RMSE (bps), and observation count for the baseline factor model versus the model augmented with alternative signals. The single source for the “RMSE drops X%” claim and the with/without comparison.',
    tags: ['Model Fit', 'R²', 'RMSE', 'Baseline vs AltSig'],
    access: A_ALL,
    rows: 2,
    synced: '8h ago',
    health: 'Healthy',
    useCases: [
      'State the incremental value of alt-signals in one number.',
      'Track model fit across retrains.',
      'Support model-risk / validation documentation.',
    ],
    benefits: [
      'Apples-to-apples baseline vs. augmented comparison.',
      'Observation count included for statistical context.',
      'MLflow-sourced and reproducible.',
    ],
    features: [
      'One row per model variant (baseline, altsig).',
      'R², RMSE in bps, and n_obs.',
      'Drives the Model-fit card headline.',
    ],
  },
  {
    id: 'gold-factor-model-predictions-daily',
    table: 'gold_factor_model_predictions_daily',
    name: 'Factor-Model Predictions (Daily)',
    layer: 'Gold',
    source: 'Curated',
    summary:
      'Daily actual vs. predicted OAS (baseline and +AltSig) per issuer — the series behind the factor-model fit chart.',
    description:
      'Daily actual OAS alongside the baseline and +AltSig predictions per issuer. Shows where the augmented model recovers the credit-event move the baseline misses, and is the data behind the factor-model fit time series.',
    tags: ['Predictions', 'Actual vs Predicted', 'OAS', 'Daily'],
    access: A_ALL,
    rows: 39292,
    synced: '6h ago',
    health: 'Healthy',
    useCases: [
      'Visualize actual vs. predicted spreads over time.',
      'Localize where the baseline model breaks down.',
      'Backtest prediction error issuer-by-issuer.',
    ],
    benefits: [
      'Three aligned series (actual, baseline, altsig) per day.',
      'Event-aligned for the Boeing credit-event story.',
      'Full panel, not just summary stats.',
    ],
    features: [
      'Per-issuer daily actual + two prediction series.',
      '~39K rows across the backtest window.',
      'Joins to the metrics table for context.',
    ],
  },
  {
    id: 'gold-factor-model-lift-by-sector',
    table: 'gold_factor_model_lift_by_sector',
    name: 'R² Lift by Sector',
    layer: 'Gold',
    source: 'Curated',
    summary:
      'Where the alt-signal lift concentrates — incremental R² by FI sector, headlined by Industrials (Boeing).',
    description:
      'Incremental R² attributable to alternative signals, broken out by FI sector. Makes clear the lift is not diffuse — it concentrates in Industrials, driven by the Boeing credit-event recovery.',
    tags: ['Attribution', 'Sector', 'R² Lift'],
    access: A_ALL,
    rows: 6,
    synced: '6h ago',
    health: 'Healthy',
    useCases: [
      'Show which sectors the signal actually helps.',
      'Prioritize coverage expansion by lift.',
      'Explain the headline number sector-by-sector.',
    ],
    benefits: [
      'Turns one R² delta into an explainable breakdown.',
      'Pinpoints the Industrials concentration.',
      'Compact, chart-ready rollup.',
    ],
    features: [
      'One row per sector with R² lift.',
      'Drives the diverging-bar chart.',
      'Industrials flagged as the driver.',
    ],
  },
  {
    id: 'gold-altsig-attribution-daily',
    table: 'gold_altsig_attribution_daily',
    name: 'Signal Attribution (Daily)',
    layer: 'Gold',
    source: 'Curated',
    summary:
      'Per-feature daily contribution (bps) of each alt-signal — covenant, tone, momentum, cross-source — behind the attribution waterfall.',
    description:
      'Daily decomposition of the alternative-signal contribution into its drivers — covenant z-score, management tone, OAS momentum, and cross-source agreement — in basis points. Powers the Boeing attribution waterfall and answers “which signal moved the prediction?”',
    tags: ['Attribution', 'bps', 'Per-Feature', 'Explainability'],
    access: A_ALL,
    rows: 39292,
    synced: '6h ago',
    health: 'Healthy',
    useCases: [
      'Explain a prediction feature-by-feature.',
      'Build the cumulative attribution waterfall.',
      'Audit which signals carry the model.',
    ],
    benefits: [
      'Full daily decomposition, not just a final number.',
      'Per-feature bps contributions for explainability.',
      'Aligns to predictions and features by date.',
    ],
    features: [
      'Covenant / tone / momentum / cross-source contributions.',
      'Basis-point units, summable to the total.',
      '~39K rows of daily attribution.',
    ],
  },
  {
    id: 'gold-backtest-equity-curve',
    table: 'gold_backtest_equity_curve',
    name: 'Backtest Equity Curve',
    layer: 'Gold',
    source: 'Curated',
    summary:
      'Cumulative-return curves (index 100) for recommended vs. NLP-only vs. baseline — the headline backtest performance series.',
    description:
      'Weekly cumulative-return index (base 100) for the recommended config, the NLP-only champion, and the baseline, with event markers. The performance series behind the backtest equity-curve chart.',
    tags: ['Backtest', 'Equity Curve', 'Cumulative Return'],
    access: A_ALL,
    rows: 179,
    synced: '8h ago',
    health: 'Healthy',
    useCases: [
      'Show realized backtest performance over time.',
      'Compare recommended vs. champion vs. baseline.',
      'Anchor performance to dated credit events.',
    ],
    benefits: [
      'Three aligned curves on one index.',
      'Event markers tie returns to the narrative.',
      'Weekly granularity, ready to plot.',
    ],
    features: [
      'Index-100 cumulative return per week.',
      'Recommended, NLP-only, and baseline series.',
      'Event-marker-aligned.',
    ],
  },
  {
    id: 'gold-altdata-categories',
    table: 'gold_altdata_categories',
    name: 'Alt-Data Categories',
    layer: 'Gold',
    source: 'Curated',
    summary:
      'The six alternative-data categories tracked for forward risk — name, status, and why each matters — with live vs. illustrative flags.',
    description:
      'The catalog of alternative-data categories the engine watches for forward credit risk: production & supply chain, safety & regulatory, air-travel demand, order book, sentiment & media, and macro/FX — each with a current status, a why-it-matters note, and a live-vs-illustrative flag.',
    tags: ['Alt-Data', 'Taxonomy', 'Forward Risk'],
    access: A_ALL,
    rows: 6,
    synced: '5h ago',
    health: 'Healthy',
    useCases: [
      'Render the alt-data category cards.',
      'Communicate which signals are live vs. illustrative.',
      'Frame the alt-data coverage story.',
    ],
    benefits: [
      'Clear taxonomy of forward-risk categories.',
      'Honest live-vs-illustrative labeling.',
      'Why-it-matters context per category.',
    ],
    features: [
      'Category name, signal name, and status.',
      'is_live flag for production signals.',
      'Why-it-matters narrative per row.',
    ],
  },
  {
    id: 'gold-altdata-ablation',
    table: 'gold_altdata_ablation',
    name: 'Alt-Data Ablation',
    layer: 'Gold',
    source: 'MLflow',
    summary:
      'Add-on ablation vs. the NLP-only champion — incremental Sharpe, lead time, and event recovery as alt-data signals are layered in.',
    description:
      'An ablation study testing the three live alt-data signals as add-ons to the certified NLP-only champion (exp_001): incremental Sharpe, change in lead time, and share of the credit event recovered. The evidence that the alt-data layer earns its place.',
    tags: ['Ablation', 'Sharpe Lift', 'Lead Time', 'Event Recovery'],
    access: A_ALL,
    rows: 5,
    synced: '8h ago',
    health: 'Healthy',
    useCases: [
      'Prove the marginal value of each alt-data signal.',
      'Show lead-time extension from added signals.',
      'Quantify event-recovery improvement.',
    ],
    benefits: [
      'Controlled add-on test against a fixed champion.',
      'Three outcome metrics per configuration.',
      'Recommended config flagged.',
    ],
    features: [
      'One row per ablation configuration.',
      'Sharpe lift, lead-time days, event-recovery %.',
      'is_recommended flag.',
    ],
  },
  {
    id: 'gold-altdata-forward-flag',
    table: 'gold_altdata_forward_flag',
    name: 'Live Forward-Risk Flag',
    layer: 'Gold',
    source: 'Curated',
    summary:
      'The current forward-risk signal — status, component scores, and a written forward note — refreshed for the live watch window.',
    description:
      'The single-row live forward-risk signal for the current window: overall status, the component scores (supplier credit stress, air-travel demand, safety sentiment), an as-of date, and a written forward note. This is what the “Live forward signal” card reads.',
    tags: ['Forward Risk', 'Live', 'Status', 'Watchlist'],
    access: A_ALL,
    rows: 1,
    synced: '2h ago',
    health: 'Healthy',
    useCases: [
      'Drive the live forward-risk card.',
      'Trigger a watch/escalation when status elevates.',
      'Summarize current risk in one read.',
    ],
    benefits: [
      'Current-state signal in a single row.',
      'Component scores explain the headline status.',
      'Includes a written, analyst-ready forward note.',
    ],
    features: [
      'Status + as-of date.',
      'Supplier stress, air-travel, safety-sentiment scores.',
      'Forward note string for the card.',
    ],
  },

  // ── Alt-Data Feeds — raw external sources (often unstructured) ─────────────
  // The upstream vendor feeds behind the 6 Boeing alt-data categories. Most are
  // NOT tabular — they render in their native shape in the detail view.
  {
    id: 'altfeed-travel-card-spend',
    table: 'altfeed_travel_card_spend',
    name: 'Travel Card Spend',
    layer: 'Feeds',
    source: 'Card-network panel',
    summary:
      'Daily consumer card-spend on air travel, indexed to 100 — a real-time proxy for airline health and forward aircraft demand. Softens into 2026.',
    description:
      'A card-network panel feed: daily aggregated consumer spend on air travel, indexed to a pre-period baseline of 100, with year-over-year growth. Persistent strength supports orders and pricing power; sustained weakness implies deferrals and cancellations down the chain to Boeing.',
    tags: ['Card Spend', 'Demand', 'Daily', 'High-Frequency'],
    access: A_GENIE_REST,
    rows: 1250,
    synced: '3h ago',
    health: 'Healthy',
    kind: 'timeseries',
    fields: { date: 'date_key', value: 'card_spend_index', label: 'region' },
    useCases: [
      'Nowcast airline demand ahead of lagged official traffic stats.',
      'Feed a demand factor into the Boeing order-softness signal.',
      'Cross-check booking and fare feeds for corroboration.',
    ],
    benefits: [
      'High-frequency — days, not quarters, ahead of filings.',
      'Indexed and seasonally legible out of the box.',
      'Lands daily via Lakeflow Connect from the vendor panel.',
    ],
    features: [
      'Daily card-spend index (100 = baseline).',
      'Year-over-year growth per day.',
      'Region + source provenance on every row.',
    ],
  },
  {
    id: 'altfeed-booking-curve',
    table: 'altfeed_booking_curve',
    name: 'Forward Booking Curve',
    layer: 'Feeds',
    source: 'OTA + GDS panel',
    summary:
      'Daily forward-bookings index and load factor for transatlantic routes — capacity intentions that ultimately drive aircraft orders.',
    description:
      'An online-travel-agency and global-distribution-system panel: daily forward net-bookings index (six months out) and load factor for transatlantic routes. Weakening forward bookings precede the capacity decisions that move aircraft orders and deferrals.',
    tags: ['Bookings', 'Load Factor', 'Daily', 'Demand'],
    access: A_GENIE_REST,
    rows: 1250,
    synced: '3h ago',
    health: 'Healthy',
    kind: 'timeseries',
    fields: { date: 'date_key', value: 'fwd_bookings_index', label: 'route_group' },
    useCases: [
      'Read forward demand 6 months ahead of departure.',
      'Pair with card-spend for a demand consensus.',
      'Anticipate fleet-capacity decisions.',
    ],
    benefits: [
      'Forward-looking, not backward-looking traffic.',
      'Load factor + bookings in one feed.',
      'Daily refresh.',
    ],
    features: [
      'Forward net-bookings index (100 = baseline).',
      'Daily load-factor percentage.',
      'Route-group scoped.',
    ],
  },
  {
    id: 'altfeed-web-fares',
    table: 'altfeed_web_fares',
    name: 'Web-Scraped Fares',
    layer: 'Feeds',
    source: 'Metasearch scrape',
    summary:
      'Weekly lowest-fare scrape by route and carrier, tagged with the aircraft type on the route — aggressive discounting and Airbus-heavy assignments are watch signals.',
    description:
      'A metasearch scrape of lowest available fares by origin, destination, and carrier, each row tagged with the aircraft type assigned to the route. Aggressive week-over-week discounting and a tilt toward Airbus equipment are negative read-throughs for Boeing demand and pricing power.',
    tags: ['Fares', 'Web Scrape', 'Carriers', 'Aircraft Mix'],
    access: A_GENIE_REST,
    rows: 14,
    synced: '6h ago',
    health: 'Healthy',
    kind: 'table',
    useCases: [
      'Detect fare wars and capacity dumping early.',
      'Track Boeing vs. Airbus equipment assignment by route.',
      'Corroborate demand softness with pricing.',
    ],
    benefits: [
      'Route-level granularity unavailable in official data.',
      'Aircraft-type tagging ties fares to fleet decisions.',
      'Scraped continuously at scale.',
    ],
    features: [
      'Lowest fare + week-over-week change per route.',
      'Carrier and aircraft type on every row.',
      'Seats scanned for liquidity context.',
    ],
  },
  {
    id: 'altfeed-bills-of-lading',
    table: 'altfeed_bills_of_lading',
    name: 'Customs & Bills of Lading',
    layer: 'Feeds',
    source: 'Customs records',
    summary:
      'Inbound shipments of major Boeing components (fuselages, wings, engines) with a semi-structured VARIANT manifest. Slippage here leads delivery and margin pressure.',
    description:
      'Customs and bill-of-lading records for inbound Boeing components — Spirit fuselages, GKN and Mitsubishi wings, CFM/GE engines — with the full carrier and manifest detail landed in a semi-structured VARIANT payload. Below-plan inflows and rework holds surface here before delivery slippage shows up in filings.',
    tags: ['Customs', 'Supply Chain', 'VARIANT', 'Semi-structured'],
    access: A_ALL,
    rows: 10,
    synced: '5h ago',
    health: 'Healthy',
    kind: 'json',
    fields: { payload: 'payload', title: 'shipper', subtitle: 'consignee', date: 'ingest_ts' },
    useCases: [
      'Detect supplier bottlenecks before delivery slippage.',
      'Query nested manifest fields without pre-defining a schema.',
      'Tie component inflows to the delivery ramp.',
    ],
    benefits: [
      'Schema-on-read — VARIANT handles shifting manifest shapes.',
      'Fully queryable: index into nested fields in plain SQL.',
      'Governed in Unity Catalog like any other table.',
    ],
    features: [
      'One row per shipment with a VARIANT manifest.',
      'Shipper, consignee, HS code, ports as typed columns.',
      'Supply-chain flags (below_plan, rework_hold) in the payload.',
    ],
  },
  {
    id: 'altfeed-job-postings',
    table: 'altfeed_job_postings',
    name: 'Job Postings & Labor Chatter',
    layer: 'Feeds',
    source: 'Job-board scrape',
    summary:
      'Engineering and mechanic postings, recruiter surges, and layoff / strike chatter at Boeing and suppliers — program ramp or stress shows up here first. VARIANT payload.',
    description:
      'A job-board and professional-network scrape: hiring postings, recruiter-activity surges, WARN layoff notices, and strike chatter at Boeing and key suppliers. The structured posting detail lands in a VARIANT payload with a derived ramp/stress signal — an early read on program health.',
    tags: ['Hiring', 'Labor', 'VARIANT', 'Semi-structured'],
    access: A_ALL,
    rows: 10,
    synced: '5h ago',
    health: 'Healthy',
    kind: 'json',
    fields: { payload: 'posting', title: 'company', subtitle: 'location', date: 'captured_date' },
    useCases: [
      'Spot program ramp-up or stress before it is announced.',
      'Flag supplier layoffs and strike risk early.',
      'Track quality-org buildout as a remediation signal.',
    ],
    benefits: [
      'Leading indicator of production intent.',
      'VARIANT absorbs heterogeneous posting formats.',
      'Derived ramp/stress signal per posting.',
    ],
    features: [
      'Company, location, role family as columns.',
      'Title, openings, skills, status in the VARIANT.',
      'Layoff and strike events captured alongside hiring.',
    ],
  },
  {
    id: 'altfeed-facility-activity',
    table: 'altfeed_facility_activity',
    name: 'Facility Activity',
    layer: 'Feeds',
    source: 'Industrial panel',
    summary:
      'Daily railcar arrivals, power draw, and night-light intensity at the Renton 737 line — drops during the 2024 door-plug pause and again into 2026.',
    description:
      'An industrial-activity panel: daily inbound railcar counts, power consumption, and satellite night-light intensity at the Renton 737 final-assembly site. A physical proxy for production tempo that dips during the 2024 door-plug pause and softens again into 2026.',
    tags: ['Industrial', 'Production', 'Daily', 'Geo-proxy'],
    access: A_GENIE_REST,
    rows: 1250,
    synced: '4h ago',
    health: 'Healthy',
    kind: 'timeseries',
    fields: { date: 'date_key', value: 'railcar_count', label: 'facility' },
    useCases: [
      'Nowcast production tempo from physical activity.',
      'Confirm supply-chain slippage with on-site signals.',
      'Detect pauses before official rate disclosures.',
    ],
    benefits: [
      'Hard physical proxy, independent of disclosures.',
      'Three co-moving measures for robustness.',
      'Daily cadence.',
    ],
    features: [
      'Daily railcar arrivals at the site.',
      'Power draw (GWh) and night-light index.',
      'Facility-scoped.',
    ],
  },
  {
    id: 'altfeed-social-safety',
    table: 'altfeed_social_safety',
    name: 'Social & Professional Posts',
    layer: 'Feeds',
    source: 'Social / pro networks',
    summary:
      'Posts from pilots, mechanics, cabin crew, and passengers describing repeated issues — an early qualitative signal ahead of formal incident reports.',
    description:
      'A social and professional-network feed (X, Reddit, PPRuNe, LinkedIn): unstructured posts from pilots, mechanics, cabin crew, and passengers describing recurring issues — cabin-pressurization advisories, quality concerns, the door-plug event. NLP scores each post for sentiment as an early qualitative warning.',
    tags: ['Social', 'NLP', 'Unstructured', 'Safety'],
    access: A_ALL,
    rows: 12,
    synced: '1h ago',
    health: 'Healthy',
    kind: 'social',
    fields: { author: 'author', handle: 'author_handle', role: 'role', platform: 'platform', date: 'posted_at', text: 'text', sentiment: 'sentiment', engagement: 'likes', topic: 'topic' },
    useCases: [
      'Catch recurring safety/quality issues before formal reports.',
      'Gauge frontline sentiment by role and platform.',
      'Corroborate news and regulatory signals from the ground.',
    ],
    benefits: [
      'Earliest qualitative signal in the stack.',
      'Free text made queryable and scorable with NLP.',
      'Role and platform context for credibility weighting.',
    ],
    features: [
      'Post text, author role, and platform per row.',
      'NLP sentiment score and topic tag.',
      'Engagement (likes, reposts) for reach.',
    ],
  },
  {
    id: 'altfeed-airworthiness-directives',
    table: 'altfeed_airworthiness_directives',
    name: 'Airworthiness Directives',
    layer: 'Feeds',
    source: 'FAA / EASA',
    summary:
      'FAA and EASA airworthiness directives and certification notices for Boeing models — new or expanding ADs drive rework cost and delivery-schedule risk.',
    description:
      'A regulatory scrape of FAA and EASA airworthiness directives and certification notices covering Boeing models, including the January 2024 emergency MAX 9 door-plug AD and subsequent certification slips. Expanding ADs and cert delays translate directly into rework cost and delivery-schedule risk.',
    tags: ['Regulatory', 'FAA', 'Certification', 'Documents'],
    access: A_ALL,
    rows: 8,
    synced: '7h ago',
    health: 'Healthy',
    kind: 'documents',
    fields: { doc_type: 'severity', title: 'summary', issuer: 'agency', date: 'issued_date', subtitle: 'model', url: 'url', badge: 'severity' },
    useCases: [
      'Track regulatory burden by model and severity.',
      'Quantify rework/schedule risk from new ADs.',
      'Tie certification slips to delivery forecasts.',
    ],
    benefits: [
      'Authoritative primary-source regulatory text.',
      'Severity-graded for triage.',
      'Covers both FAA and EASA.',
    ],
    features: [
      'AD number, model, agency, severity per row.',
      'Issue date and summary excerpt.',
      'Source URL for drill-back.',
    ],
  },
  {
    id: 'altfeed-route-plans',
    table: 'altfeed_route_plans',
    name: 'Airline Route & Fleet Plans',
    layer: 'Feeds',
    source: 'Web scrape',
    summary:
      'Web-scraped airline fleet-strategy signals — carriers standardizing on Airbus narrowbodies or deferring Boeing orders are negative read-throughs. VARIANT plan payload.',
    description:
      'Web-scraped airline press releases, schedules, and fleet plans mined at scale, with the fleet-strategy detail in a semi-structured VARIANT payload. Carriers standardizing single-aisle on Airbus, deferring MAX deliveries, or scoring Boeing down on delivery certainty are negative read-throughs filling the gap between lagged official order reports.',
    tags: ['Fleet Strategy', 'Orders', 'VARIANT', 'Semi-structured'],
    access: A_ALL,
    rows: 10,
    synced: '5h ago',
    health: 'Healthy',
    kind: 'json',
    fields: { payload: 'plan', title: 'carrier', subtitle: 'region', date: 'captured_date' },
    useCases: [
      'Read fleet intentions ahead of lagged order reports.',
      'Track Boeing-vs-Airbus competitive share by carrier.',
      'Query nested order/deferral detail without a fixed schema.',
    ],
    benefits: [
      'Fills the gap in coarse, lagged official order data.',
      'VARIANT handles varied plan structures.',
      'Derived read-through (positive/negative/mixed) per row.',
    ],
    features: [
      'Carrier and region as columns.',
      'Narrowbody/widebody choice, order intent, deferrals in the VARIANT.',
      'Scraped from PR, schedules, and filings.',
    ],
  },
  {
    id: 'altfeed-lessor-commentary',
    table: 'altfeed_lessor_commentary',
    name: 'Lessor & ECA Commentary',
    layer: 'Feeds',
    source: 'Lessors / ECAs',
    summary:
      'Aircraft-leasing firms and export-credit agencies discussing Boeing residuals, lease rates, and delivery confidence on earnings calls and in filings.',
    description:
      'Commentary from aircraft lessors (AerCap, Avolon, SMBC, ALC, BOC) and export-credit agencies, mined from earnings calls, SEC filings, and conferences. Lease-rate firmness and residual confidence are supportive; concentration concerns and delivery-cadence frustration are negative — a sentiment-scored documentary feed.',
    tags: ['Lessors', 'Residuals', 'Documents', 'Sentiment'],
    access: A_ALL,
    rows: 8,
    synced: '7h ago',
    health: 'Healthy',
    kind: 'documents',
    fields: { doc_type: 'doc_type', title: 'title', issuer: 'source', date: 'published_date', excerpt: 'excerpt', sentiment: 'sentiment' },
    useCases: [
      'Gauge financier confidence in Boeing residual values.',
      'Track lease-rate and delivery-cadence commentary.',
      'Detect concentration-management away from Boeing.',
    ],
    benefits: [
      'The capital side of the order book, mined at scale.',
      'Sentiment-scored for quick triage.',
      'Spans calls, filings, and conferences.',
    ],
    features: [
      'Source, doc type, and date per row.',
      'Headline title plus an excerpt.',
      'Sentiment score in [-1,1].',
    ],
  },
  {
    id: 'altfeed-news-sentiment',
    table: 'altfeed_news_sentiment',
    name: 'News & Media Sentiment',
    layer: 'Feeds',
    source: 'Global news NLP',
    summary:
      'Article-level Boeing coverage with NLP sentiment, topic, and reach — a sustained negative regime after a safety event can weigh on multiples even if fundamentals hold.',
    description:
      'A global news and social NLP feed: article-level Boeing coverage from Reuters, Bloomberg, WSJ, FT and others, each scored for sentiment and tagged by topic (safety, production, orders, defense, financial, political) with audience reach. Captures the door-plug shock and the 2026 deterioration regime.',
    tags: ['News', 'NLP', 'Sentiment', 'Media'],
    access: A_ALL,
    rows: 12,
    synced: '1h ago',
    health: 'Healthy',
    kind: 'news',
    fields: { source: 'source', headline: 'headline', date: 'published_at', snippet: 'snippet', sentiment: 'sentiment', topic: 'topic', url: 'url' },
    useCases: [
      'Monitor the Boeing sentiment regime in real time.',
      'Decompose coverage by topic to see what is driving it.',
      'Quantify reach-weighted negative attention.',
    ],
    benefits: [
      'Broad-source coverage, NLP-scored consistently.',
      'Topic tags separate safety noise from order news.',
      'Reach weighting prioritizes high-impact stories.',
    ],
    features: [
      'Headline, source, and snippet per article.',
      'Sentiment score and topic tag.',
      'Audience reach and source URL.',
    ],
  },
  {
    id: 'altfeed-congressional-mentions',
    table: 'altfeed_congressional_mentions',
    name: 'Congressional & Regulatory Mentions',
    layer: 'Feeds',
    source: 'Legislative scrape',
    summary:
      'Volume and tone of Boeing mentions across US congressional hearings, EU Parliament debates, and government reports — rising hostile attention precedes oversight and program risk.',
    description:
      'A legislative and regulatory scrape: Boeing mentions in US congressional hearings, EU Parliament debates, and government reports, graded by tone (hostile/critical/neutral). Rising hostile attention after a safety event tends to precede tighter oversight and program risk.',
    tags: ['Political', 'Regulatory', 'Documents', 'Tone'],
    access: A_ALL,
    rows: 8,
    synced: '7h ago',
    health: 'Healthy',
    kind: 'documents',
    fields: { doc_type: 'tone', title: 'title', issuer: 'body', subtitle: 'committee', date: 'hearing_date', excerpt: 'excerpt', badge: 'tone' },
    useCases: [
      'Track political/regulatory attention as a risk lead.',
      'Distinguish hostile from routine mentions.',
      'Anticipate oversight actions and program scrutiny.',
    ],
    benefits: [
      'Tone-graded for signal vs. noise.',
      'Spans US and EU bodies plus government reports.',
      'Primary-source committee and hearing context.',
    ],
    features: [
      'Body, committee, and hearing date per row.',
      'Tone grade (hostile/critical/neutral).',
      'Title and excerpt of the mention.',
    ],
  },
  {
    id: 'altfeed-jet-fuel-futures',
    table: 'altfeed_jet_fuel_futures',
    name: 'Jet Fuel & FX Futures',
    layer: 'Feeds',
    source: 'Commodity + FX panel',
    summary:
      'Daily jet-fuel and Brent prices, USD index, and net speculative positioning — airline profitability and the ability to take deliveries move with these inputs.',
    description:
      'A commodity and FX panel: daily front-month jet-fuel and Brent prices, the USD index, and net speculative positioning. These macro inputs flow into airline profitability and, through it, the ability and willingness to take aircraft deliveries.',
    tags: ['Commodity', 'FX', 'Daily', 'Macro'],
    access: A_GENIE_REST,
    rows: 1250,
    synced: '2h ago',
    health: 'Healthy',
    kind: 'timeseries',
    fields: { date: 'date_key', value: 'jet_fuel_usd_gal' },
    useCases: [
      'Refine airline-profitability inputs to the demand model.',
      'Stress delivery-capacity assumptions on fuel spikes.',
      'Blend macro with the Boeing-specific signals.',
    ],
    benefits: [
      'Daily, market-based macro inputs.',
      'Fuel, Brent, FX, and positioning in one feed.',
      'Long, clean history for modeling.',
    ],
    features: [
      'Front-month jet-fuel (USD/gal) per day.',
      'Brent, USD index, and net spec positioning.',
      'Trading-calendar coverage to the as-of.',
    ],
  },
  {
    id: 'altfeed-defense-tracking',
    table: 'altfeed_defense_tracking',
    name: 'Satellite & Ship Tracking',
    layer: 'Feeds',
    source: 'Imagery + AIS',
    summary:
      'Geolocated satellite imagery, AIS ship-tracking, and defense contract-award observations of Boeing facilities — pixels live in a UC volume, the governed metadata lands here.',
    description:
      'Geospatial observations: satellite imagery of the Everett and Renton flightlines (built-but-undelivered aircraft counts), AIS ship-tracking of inbound component vessels, and defense contract-award detections. The imagery pixels live in a Unity Catalog volume; the governed metadata and an image pointer land in this table — the honest pattern for blobs in the lakehouse.',
    tags: ['Satellite', 'Geo', 'AIS', 'Imagery'],
    access: A_ALL,
    rows: 8,
    synced: '4h ago',
    health: 'Healthy',
    kind: 'geo',
    fields: { facility: 'facility', site: 'site', date: 'captured_at', count: 'object_count', detail: 'detail', image_uri: 'image_uri', asset_type: 'asset_type', lat: 'lat', lon: 'lon' },
    useCases: [
      'Count undelivered inventory from space, independently.',
      'Track inbound component vessels via AIS.',
      'Detect defense-program activity and awards.',
    ],
    benefits: [
      'Physical ground truth, independent of disclosures.',
      'Metadata governed in UC; pixels referenced in a volume.',
      'Multiple sensor types in one feed.',
    ],
    features: [
      'Facility, coordinates, and captured-at per observation.',
      'Detected object count and a written detail note.',
      'Volume pointer (image_uri) to the source blob.',
    ],
  },
];

export const LAYER_ORDER: Layer[] = ['Feeds', 'Bronze', 'Silver', 'Gold'];

export const LAYER_BLURB: Record<Layer, string> = {
  Feeds:
    'Raw external alternative data — ingested via Lakeflow Connect / Delta Sharing, upstream of the Silver signals. Often unstructured, shown in its native shape.',
  Bronze: 'Raw landed source data — exactly as it arrived.',
  Silver: 'Cleansed and NLP-engineered features.',
  Gold: 'Curated, serving-ready outputs.',
};

export function datasetsByLayer(layer: Layer): Dataset[] {
  return DATASETS.filter((d) => d.layer === layer);
}

export function getDataset(id: string): Dataset | undefined {
  return DATASETS.find((d) => d.id === id);
}
