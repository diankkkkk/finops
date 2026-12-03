/**
 * Delivery VP — Strategic reviews. Decision threads spanning quarters, each
 * keeping its evidence / options / decision state. Mirrors the screenshot.
 */
// (VP_REVIEWS / ReviewRow inlined at the bottom of this file)

const STATUS_STYLE: Record<ReviewRow['status'], string> = {
  ACTIVE: 'bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]',
  PAUSED: 'bg-[var(--warning-subtle)] text-[var(--warning-subtle-foreground)]',
  CONCLUDED: 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]',
  CLOSED: 'bg-muted text-muted-foreground',
};

export function StrategicReviewsView() {
  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10">
        <div className="mb-5">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--severity-danger)] mb-1">
            Strategic Reviews
          </div>
          <h1 className="display text-4xl font-semibold tracking-tight text-foreground">
            Decisions in Flight
          </h1>
          <p className="text-muted-foreground max-w-2xl mt-2">
            Reviews span quarters and stakeholders. Each keeps its evidence,
            options and decision state, and tracks what was handed down for
            execution.
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-[var(--severity-danger)] text-white text-[11px] uppercase tracking-[0.1em]">
                  <th className="text-left font-semibold px-4 py-2.5">Review</th>
                  <th className="text-center font-semibold px-4 py-2.5">Status</th>
                  <th className="text-right font-semibold px-4 py-2.5">Confidence</th>
                  <th className="text-left font-semibold px-4 py-2.5">Handed down</th>
                  <th className="text-left font-semibold px-4 py-2.5">People</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {VP_REVIEWS.map((r) => (
                  <tr key={r.review} className="hover:bg-muted/40">
                    <td className="px-4 py-3.5">
                      <div className="font-medium text-foreground">{r.review}</div>
                      {r.sub && <div className="text-[11px] text-muted-foreground">{r.sub}</div>}
                    </td>
                    <td className="px-4 py-3.5 text-center">
                      <span className={`inline-block px-2.5 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider ${STATUS_STYLE[r.status]}`}>
                        {r.status}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">{r.confidence}%</td>
                    <td className="px-4 py-3.5 text-muted-foreground">{r.handedDown}</td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-1">
                        {r.people.map((p, i) => (
                          <span
                            key={i}
                            className="size-6 rounded-full flex items-center justify-center text-[9px] font-semibold bg-foreground text-background"
                          >
                            {p}
                          </span>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <p className="text-xs text-muted-foreground mt-3">
          Handed-down decisions stay linked to the practice-manager execution
          thread, so the outcome comes back to this review.
        </p>
      </div>
    </div>
  );
}

// --- archived from vpData.ts (scripted, not in source data) ---
export type ReviewRow = {
  review: string;
  sub: string;
  status: 'ACTIVE' | 'PAUSED' | 'CONCLUDED' | 'CLOSED';
  confidence: number;
  handedDown: string;
  people: string[];
};

export const VP_REVIEWS: ReviewRow[] = [
  { review: 'Blended margin erosion – HLS and FS', sub: '3 strategic paths, decision due before 14 Sep', status: 'ACTIVE', confidence: 82, handedDown: 'Q3 decision', people: ['IM', 'C', 'CS'] },
  { review: 'Senior-talent concentration risk', sub: 'awaiting Q3 attrition data', status: 'PAUSED', confidence: 76, handedDown: '5d ago', people: ['IM'] },
  { review: 'Onshore capacity and investment plan FY27', sub: '', status: 'CONCLUDED', confidence: 88, handedDown: '4 practice leads', people: ['IM', '+3'] },
  { review: 'Retail practice – restructure or exit', sub: '', status: 'CONCLUDED', confidence: 69, handedDown: 'Retail lead', people: ['IM'] },
  { review: 'Tooling consolidation across practices', sub: '', status: 'CLOSED', confidence: 48, handedDown: '—', people: ['IM'] },
];
