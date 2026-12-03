// The four use-case screens. Copy from plan 03 §3.1 (Google Doc PRDs + the
// landing-page reference). `status` reflects real build state and flips to
// 'live' as each screen passes its acceptance check.
import { FlaskConical, Radar, Sparkles, Network, type LucideIcon } from 'lucide-react';
import { ASSET_LINKS } from '../lib/assets';

export type ScreenStatus = 'live' | 'coming-soon';

export interface RoleBullet {
  role: string;
  detail: string;
}

export interface ArchChip {
  label: string;
  href: string;
}

export interface Screen {
  id: string;
  route: string;
  nav: string; // short sidebar label
  title: string;
  subtitle: string;
  description: string;
  icon: LucideIcon;
  status: ScreenStatus;
  roles: RoleBullet[];
  tech: string[];
  /** Live Databricks assets backing this screen (for the ArchitectureBar). */
  arch: ArchChip[];
}

export const SCREENS: Screen[] = [
  {
    id: 'sentinel',
    route: '/sentinel',
    nav: 'Strategy Sentinel',
    title: 'Strategy Sentinel',
    subtitle: 'Continuous portfolio surveillance across FI strategy types',
    description:
      'Agent-driven monitoring across Indexing, Active FI, Target Date, and ESG strategies. Detects tracking error drift, factor regime shifts, constraint breaches, and process failures — then routes actionable escalations.',
    icon: Radar,
    status: 'live',
    roles: [
      { role: 'Portfolio Manager', detail: 'Real-time alerts when strategy metrics breach thresholds, with AI-generated diagnostic commentary' },
      { role: 'Risk Manager', detail: 'Cross-strategy surveillance covering duration drift, liquidity shifts, and concentration breaches' },
      { role: 'Operations / Compliance', detail: 'Automated constraint monitoring with audit trail and escalation routing' },
    ],
    tech: ['Lakeflow', 'DBSQL / Lakeflow', 'Agent Bricks', 'Databricks Apps'],
    arch: [
      { label: 'Supervisor Agent', href: ASSET_LINKS.mas },
      { label: 'Genie', href: ASSET_LINKS.genie },
      { label: 'Dashboard', href: ASSET_LINKS.dashboard },
      { label: 'Warehouse', href: ASSET_LINKS.warehouse },
    ],
  },
  {
    id: 'research',
    route: '/research',
    nav: 'Research Accelerator',
    title: 'Research Accelerator',
    subtitle: 'Agent-driven research with persistent memory',
    description:
      'Automate parameter sweeps across universes, constraints, and objectives — while retaining institutional knowledge across every research cycle. New work starts warm, not from zero.',
    icon: FlaskConical,
    status: 'live',
    roles: [
      { role: 'Quantitative Researcher', detail: 'Define signal experiments in natural language; agent generates scenario grids and orchestrates parallel backtests' },
      { role: 'Research Director', detail: 'Queryable research memory that surfaces prior findings, robust configurations, and key trade-offs across the team’s history' },
      { role: 'Portfolio Manager', detail: 'Decision-ready summary reports highlighting stable regions, unstable parameters, and alpha-vs-turnover trade-offs' },
    ],
    tech: ['Lakeflow', 'MLflow', 'Unity Catalog', 'Agent Bricks'],
    arch: [
      { label: 'Genie', href: ASSET_LINKS.genie },
      { label: 'Knowledge Assistant', href: ASSET_LINKS.ka },
      { label: 'UC Volume', href: ASSET_LINKS.volume },
      { label: 'Warehouse', href: ASSET_LINKS.warehouse },
    ],
  },
  {
    id: 'altsig',
    route: '/altsig',
    nav: 'Alternative Signal Engine',
    title: 'Alternative Signal Engine',
    subtitle: 'Forward credit-risk signals from alternative & unstructured data',
    description:
      'Extract tradeable sentiment signals from real SEC EDGAR filings (8-K, 10-K) and FOMC minutes for 28 issuers across 4 FI sectors. Validate against real FRED credit spreads and Treasury yields.',
    icon: Sparkles,
    status: 'live',
    roles: [
      { role: 'Credit Analyst', detail: 'Ask questions across structured signals and source documents; get alerts when issuer sentiment deteriorates' },
      { role: 'Quantitative Researcher', detail: 'NLP-derived z-scores and cross-source agreement metrics ready for factor model integration' },
      { role: 'Portfolio Manager', detail: 'Dashboard with signal trajectories, alert watchlist, and alt-data lift attribution on the certified champion model' },
    ],
    tech: ['Lakeflow', 'Foundation Model APIs', 'Agent Bricks', 'MLflow', 'DBSQL'],
    arch: [
      { label: 'MLflow Experiment', href: ASSET_LINKS.mlflowExperiment },
      { label: 'Champion Model', href: ASSET_LINKS.ucModel },
      { label: 'Genie', href: ASSET_LINKS.genie },
      { label: 'Warehouse', href: ASSET_LINKS.warehouse },
    ],
  },
  {
    id: 'construction',
    route: '/construction',
    nav: 'Portfolio Construction Agent',
    title: 'Portfolio Construction Agent',
    subtitle: 'Problem defined in natural language → agent builds, tests, and explains',
    description:
      'Agent role chains for Alpha Model, Risk Minimization, Sparse Index Replication, Buy & Hold, and ESG/Climate Overlay — each with defined objectives, constraints, execution steps, and explainability.',
    icon: Network,
    status: 'live',
    roles: [
      { role: 'Portfolio Manager', detail: 'Define portfolio construction problems in plain English; agent handles optimization, backtesting, and validation' },
      { role: 'Quantitative Researcher', detail: 'Standardized agent roles (Define → Constrain → Solve → Validate → Explain) across all problem types' },
      { role: 'Client Portfolio Manager', detail: 'Client-ready reports with strategy rationale, constraint satisfaction, and performance attribution' },
    ],
    tech: ['Agent Bricks', 'MLflow', 'DBSQL / Lakeflow', 'Databricks Apps'],
    arch: [
      { label: 'Supervisor Agent', href: ASSET_LINKS.mas },
      { label: 'Champion Model', href: ASSET_LINKS.ucModel },
      { label: 'Dashboard', href: ASSET_LINKS.dashboard },
      { label: 'Warehouse', href: ASSET_LINKS.warehouse },
    ],
  },
];

// Tech-chip color map (matches the landing-page reference palette).
export const TECH_CHIP_COLORS: Record<string, string> = {
  'Lakeflow': 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:ring-rose-900',
  'MLflow': 'bg-blue-50 text-blue-700 ring-blue-200 dark:bg-blue-950/40 dark:text-blue-300 dark:ring-blue-900',
  'Unity Catalog': 'bg-violet-50 text-violet-700 ring-violet-200 dark:bg-violet-950/40 dark:text-violet-300 dark:ring-violet-900',
  'Agent Bricks': 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900',
  'DBSQL / Lakeflow': 'bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-950/40 dark:text-sky-300 dark:ring-sky-900',
  'DBSQL': 'bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-950/40 dark:text-sky-300 dark:ring-sky-900',
  'Foundation Model APIs': 'bg-violet-50 text-violet-700 ring-violet-200 dark:bg-violet-950/40 dark:text-violet-300 dark:ring-violet-900',
  'Databricks Apps': 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900',
};

export const DEFAULT_CHIP_COLOR =
  'bg-zinc-100 text-zinc-700 ring-zinc-200 dark:bg-zinc-800 dark:text-zinc-300 dark:ring-zinc-700';
