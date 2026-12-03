/**
 * Skeleton primitives for loading states.
 *
 * Used across consumption pages (Companies, /companies/[ticker], Markets,
 * Research, Assets) so the surface looks alive while data loads instead
 * of showing a spinner or blank panel. All primitives use the same
 * `animate-pulse` rhythm so multiple skeletons read as one coordinated
 * loader.
 */

import { type CSSProperties } from "react";

/** A single shimmer bar. Width can be any CSS value (px, %, etc). */
export function SkeletonBar({
  width = "100%",
  height = 12,
  className = "",
}: {
  width?: string | number;
  height?: string | number;
  className?: string;
}) {
  const style: CSSProperties = {
    width: typeof width === "number" ? `${width}px` : width,
    height: typeof height === "number" ? `${height}px` : height,
  };
  return (
    <div
      style={style}
      className={`bg-slate-200 rounded animate-pulse ${className}`}
    />
  );
}

/** A vertical stack of N text lines with varying widths. */
export function SkeletonText({
  lines = 3,
  className = "",
}: {
  lines?: number;
  className?: string;
}) {
  // Widths cycle so the block reads like real text (last line shorter).
  const widths = ["92%", "78%", "84%", "64%", "88%"];
  return (
    <div className={`space-y-1.5 ${className}`}>
      {Array.from({ length: lines }).map((_, i) => (
        <SkeletonBar key={i} width={widths[i % widths.length]} height={10} />
      ))}
    </div>
  );
}

/** A KPI-tile skeleton — label bar above a bigger value bar. */
export function SkeletonStat() {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-3">
      <SkeletonBar width="40%" height={9} />
      <div className="mt-2">
        <SkeletonBar width="60%" height={20} />
      </div>
      <div className="mt-1.5">
        <SkeletonBar width="50%" height={9} />
      </div>
    </div>
  );
}

/**
 * Skeleton for an inline agent tile — header bar + body lines + tiny
 * action stripe. Matches the AppAgentCard chrome so the page doesn't
 * shift when real tiles render in.
 */
export function SkeletonAgentTile() {
  return (
    <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
      <div className="h-0.5 w-full bg-slate-200" />
      <div className="px-4 pt-3 pb-2 flex items-center gap-2 border-b border-slate-100">
        <div className="h-7 w-7 rounded bg-slate-200 shrink-0 animate-pulse" />
        <div className="flex-1 min-w-0 space-y-1.5">
          <SkeletonBar width="40%" height={11} />
          <SkeletonBar width="65%" height={9} />
        </div>
      </div>
      <div className="px-4 py-3 space-y-1.5">
        <SkeletonBar width="92%" height={10} />
        <SkeletonBar width="84%" height={10} />
        <SkeletonBar width="64%" height={10} />
      </div>
    </div>
  );
}

/** Table row skeleton — N cells of varying widths. */
export function SkeletonRow({ cols = 5 }: { cols?: number }) {
  const widths = ["45%", "70%", "55%", "40%", "60%", "50%", "80%"];
  return (
    <tr className="border-b border-slate-100">
      {Array.from({ length: cols }).map((_, i) => (
        <td key={i} className="px-2 py-2">
          <SkeletonBar width={widths[i % widths.length]} height={10} />
        </td>
      ))}
    </tr>
  );
}

/** A SectionCard-shaped skeleton with a title and body lines. */
export function SkeletonCard({
  bodyLines = 3,
  height,
}: {
  bodyLines?: number;
  height?: number;
}) {
  return (
    <div
      className="border border-slate-200 rounded-md bg-white p-4"
      style={height ? { minHeight: height } : undefined}
    >
      <div className="flex items-center justify-between mb-3">
        <SkeletonBar width="35%" height={12} />
        <SkeletonBar width={56} height={10} />
      </div>
      <SkeletonText lines={bodyLines} />
    </div>
  );
}

/** A horizontal pill row (used for filter chips). */
export function SkeletonChipRow({ chips = 6 }: { chips?: number }) {
  const widths = [60, 80, 56, 92, 72, 64, 88, 68];
  return (
    <div className="flex flex-wrap gap-1.5">
      {Array.from({ length: chips }).map((_, i) => (
        <SkeletonBar key={i} width={widths[i % widths.length]} height={22} />
      ))}
    </div>
  );
}
