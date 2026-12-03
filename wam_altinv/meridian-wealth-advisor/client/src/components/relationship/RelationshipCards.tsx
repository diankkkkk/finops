import { Database } from 'lucide-react';
import { fmtPct, type Tone } from '../../lib/format';
import { TONE_CLASSES } from './RelationshipPrimitives';
import { MetricSpark } from './LeadershipPrimitives';

export interface ScoresRow {
  household_id: string;
  trust_referral_likelihood: number;
  expansion_propensity: number;
  referral_spark: number[];
  expansion_spark: number[];
}
export interface LiabilityRow {
  household_id: string;
  liability_type: string;
  balance: number;
  rate: number;
  lender: string;
}

/** Tone threshold for a 0–100 propensity/likelihood score. */
export function scoreTone(score: number): Tone {
  if (score >= 70) return 'positive';
  if (score >= 40) return 'warning';
  return 'critical';
}

/** Defensively coerce a spark value (already number[], but may arrive as a
 *  JSON string from to_json) into a numeric array. */
export function toSparkArray(value: unknown): number[] {
  let v = value;
  if (typeof v === 'string') {
    try {
      v = JSON.parse(v);
    } catch {
      return [];
    }
  }
  if (!Array.isArray(v)) return [];
  return v.map((n) => Number(n)).filter((n) => Number.isFinite(n));
}

/** AI/ML propensity score tile: tone-colored 0–100 score + MetricSpark trend. */
export function PropensityScore({
  label,
  score,
  spark,
  caption,
}: {
  label: string;
  score: number;
  spark: number[];
  caption?: string;
}) {
  const tone = scoreTone(score);
  const c = TONE_CLASSES[tone];
  const toneLabel = tone === 'positive' ? 'Strong' : tone === 'warning' ? 'Moderate' : 'Watch';
  // Trend = change across the spark window (in score points).
  const delta = spark.length >= 2 ? spark[spark.length - 1] - spark[0] : 0;
  const sparkPoints = spark.length >= 2 ? spark : [score, score];
  return (
    <div>
      <MetricSpark label={label} value={`${Math.round(score)} / 100`} delta={delta} spark={sparkPoints} />
      <div className="flex items-center gap-1.5 mt-1">
        <span className={`text-[10px] px-1.5 py-0.5 rounded border font-medium ${c.badge}`}>{toneLabel}</span>
        <span className={`text-[10px] font-medium ${c.text}`}>{fmtPct(score)}</span>
        {caption && <span className="text-[10px] text-muted-foreground leading-tight">{caption}</span>}
      </div>
    </div>
  );
}

export function EvidenceStat({ icon: Icon, label, value }: { icon: typeof Database; label: string; value: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className="w-8 h-8 rounded bg-muted flex items-center justify-center text-muted-foreground flex-shrink-0">
        <Icon size={15} strokeWidth={1.75} />
      </span>
      <div>
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="text-sm font-medium text-foreground">{value}</p>
      </div>
    </div>
  );
}
