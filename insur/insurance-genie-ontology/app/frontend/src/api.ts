/** Typed API client with a shared fetch hook.
 *
 * One rule this file enforces: a surface never invents a number. Every value rendered by the app comes
 * through here from a live query, and the `cached` flag is carried through so a cached value can be
 * LABELLED as cached rather than silently presented as live (NFR-03).
 */
import { useCallback, useEffect, useState } from "react";

export interface Cacheable {
  cached?: boolean;
  cached_age_seconds?: number;
  error?: string | null;
  errors?: string[];
}

export interface Rung {
  rung: number;
  title: string;
  adds: string;
  component: string | null;
  source: "governed" | "ungoverned";
  /** False for rungs that add context without moving the number. The UI must render these as flat
   *  rather than fabricating movement. */
  changes_answer: boolean;
  basis: string;
  verdict: string;
  why: string;
  value: string | null;
  sql: string;
  cites_page?: string;
  error?: string | null;
}

export interface LadderPayload extends Cacheable {
  question: string;
  rungs: Rung[];
  span: {
    from_value?: string;
    to_value?: string;
    points?: number;
    multiple?: number;
    answer_becomes_correct_at_rung?: number;
    rungs_that_move_the_number?: number[];
  };
}

export interface RoulettePayload extends Cacheable {
  sub_lob: string;
  year: number;
  axes: {
    axis: string;
    label: string;
    options: { key: string; label: string; measure: string | null }[];
  }[];
  values: Record<string, string | null>;
  earned_premium: string | null;
  distinct_answers: number;
  spread: { low?: string; high?: string };
  governed_default: string;
  sql: string;
}

export interface DomainNode {
  kind: "domain" | "subdomain";
  tag_key: string;
  parent_tag_key: string | null;
  subtitle: string;
  description: string;
  provisioned: boolean;
  domain_id: string | null;
  published: boolean | null;
  asset_count: number;
  assets: { name: string; type: string }[];
}

export interface DomainsPayload extends Cacheable {
  nodes: DomainNode[];
  account_domain_count: number | null;
  tag_independence_note: string;
}

export interface MetricView {
  table_name: string;
  comment: string | null;
  certification: string | null;
  yaml: string | null;
  synonym_count: number;
  measure_count: number;
}

export interface Page {
  term: string;
  synonyms: string[];
  subdomain_tag: string;
  description: string;
  body_md: string;
  related_assets: string[];
  sources: string[];
  page_url: string | null;
}

export interface ScorecardPayload extends Cacheable {
  components: {
    id: string;
    name: string;
    evidence_key: string;
    count: number | null;
    status: "present" | "missing" | "unknown";
  }[];
  present: number;
  total: number;
  validation: {
    checks: Record<string, string>[];
    passed: number;
    failed: number;
    failures: Record<string, string>[];
  };
}

export interface DriftPayload extends Cacheable {
  question: string;
  bi_layer_readings: { tool: string; definition: string; value: string | null; note: string }[];
  data_layer_answer: { definition: string; value: string | null; measure: string; note: string };
  distinct_bi_answers: number;
}

export interface AgentAnswer {
  agent?: string;
  prose?: string | null;
  sql?: string | null;
  citations?: { type: string; title: string | null; url: string | null }[];
  elapsed_ms?: number;
  error?: string;
}

export interface AbPayload extends Cacheable {
  question: string;
  governed: AgentAnswer;
  ungoverned: AgentAnswer;
  what_to_look_for: string[];
  ran_at_seconds?: number;   // age of the cached run, when served from cache
  pending?: boolean;         // cached_only requested but nothing run yet
}

export interface LinksPayload {
  workspace_host: string;
  schema_url: string;
  explore_base: string;
  dashboard_url: string | null;
  genie_one_url: string;
  agents: { title: string; kind: string; url: string }[];
  error?: string | null;
}

export interface WhoAmI extends Cacheable {
  user: string | null;
  acting_as: string;
  catalog: string;
  schema: string;
  raw_prefix: string;
  workspace_host: string;
  synthetic_data_notice: string;
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`HTTP ${r.status} on ${path}`);
  return (await r.json()) as T;
}

export async function post<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`HTTP ${r.status} on ${path}`);
  return (await r.json()) as T;
}

/** Fetch-with-state hook. Returns the three states every surface must render (NFR-02). */
export function useApi<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(() => {
    setLoading(true);
    setError(null);
    get<T>(path)
      .then((d) => setData(d))
      .catch((e) => setError(String(e?.message ?? e)))
      .finally(() => setLoading(false));
  }, [path]);

  useEffect(() => { reload(); }, [reload]);
  return { data, loading, error, reload };
}

/** Numbers arrive from the SQL API as strings; parse only for layout maths, never to re-derive. */
export const num = (v: string | number | null | undefined): number | null => {
  if (v === null || v === undefined || v === "") return null;
  const n = typeof v === "number" ? v : parseFloat(v);
  return Number.isFinite(n) ? n : null;
};

export const money = (v: string | number | null | undefined): string => {
  const n = num(v);
  if (n === null) return "—";
  if (Math.abs(n) >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
  if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  if (Math.abs(n) >= 1e3) return `$${(n / 1e3).toFixed(0)}K`;
  return `$${n.toFixed(0)}`;
};

export const pct = (v: string | number | null | undefined): string => {
  const n = num(v);
  return n === null ? "—" : `${n.toFixed(1)}%`;
};
