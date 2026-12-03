/**
 * Delivery VP shared types. No data lives here: KPIs, findings, practice rows,
 * Genie starters and the QBR narrative are all computed from gold
 * (useVpBriefing / usePracticeRollup / QbrNarrativeView).
 */

export type VpKpi = {
  label: string;
  value: string;
  delta: string;
  context: string;
};

export type VpSeverity = 'MARGIN EROSION' | 'DELIVERY-RISK CONCENTRATION' | 'GROWTH OPPORTUNITY';

export type VpFinding = {
  id: string;
  severity: VpSeverity;
  tags: string[];
  title: string;
  summary: string;
  affected: string[];
  ifAddressed: string;
  /** = evidencePct / 100 (kept for sorting/back-compat). */
  confidence: number;
  /** Computed evidence strength (gold_vp_findings_facts.evidence_pct) and what it measures. */
  evidencePct: number | null;
  evidenceLabel: string;
  /** Compact-card fields (simplified layouts). */
  short: string;
  scope: string;
  metric: string;
  metricLabel: string;
  impact: string;
  problem: string;
  fix: string;
  /** Genie starter question built from this finding's scope (answerable from gold). */
  starter: string;
};

export type PracticeRow = {
  practice: string;
  clients: number;
  revenue: string;
  margin: string;
  deltaQ1: string;
  deltaUp: boolean;
  arrAtRisk: string;
  pyramid: string;
  read: string;
};
