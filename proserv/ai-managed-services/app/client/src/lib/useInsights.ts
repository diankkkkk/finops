/**
 * Page copy generated in the pipeline (gold_insights) and the rules registry
 * (gold_detection_rules). SQL flags decide every conclusion; ai_query words
 * it; a number guard falls back to deterministic text. `ai_judgment` is a
 * soft AI judgment and must be shown with an AI label.
 */
import { useMemo } from 'react';
import { useChart } from './useChart';

export type Insight = {
  surface: 'exec_briefing' | 'practices' | 'practice_read' | 'vp_finding';
  subject: string;
  headline: string | null;
  subline: string | null;
  body: string | null;
  ai_judgment: string | null;
  text_source: 'ai' | 'partial_fallback' | 'fallback';
};

export function useInsights() {
  const { rows, error, loading } = useChart<Insight>('insights');
  const get = useMemo(() => {
    const m = new Map<string, Insight>();
    (rows ?? []).forEach((r) => m.set(`${r.surface}|${r.subject}`, r));
    return (surface: Insight['surface'], subject = 'portfolio') => m.get(`${surface}|${subject}`) ?? null;
  }, [rows]);
  return { get, ready: !!rows, error, loading };
}

/** One wide row: rule_id → value (see specifications/09-detection-rules.md). */
export function useRules() {
  const { rows } = useChart<Record<string, number>>('detection_rules');
  return rows?.[0] ?? null;
}
