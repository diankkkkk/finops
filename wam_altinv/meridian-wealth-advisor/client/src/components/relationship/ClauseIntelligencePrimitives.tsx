import { ExternalLink, Star } from 'lucide-react';
import { TONE_CLASSES } from './RelationshipPrimitives';
import { riskTone } from '../../lib/format';

export interface ClauseItem {
  clause_id: string;
  article: string;
  clause_type: string;
  clause_text: string;
  plain_english: string;
  page: number;
  lines: string;
  risk_level: string;
}

// ── Pure helpers (unit-tested) ──────────────────────────────────────────────

export function groupClausesByArticle(clauses: ClauseItem[]): Array<{ article: string; clauses: ClauseItem[] }> {
  const order: string[] = [];
  const map = new Map<string, ClauseItem[]>();
  for (const cl of clauses) {
    if (!map.has(cl.article)) {
      map.set(cl.article, []);
      order.push(cl.article);
    }
    map.get(cl.article)!.push(cl);
  }
  return order.map((article) => ({ article, clauses: map.get(article)! }));
}

export function clauseTypeTabs(clauses: ClauseItem[]): Array<{ label: string; count: number }> {
  const tabs: Array<{ label: string; count: number }> = [{ label: 'All Clauses', count: clauses.length }];
  const order: string[] = [];
  const counts = new Map<string, number>();
  for (const cl of clauses) {
    if (!counts.has(cl.clause_type)) {
      counts.set(cl.clause_type, 0);
      order.push(cl.clause_type);
    }
    counts.set(cl.clause_type, counts.get(cl.clause_type)! + 1);
  }
  for (const label of order) tabs.push({ label, count: counts.get(label)! });
  return tabs;
}

// ── Components ──────────────────────────────────────────────────────────────

export function RiskBadge({ level }: { level: string }) {
  const badge = TONE_CLASSES[riskTone(level)].badge;
  return <span className={`text-[10px] px-1.5 py-0.5 rounded border font-medium ${badge}`}>{level}</span>;
}

export function RiskRow({ label, level }: { label: string; level: string }) {
  const text = TONE_CLASSES[riskTone(level)].text;
  return (
    <div className="flex items-center justify-between py-1.5 border-b border-border last:border-0">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className={`text-xs font-medium ${text}`}>{level}</span>
    </div>
  );
}

export function ClauseCard({ clause, onViewEvidence }: { clause: ClauseItem; onViewEvidence?: () => void }) {
  return (
    <div className="min-w-0">
      <p className="text-xs leading-relaxed bg-amber-50 border border-amber-100 rounded px-2 py-1.5 text-foreground">
        {clause.clause_text}
      </p>
      <div className="flex items-center gap-2 mt-1.5 flex-wrap">
        <span className="text-[10px] px-1.5 py-0.5 rounded border font-medium bg-muted text-muted-foreground border-border">
          {clause.clause_type}
        </span>
        <RiskBadge level={clause.risk_level} />
        <span className="text-[10px] text-muted-foreground">
          Page {clause.page} • {clause.lines}
        </span>
      </div>
      <button
        type="button"
        onClick={onViewEvidence}
        className="mt-1 flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
      >
        View evidence <ExternalLink className="w-3 h-3" />
      </button>
    </div>
  );
}

export function RecommendationCTA({
  title,
  body,
  impact,
  estTime,
  onStart,
}: {
  title: string;
  body: string;
  impact: string;
  estTime: string;
  onStart?: () => void;
}) {
  return (
    <div className="rounded-lg border border-border p-3 space-y-2">
      <div className="flex items-center gap-1.5">
        <Star className="w-3.5 h-3.5 text-primary" />
        <p className="text-xs font-semibold text-foreground">Recommendation</p>
        <span className="text-[10px] text-muted-foreground">Best next action</span>
      </div>
      <p className="text-sm font-semibold text-foreground">{title}</p>
      <p className="text-xs text-muted-foreground leading-relaxed">{body}</p>
      <div className="flex items-center justify-between">
        <span className={`text-[10px] px-1.5 py-0.5 rounded border font-medium ${TONE_CLASSES.warning.badge}`}>
          {impact} Impact
        </span>
        <span className="text-[10px] text-muted-foreground">Est. time {estTime}</span>
      </div>
      <button
        type="button"
        onClick={onStart}
        className="w-full mt-1 flex items-center justify-center gap-1 text-xs font-medium bg-primary text-primary-foreground rounded px-3 py-2 hover:bg-primary/90 transition-colors"
      >
        Start recommendation <ExternalLink className="w-3 h-3" />
      </button>
    </div>
  );
}
