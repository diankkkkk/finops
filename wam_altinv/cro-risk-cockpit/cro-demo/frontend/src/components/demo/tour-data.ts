/**
 * Click-through demo tracks — one per persona.
 *
 * Each step is structured as pain → Databricks → impact so the FE
 * delivering the demo always anchors on the customer's current world,
 * names the platform pillar, and lands the concrete outcome.
 *
 * `data-tour` attributes on the actual UI elements are what these
 * `selector` values target. If you rename a button on a page, update
 * its `data-tour` here OR vice versa.
 */

export interface TourStep {
  page: string                                // route, e.g. '/cro'
  selector?: string                           // CSS selector via data-tour=...; omit for "page-level" step
  title: string                               // short instruction shown above the talk track
  pain: string                                // customer's current pain
  databricks: string                          // platform pillar(s) that solve it
  impact: string                              // measurable outcome
  position?: 'top' | 'bottom' | 'left' | 'right'
  requiresChat?: boolean                      // open the Genie chat drawer before this step
}

export interface PersonaTrack {
  id: string
  name: string
  subtitle: string
  duration: string
  color: string                               // tailwind text class
  steps: TourStep[]
}

export const TRACKS: PersonaTrack[] = [
  // ───────────────────────────── CRO ─────────────────────────────
  {
    id: 'cro',
    name: 'CRO',
    subtitle: 'Cross-risk top-of-house · 3 min',
    duration: '3 min',
    color: 'text-databricks-red',
    steps: [
      {
        page: '/cro',
        title: 'Land on the CRO Cockpit',
        pain: 'CROs today log into 4–5 different vendor dashboards every morning. By the time they piece together a cross-risk picture, the moment that mattered has passed.',
        databricks: 'Unity Catalog gives us one governance plane across market, liquidity, capital, op-risk, IRRBB, and compliance — every metric on this page lives in the same catalog.',
        impact: 'Cross-risk top-of-house in one screen. T+1 morning ritual → real-time pulse.',
      },
      {
        page: '/cro',
        selector: '[data-tour="cro-signal-feed"]',
        title: 'Look at the Cross-Risk Signal Feed',
        pain: 'AI risk signals are usually a separate ML platform with its own pipeline, model registry, and on-call rotation.',
        databricks: 'AI Functions (`ai_classify`, `ai_extract`) + Vector Search + Mosaic AI all live inside the same workspace as the data.',
        impact: 'Risk signals are SQL-native — surface a new pattern in hours, not quarters.',
        position: 'top',
      },
      {
        page: '/cro',
        selector: '[data-tour="cro-agent-button"]',
        title: 'Click "Generate fresh with Agent"',
        pain: 'Risk recommendations today come from analyst Slack threads — un-traceable, un-replayable, no audit trail.',
        databricks: 'Mosaic AI Agent Framework — Llama 3.3 70B with four tool-calls (VaR delta, hedge basket, capital headroom, liquidity impact). Every step captured by `mlflow.trace`.',
        impact: 'Recommendations are SR 11-7 auditable. Validators replay any past suggestion in two lines from a notebook.',
        position: 'left',
      },
      {
        page: '/cro',
        selector: '[data-tour="cro-agent-trace"]',
        title: 'Inspect the live agent trace',
        pain: 'Black-box AI is a regulatory deal-breaker for risk decisions.',
        databricks: 'Every tool call shown inline — the agent decided to call VaR-delta, then hedge-basket, then capital-headroom. Each with input args and elapsed time.',
        impact: 'Transparent, auditable AI for risk — closed-loop signal-to-trade with explainability built in.',
        position: 'top',
      },
      {
        page: '/cro',
        selector: '[data-tour="cro-send-to-whatif"]',
        title: 'Click "Send to What-If →"',
        pain: 'From an AI recommendation to a tradeable bundle is 2–3 days today — risk analyst hands off to PM hands off to trader.',
        databricks: 'Trade basket pre-loaded via sessionStorage → What-If Analyzer.',
        impact: 'From signal → recommendation → simulation → ready trade, all in one screen.',
        position: 'left',
      },
    ],
  },

  // ───────────────────────── Portfolio Manager ─────────────────────────
  {
    id: 'pm',
    name: 'Portfolio Manager',
    subtitle: 'Pre-trade what-if · 2 min',
    duration: '2 min',
    color: 'text-blue-400',
    steps: [
      {
        page: '/whatif',
        title: 'Land on the What-If Analyzer',
        pain: 'Pre-trade risk checks today run overnight. PMs trade blind during the day and find out tomorrow if they breached a limit.',
        databricks: 'The risk engine is a registered MLflow model in UC, served via a Databricks serverless serving endpoint. Inference latency < 1 second.',
        impact: 'Pre-trade VaR delta, P&L impact, concentration — in real time, as the PM types.',
      },
      {
        page: '/whatif',
        selector: '[data-tour="whatif-basket"]',
        title: 'Notice the pre-loaded trade basket',
        pain: 'Today, the analyst emails the PM a CSV of "suggested hedges" → PM types them into Bloomberg → trader confirms next day.',
        databricks: 'Recommendations land here as a JSON basket the moment the CRO clicks Send-to-What-If.',
        impact: 'Zero retyping. Zero handoff lag.',
        position: 'right',
      },
      {
        page: '/whatif',
        selector: '[data-tour="whatif-analyze"]',
        title: 'Click "Analyze"',
        pain: 'Vendor risk systems batch-compute overnight. By the time the PM sees the delta, the market has moved.',
        databricks: 'Live inference against the same factor model the overnight batch uses — but online.',
        impact: 'Same governance, same numbers, same model. New speed.',
        position: 'bottom',
      },
      {
        page: '/whatif',
        selector: '[data-tour="whatif-delta"]',
        title: 'Read the delta panel',
        pain: 'PMs second-guess the overnight risk number because they don\'t trust the lag. They build their own spreadsheet.',
        databricks: 'Single source of truth — UC-governed factor model registered as a serving endpoint.',
        impact: 'PMs and risk team speak the same number. No more reconciliation Slack threads.',
        position: 'top',
      },
    ],
  },

  // ───────────────────── Risk Quant / Model Validator ─────────────────────
  {
    id: 'quant',
    name: 'Risk Quant / Model Validator',
    subtitle: 'CCAR MLflow re-run · 2 min',
    duration: '2 min',
    color: 'text-purple-400',
    steps: [
      {
        page: '/ccar',
        title: 'Land on the CCAR Capital Plan page',
        pain: 'CCAR runs today are notebook exercises. Validators chase notebooks across Confluence, SharePoint, and email — a project, not a query.',
        databricks: 'The CCAR projection is a registered pyfunc model in UC Model Registry: `serverless_stable_suresh_catalog.global_risk_cockpit.ccar_projection_model`.',
        impact: 'Validators bookmark a UC URL. The model artifact is the source of truth.',
      },
      {
        page: '/ccar',
        selector: '[data-tour="ccar-rerun-button"]',
        title: 'Click "Re-run CCAR (MLflow-tracked)"',
        pain: 'Every CCAR re-run today is a 30-min notebook ritual. The output is a static spreadsheet emailed around.',
        databricks: 'One click loads the registered pyfunc and computes the 162-cell projection (3 scenarios × 9 quarters × 6 business lines). Every params/metrics/artifact is logged to MLflow Experiments.',
        impact: 'Re-runs become 4-second clicks. The audit trail is automatic.',
        position: 'left',
      },
      {
        page: '/ccar',
        selector: '[data-tour="ccar-rerun-result"]',
        title: 'Read the trough-CET1 result panel',
        pain: 'After every re-run, validators ask "show me the assumptions, the input, the output." That conversation takes a week.',
        databricks: 'MLflow Experiment stores params (`cycle_year`, `initial_cet1_usd`), metrics (`trough_cet1_baseline`/`adverse`/`severely_adverse`), and the full 162-cell projection as an artifact.',
        impact: 'SR 11-7 conversation moves from a project to a query.',
        position: 'bottom',
      },
      {
        page: '/ccar',
        selector: '[data-tour="ccar-mlflow-link"]',
        title: 'Click "View MLflow run →"',
        pain: 'Validation drill-downs take days because the model + data + run live in different systems.',
        databricks: 'One link from the dashboard to the MLflow run UI — same RBAC, same audit log, same workspace.',
        impact: 'Validators drill from a dashboard click to model-input-level evidence in one click.',
        position: 'left',
      },
    ],
  },

  // ───────────────────── Treasurer / ALM Officer ─────────────────────
  {
    id: 'treasurer',
    name: 'Treasurer / ALM Officer',
    subtitle: 'Lakeflow LCR + IRRBB · 3 min',
    duration: '3 min',
    color: 'text-emerald-400',
    steps: [
      {
        page: '/liquidity',
        title: 'Land on the Liquidity page',
        pain: 'LCR/NSFR/HQLA today comes from a QRM ALM platform with a $1.5M–$2M+ annual license. Refresh latency: T+1.',
        databricks: 'Lakeflow Spark Declarative Pipeline — bronze→silver→gold — rebuilds the gold liquidity tables daily with `@dlt.expect` data-quality gates.',
        impact: '131.7% LCR, 108.8% NSFR refreshed daily from a governed pipeline. T+1 → near real-time.',
      },
      {
        page: '/liquidity',
        selector: '[data-tour="liquidity-pipeline-panel"]',
        title: 'Look at the Lakeflow pipeline panel',
        pain: 'ALM teams can\'t see how their numbers were computed. Validators can\'t either. Vendor black-box.',
        databricks: 'Pipeline UI shows bronze→silver→gold lineage, data-quality pass rates, and last-refresh timestamp — right next to the LCR card.',
        impact: 'Full lineage from raw FR 2052a inputs to the LCR number, in one click.',
        position: 'top',
      },
      {
        page: '/irrbb',
        title: 'Navigate to IRRBB',
        pain: 'IRRBB EVE/NII scenarios in QRM are vendor-defined and black-box. Custom scenarios require a vendor change request.',
        databricks: 'All 6 Basel rate-shock scenarios in UC tables you can read, override, and re-run.',
        impact: 'Treasurer can stress-test a custom scenario in minutes, not weeks.',
      },
      {
        page: '/irrbb',
        selector: '[data-tour="irrbb-eve-chart"]',
        title: 'Read the ΔEVE chart',
        pain: 'Basel outlier test breach today = panic. Weeks of emails to reconstruct what happened.',
        databricks: 'Every scenario\'s ΔEVE % CET1 + breach flag is queryable. Cross-reference with capital stack in one SQL query.',
        impact: 'Treasurer + CFO + CRO see the same number simultaneously.',
        position: 'top',
      },
    ],
  },

  // ───────────────────── Op Risk Officer ─────────────────────
  {
    id: 'oprisk',
    name: 'Op Risk Officer',
    subtitle: 'AI incident triage · 2 min',
    duration: '2 min',
    color: 'text-pink-400',
    steps: [
      {
        page: '/op-risk',
        title: 'Land on the Op Risk page',
        pain: 'Op loss event triage today: someone manually types the Basel-7 event type. Vendor SAS Op Risk costs $500K+/yr just for this.',
        databricks: '`ai_classify` + `ai_extract` — Foundation Model APIs callable from a SQL function.',
        impact: 'Type the description. AI assigns the category instantly.',
      },
      {
        page: '/op-risk',
        selector: '[data-tour="oprisk-triage-input"]',
        title: 'Paste a new loss event description',
        pain: 'Categorization is consistent only when the same analyst does it. Across analysts, drift in classification = drift in capital.',
        databricks: 'A single Llama 3.3 70B model with a single prompt — deterministic, governed output.',
        impact: 'Consistent Basel-7 categorization across the firm.',
        position: 'right',
      },
      {
        page: '/op-risk',
        selector: '[data-tour="oprisk-triage-button"]',
        title: 'Click "Triage Incident"',
        pain: '"Is this like a past incident?" today = a 2-hour text search across email and SharePoint.',
        databricks: 'Vector Search index over `op_loss_events` — `databricks-gte-large-en` embeddings, sub-100ms similarity query.',
        impact: 'Pattern detection in milliseconds. The same loss event happens again → surfaced instantly.',
        position: 'bottom',
      },
      {
        page: '/op-risk',
        selector: '[data-tour="oprisk-similar-events"]',
        title: 'Read the 5 nearest historical incidents',
        pain: 'Historical context for current losses takes a week of analyst time.',
        databricks: 'Built-in similarity search — no separate vector DB, no ETL into Pinecone, no embeddings pipeline.',
        impact: 'Op risk operating model upgraded from reactive to pattern-aware.',
        position: 'top',
      },
    ],
  },

  // ───────────────────── Regulatory Reporter ─────────────────────
  {
    id: 'reg',
    name: 'Regulatory Reporter',
    subtitle: 'FR 2052a XML · 1 min',
    duration: '1 min',
    color: 'text-amber-400',
    steps: [
      {
        page: '/regulatory',
        title: 'Land on the Regulatory page',
        pain: 'FR 2052a submissions today: Excel transcription from QRM → Vermeg → IESUB. 8-week reg-reporting cycle, $1M+/yr Vermeg/AxiomSL license.',
        databricks: 'The same gold tables that power the Liquidity dashboard also generate the regulator-bound XML.',
        impact: 'Click-to-submit instead of three-week handoff chain.',
      },
      {
        page: '/regulatory',
        selector: '[data-tour="reg-xml-button"]',
        title: 'Click "Download FR 2052a XML"',
        pain: 'Schema validation errors caught only at IESUB submission. Failed submissions = regulator escalation = 4 AM phone calls.',
        databricks: 'Backend serialization uses the Fed FR 2052a namespace and schema-valid templating from the same Delta tables.',
        impact: 'Fed-schema-valid XML on first try. No more 4 AM calls from compliance.',
        position: 'left',
      },
      {
        page: '/regulatory',
        title: 'Open the downloaded XML',
        pain: 'Reg-reporting vendor stack costs $1M+/yr per Tier 1 bank, and the output never matches the dashboard.',
        databricks: 'Reg reporting becomes a feature of the Lakehouse, not a separate vendor platform.',
        impact: '$1M+ vendor savings. Same RBAC governs the regulator-facing output.',
      },
    ],
  },

  // ───────────────────── CIO / IC Member ─────────────────────
  {
    id: 'cio',
    name: 'CIO / IC Member',
    subtitle: 'Multi-Genie NL chat · 2 min',
    duration: '2 min',
    color: 'text-cyan-400',
    steps: [
      {
        page: '/cio',
        title: 'Open the Genie chat panel',
        pain: 'CIOs ask analysts for cross-fund cuts. Wait 2–3 days for the answer. By then, the IC meeting has happened.',
        databricks: 'Databricks Genie — NL-to-SQL on a curated semantic layer over UC tables.',
        impact: 'Ask in plain English. Answer in seconds.',
        requiresChat: true,
      },
      {
        page: '/cio',
        selector: '[data-tour="genie-chat-trigger"]',
        title: 'Ask "Which fund has the largest VaR 95?"',
        pain: 'Even with a chatbot, ambiguous keywords across risk domains cause wrong-table joins. CIOs lose trust after the second bad answer.',
        databricks: 'Multi-Genie architecture — 4 domain spaces (Market, Liquidity, Capital, Op Risk) + LLM router. The router classifies the question and picks the right space.',
        impact: 'Confident routing — 25/25 eval cases pass, including keyword-overlap traps like "IRRBB % of CET1".',
        position: 'left',
        requiresChat: true,
      },
      {
        page: '/cio',
        selector: '[data-tour="genie-routing-badge"]',
        title: 'Note the routing badge above the answer',
        pain: 'When the chatbot is wrong, the user can\'t tell why. Black box.',
        databricks: 'The routing pill shows the picked space + confidence + reason directly in the UI.',
        impact: 'AI provenance visible to the user — trust through transparency, not vibes.',
        position: 'left',
        requiresChat: true,
      },
      {
        page: '/cio',
        title: 'Ask a follow-up — "What is our current LCR?"',
        pain: 'Multi-turn chat breaks when the topic switches. Either the answer is wrong or the conversation has to be restarted.',
        databricks: 'Router re-evaluates each turn; if the domain shifts, drops the old conv_id and starts fresh in the new space. Badge tags it "switched from Market".',
        impact: 'User can roam across risk domains in one conversation.',
        requiresChat: true,
      },
    ],
  },
]

// Strung-together "everything" track for full 15-min demos.
export const FULL_DEMO_TRACK: PersonaTrack = {
  id: 'full',
  name: 'Full demo (all personas)',
  subtitle: 'Every persona, end-to-end · 15 min',
  duration: '15 min',
  color: 'text-white',
  steps: TRACKS.flatMap(t => t.steps),
}
