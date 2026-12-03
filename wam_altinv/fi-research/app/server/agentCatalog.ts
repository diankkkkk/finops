// App-layer agent-output catalog (Master Plan 3.0 · V0).
// We decide what the agents produce for the scripted demo prompts: authored,
// polished, structured outputs served instantly (cache-first). On a miss the
// /api/agent route falls back to a live MAS/KA/Genie call. The structured-output
// contract below is what <AgentRun> renders — never a raw text blob.

export interface AgentMetric {
  label: string;
  value: string;
  delta?: string;
  accent?: 'good' | 'bad' | 'warn' | 'muted';
}
export interface AgentCitation {
  doc: string;
  page?: number;
  snippet: string;
}
export interface AgentSection {
  title?: string;
  body?: string;
  bullets?: string[];
}
/** What grounded the answer — surfaced so it reads as "your governed data + your
 *  context", not a generic LLM. */
export interface AgentGrounding {
  tables?: string[]; // governed Unity Catalog tables the agent queried
  contextDocs?: string[]; // injected context the desk owns (strategy notes, PRDs, filings)
}
export interface AgentOutput {
  headline?: string;
  sections?: AgentSection[];
  metrics?: AgentMetric[];
  citations?: AgentCitation[];
  grounding?: AgentGrounding;
  /** which agent / path produced this (for the Liveness ledger). */
  source: 'cached' | 'mas' | 'ka' | 'genie' | 'fallback';
  model?: string;
  /** agent step labels for the thinking animation (optional override). */
  steps?: string[];
}

// key = `${task}:${cacheKey}`. Seeded per screen across V1–V4; V0 ships a sample.
const CATALOG: Record<string, AgentOutput> = {
  'demo:hello': {
    headline: 'Agent surface online',
    sections: [
      { body: 'The 3.0 agent surface is wired: cache-first structured output with a live MAS/KA/Genie fallback. Replace this entry with the authored, per-screen outputs in V1–V4.' },
    ],
    metrics: [
      { label: 'Source', value: 'cached', accent: 'good' },
      { label: 'Latency', value: '~instant', accent: 'good' },
    ],
    source: 'cached',
    steps: ['Routing task', 'Retrieving cached result', 'Formatting output'],
  },

  // ── S3 (V1) ───────────────────────────────────────────────────────────────
  'explain_recommendation:altsig': {
    headline: 'exp_001 is the certified champion — your IG+HY · 90-day · blended model',
    metrics: [
      { label: 'Sharpe', value: '0.978', accent: 'good' },
      { label: 'Turnover', value: '11.2%' },
      { label: 'Information ratio', value: '0.80' },
      { label: 'Alt-data lift', value: '+0.126', accent: 'good' },
    ],
    sections: [
      {
        title: 'Why it wins',
        body: 'Across the configuration sweep it posts the best Sharpe within the 15% annualised-turnover cap. The blended objective on the IG+HY universe with a 90-day lookback captures the credit-momentum regime without over-trading; tighter lookbacks lift turnover past the cap, and the IG-only universe leaves alpha on the table.',
      },
      {
        title: 'It is your model — and it caught Boeing',
        body: 'This is the desk’s own factor model, logged to MLflow and registered as the @Champion in Unity Catalog — the training notebook is one click away. Adding the alt-data signals (supplier-credit stress, air-travel demand, safety tone) lifts Sharpe 0.978 → 1.104 and extends the lead time on the Boeing spread blowout from 12 to 46 days; the baseline missed it entirely.',
      },
    ],
    source: 'cached',
    model: 'MAS supervisor',
    grounding: {
      tables: [
        'fi_demo.gold_experiment_runs',
        'fi_demo.gold_altdata_ablation',
        'fi_demo.gold_factor_model_metrics',
      ],
      contextDocs: ['altsig_strategy.md', 'turnover_policy.md'],
    },
    steps: ['Loading the champion run + the configuration grid', 'Comparing across universes, lookbacks & objectives', 'Attributing the alt-data lift', 'Writing the explanation'],
  },
  'research_memory:ig_momentum': {
    headline: '3 prior runs match',
    sections: [
      {
        bullets: [
          'exp_001 · IG+HY 90d blended — Sharpe 0.978 (certified)',
          'exp_004 · IG+HY 60d momentum — Sharpe 0.86',
          'exp_009 · IG-only 90d blended — Sharpe 0.82',
        ],
      },
    ],
    metrics: [
      { label: 'Matches', value: '3 of 72' },
      { label: 'Best Sharpe', value: '0.978', accent: 'good' },
    ],
    source: 'genie',
    model: 'Genie · NL→SQL',
    grounding: {
      tables: ['fi_demo.gold_experiment_runs', 'fi_demo.gold_research_memory'],
    },
    steps: ['Parsing the question', 'Generating SQL', 'Filtering Sharpe>0.8, turnover<15%', 'Ranking'],
  },
};

export function lookupCatalog(task: string, cacheKey: string): AgentOutput | null {
  return CATALOG[`${task}:${cacheKey}`] ?? null;
}
