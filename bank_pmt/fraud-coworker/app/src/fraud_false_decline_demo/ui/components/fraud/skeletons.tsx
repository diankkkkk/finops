// Skeletons shaped like the final layouts (plan decision 19, the quality pass of 2026-11-06). Each one reserves the widths and
// spacing of the content it stands for, so the fade-in lands without a jump. Built from the kit's Skeleton; Waiting wraps one in
// the kit's Reveal, so it shows after 300 ms and the region carries aria-busy until the content lands.
import type { ReactNode } from "react";

import { Reveal, Skeleton } from "@/components/shell";

/** A region that waits: the kit's Reveal over a shaped skeleton. */
export function Waiting({ children }: { children: ReactNode }) {
  return <Reveal ready={false} fallback={children} />;
}

/** The routing proposal: the head, then the card with its rows, the segment table and the approval box. */
export function ProposalSkeleton() {
  return (
    <div className="ffd-skel" aria-hidden="true">
      <div className="ffd-skel-head">
        <div className="ffd-skel-titles">
          <Skeleton width={150} height={10} />
          <div className="ffd-skel-gap-lg"><Skeleton width="62%" height={28} /></div>
          <div className="ffd-skel-gap-sm"><Skeleton width="44%" height={28} /></div>
          <div className="ffd-skel-gap-md"><Skeleton width="46%" height={12} /></div>
        </div>
        <div className="ffd-skel-aside">
          <Skeleton width={190} height={40} radius={999} />
          <Skeleton width={130} height={28} radius={6} />
        </div>
      </div>
      <div className="ffd-card ffd-skel-card">
        <div className="ffd-skel-row"><Skeleton width="60%" height={12} /><Skeleton lines={3} height={14} /></div>
        <div className="ffd-skel-row"><Skeleton width="50%" height={12} /><Skeleton lines={2} height={14} /></div>
        <div className="ffd-skel-table">
          <div className="ffd-skel-tr ffd-skel-th"><Skeleton width="40%" height={10} /><Skeleton width="60%" height={10} /><Skeleton width="60%" height={10} /></div>
          {[0, 1, 2].map((i) => (
            <div key={i} className="ffd-skel-tr"><Skeleton lines={2} height={13} /><Skeleton lines={2} height={13} /><Skeleton lines={2} height={13} /></div>
          ))}
        </div>
        <div className="ffd-skel-row"><Skeleton width="55%" height={12} /><Skeleton lines={2} height={14} /></div>
        <div className="ffd-skel-row"><Skeleton width="45%" height={12} /><Skeleton lines={2} height={16} /></div>
        <div className="ffd-skel-approval">
          <Skeleton width={150} height={10} />
          <div className="ffd-skel-gap-md"><Skeleton width="62%" height={24} /></div>
          <div className="ffd-skel-gap-md"><Skeleton lines={2} height={13} /></div>
          <div className="ffd-skel-actions">
            <Skeleton width={190} height={42} radius={8} />
            <Skeleton width={150} height={42} radius={8} />
          </div>
        </div>
      </div>
    </div>
  );
}

/** The authorization feed: a header row and eight rows of the table. */
export function FeedSkeleton() {
  const widths = ["44%", "70%", "52%", "30%", "62%", "40%"];
  return (
    <div className="ffd-skel ffd-skel-feed" aria-hidden="true">
      <div className="ffd-skel-tr ffd-skel-th">{widths.map((w, i) => <Skeleton key={i} width={w} height={10} />)}</div>
      {Array.from({ length: 8 }, (_, r) => (
        <div key={r} className="ffd-skel-tr">
          {widths.map((w, i) => <Skeleton key={i} width={i === 1 ? "58%" : w} height={14} />)}
        </div>
      ))}
    </div>
  );
}

/** The comparison: the summary card (four figure columns, as the loaded tiles lay out), then the source table. */
export function ComparisonSkeleton() {
  return (
    <div className="ffd-skel" aria-hidden="true">
      <div className="ffd-card ffd-cohort ffd-skel-cohort">
        <Skeleton width="58%" height={12} />
        <div className="ffd-skel-fig-row">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="ffd-skel-fig">
              <Skeleton width="60%" height={12} />
              <div className="ffd-skel-gap-sm"><Skeleton width="50%" height={26} /></div>
              <div className="ffd-skel-gap-sm"><Skeleton lines={2} height={11} /></div>
            </div>
          ))}
        </div>
      </div>
      <div className="ffd-skel-matrix-head"><Skeleton lines={2} height={12} /></div>
      <div className="ffd-skel-toolbar">
        <Skeleton width={150} height={30} radius={8} />
        <Skeleton width={150} height={30} radius={8} />
        <Skeleton width={230} height={36} radius={8} />
      </div>
      <div className="ffd-card ffd-skel-card ffd-skel-compare">
        <div className="ffd-skel-tr ffd-skel-th">
          {[30, 40, 40, 40, 40, 40, 44].map((w, i) => <Skeleton key={i} width={`${w}%`} height={10} />)}
        </div>
        {Array.from({ length: 5 }, (_, r) => (
          <div key={r} className="ffd-skel-tr">
            {[70, 36, 36, 36, 36, 36, 50].map((w, i) => <Skeleton key={i} width={`${w}%`} height={14} />)}
          </div>
        ))}
      </div>
    </div>
  );
}

/** One transaction: the head (eyebrow, title, the one-line sub, the decision pill), then the case card: the verdict line, the
 *  rail rows (the loaded rail's label column and row heights: 22, 22, 42, 192, 241, 84 px), and the actions. */
export function AuthorizationSkeleton() {
  const rows: [number, ReactNode][] = [
    [22, <Skeleton width="78%" height={14} />],
    [22, <Skeleton width="60%" height={14} />],
    [42, <Skeleton lines={2} height={14} />],
    [192, <div className="ffd-skel-scores">{[0, 1, 2, 3].map((i) => (
      <div key={i} className="ffd-skel-score"><Skeleton width="55%" height={12} /><div className="ffd-skel-gap-sm"><Skeleton width="45%" height={26} /></div><div className="ffd-skel-gap-sm"><Skeleton lines={2} height={11} /></div></div>
    ))}</div>],
    [241, <div className="ffd-skel-stack-md">
      <Skeleton lines={2} height={14} />
      {[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} width={`${70 - i * 6}%`} height={12} />)}
    </div>],
    [84, <Skeleton lines={3} height={14} />],
  ];
  return (
    <div className="ffd-skel" aria-hidden="true">
      <div className="ffd-skel-head ffd-skel-head-case">
        <div className="ffd-skel-titles">
          <Skeleton width={150} height={10} />
          <div className="ffd-skel-gap-sm"><Skeleton width="46%" height={28} /></div>
          <div className="ffd-skel-gap-sm"><Skeleton width="38%" height={12} /></div>
        </div>
        <div className="ffd-skel-aside"><Skeleton width={76} height={22} radius={6} /></div>
      </div>
      <div className="ffd-card ffd-skel-card ffd-skel-case">
        <div className="ffd-skel-val" style={{ minHeight: 32 }}><Skeleton width="48%" height={20} /></div>
        <div className="ffd-skel-rail">
          {rows.map(([h, body], i) => (
            <div key={i} className="ffd-skel-rail-row">
              <div className="ffd-skel-val" style={{ minHeight: 14 }}><Skeleton width={84} height={11} /></div>
              <div className="ffd-skel-val" style={{ minHeight: h }}>{body}</div>
            </div>
          ))}
        </div>
        <div className="ffd-skel-actions ffd-skel-actions-case">
          <Skeleton width={230} height={36} radius={8} />
        </div>
      </div>
    </div>
  );
}

/** The dossier of one change: two version panels (before and after), each a small table. */
export function DossierSkeleton() {
  return (
    <div className="ffd-skel-dossier" aria-hidden="true">
      {[0, 1].map((p) => (
        <div key={p} className="ffd-card ffd-skel-card">
          <Skeleton width="30%" height={10} />
          <div className="ffd-skel-gap-md">
            {Array.from({ length: 4 }, (_, r) => (
              <div key={r} className="ffd-skel-tr"><Skeleton width="60%" height={13} /><Skeleton width="40%" height={13} /></div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
