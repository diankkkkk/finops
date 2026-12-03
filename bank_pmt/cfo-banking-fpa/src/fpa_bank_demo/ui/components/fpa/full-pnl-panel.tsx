/**
 * Full P&L: Plan (annual budget), Forecast (monthly FP&A refresh), Actual, variance vs plan, AI “why” column.
 *
 * Rows are clickable when a driver mapping exists in `pnl-driver-map.ts` — clicking
 * navigates the page to vs Key Assumptions filtered to that line item's drivers.
 */
import { Fragment, useMemo } from "react";
import { ChevronRight } from "lucide-react";
import {
  getPnlDriverRows,
  ragForSummaryVariance,
  resolveCanonicalDrillKey,
  summaryKindForCanonical,
  type PnlDrillRow,
  type RagTone,
} from "@/components/fpa/pnl-drilldown-data";
import { isPnlLineDrillable } from "@/components/fpa/pnl-driver-map";
import type { PnlLine } from "@/lib/fpa-api";
import { formatUsdCompact } from "@/lib/fpa-format";
import { cn } from "@/lib/utils";

function lineItemFromRow(row: PnlLine): string {
  const raw = row.line_item ?? row.lineItem;
  if (raw == null) return "";
  return typeof raw === "string" ? raw : String(raw);
}

function ragClass(tone: RagTone): string {
  switch (tone) {
    case "green":
      return "text-emerald-700 dark:text-emerald-400 font-semibold tabular-nums";
    case "amber":
      return "text-amber-700 dark:text-amber-300 font-semibold tabular-nums";
    case "red":
      return "text-red-700 dark:text-red-400 font-semibold tabular-nums";
    default:
      return "text-foreground/90 tabular-nums";
  }
}

function planCellClass(tone: RagTone | undefined): string {
  if (tone === "red" || tone === "green") return cn(ragClass(tone), "opacity-95");
  return "text-muted-foreground tabular-nums";
}

/** Illustrative annualization: MTD flow lines × 12 (demo only) — only for Actual/Forecast. */
function scaleUsd(v: number, annual: boolean): number {
  return annual ? v * 12 : v;
}

/** Plan annual is held fixed (annual budget) — never scaled by ×12. */
function planForView(row: PnlLine, annual: boolean): number {
  if (!annual) return row.plan_usd;
  // Prefer explicit plan_annual_usd; fall back to MTD if unset (defensive).
  return row.plan_annual_usd && row.plan_annual_usd !== 0
    ? row.plan_annual_usd
    : row.plan_usd;
}

const headerGrid =
  "grid w-full min-w-[720px] grid-cols-[minmax(0,1.5fr)_minmax(4.5rem,0.9fr)_minmax(4.5rem,0.9fr)_minmax(4.5rem,0.9fr)_minmax(3.5rem,0.7fr)_minmax(8rem,1.2fr)] gap-x-2 sm:gap-x-3 items-center px-2 py-2.5 text-sm sm:px-4 sm:py-3";

const summaryGrid = headerGrid;
const driverGrid =
  "grid w-full min-w-[720px] grid-cols-[minmax(0,1.5fr)_minmax(4.5rem,0.9fr)_minmax(4.5rem,0.9fr)_minmax(4.5rem,0.9fr)_minmax(3.5rem,0.7fr)_minmax(8rem,1.2fr)] gap-x-2 sm:gap-x-3 items-center border-t border-border/50 px-2 py-2.5 pl-3 text-xs sm:px-4 sm:pl-5";

export function FullPnlPanel({
  rows,
  isLoading,
  isError,
  periodGrain,
  onLineItemClick,
}: {
  rows: PnlLine[] | undefined;
  isLoading: boolean;
  isError: boolean;
  periodGrain: "month" | "annual";
  /** Click handler for drillable summary rows — navigates to vs Key Assumptions filtered. */
  onLineItemClick?: (lineItem: string) => void;
}) {
  const annual = periodGrain === "annual";
  const sortedRows = useMemo(() => {
    const list = [...(rows ?? [])];
    list.sort((a, b) => {
      const ao = typeof a.display_order === "number" ? a.display_order : Number(a.display_order);
      const bo = typeof b.display_order === "number" ? b.display_order : Number(b.display_order);
      const na = Number.isFinite(ao) ? ao : 0;
      const nb = Number.isFinite(bo) ? bo : 0;
      return na - nb;
    });
    return list;
  }, [rows]);

  return (
    <div className="space-y-3">
      <p className="text-xs text-muted-foreground max-w-3xl">
        <strong className="text-foreground font-medium">Plan</strong> is the annual budget set once;{" "}
        <strong className="text-foreground font-medium">Forecast</strong> is the monthly FP&amp;A refresh.{" "}
        {onLineItemClick && (
          <span>
            <strong className="text-sky-700 dark:text-sky-300 font-medium">Click any line</strong> to drill
            into the assumptions driving its variance.{" "}
          </span>
        )}
        {annual && (
          <span className="text-amber-700 dark:text-amber-200/90">
            Annual view: Actual & Forecast shown as illustrative 12× MTD run-rate; Plan column is the locked annual budget.
          </span>
        )}
      </p>

      {isError && (
        <p className="text-sm text-destructive rounded-lg border border-destructive/35 bg-destructive/10 px-4 py-3">
          Could not load P&amp;L data.
        </p>
      )}

      <div className="rounded-xl border border-border/90 overflow-x-auto shadow-md ring-1 ring-white/[0.04] dark:shadow-black/40">
        <div
          className={cn(
            headerGrid,
            "bg-gradient-to-r from-sky-500/12 via-teal-500/8 to-brass/10 text-left text-[10px] font-semibold uppercase tracking-wide text-muted-foreground",
          )}
        >
          <span>Line item</span>
          <span className="text-right">Actual</span>
          <span className="text-right">Plan</span>
          <span className="text-right">Forecast</span>
          <span className="text-right">Var %</span>
          <span className="text-left">AI insight (why)</span>
        </div>

        <div>
          {isLoading && (
            <div className="border-b border-border/60 px-4 py-6 text-muted-foreground">Loading P&amp;L…</div>
          )}

          {!isLoading && !isError && (rows?.length ?? 0) === 0 && (
            <div className="border-b border-border/60 px-4 py-6 text-muted-foreground">
              No P&amp;L rows for this LoB. Demo data is under{" "}
              <strong className="text-foreground font-normal">Credit Card</strong>.
            </div>
          )}

          {sortedRows.map((row, idx) => {
            const label = lineItemFromRow(row);
            const rowKind = row.kind ?? "row";

            // Section header — full-width muted all-caps row.
            if (rowKind === "section_header") {
              return (
                <Fragment key={`hdr-${row.display_order}-${idx}`}>
                  <div className="border-b border-border/60 bg-muted/[0.04]">
                    <div className="px-4 py-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-muted-foreground/80">
                      {label}
                    </div>
                  </div>
                </Fragment>
              );
            }

            const detailRows = getPnlDriverRows(label, row.display_order, idx);
            const canon = resolveCanonicalDrillKey(label, row.display_order);
            const kind = summaryKindForCanonical(canon);
            const sumRag = ragForSummaryVariance(kind, row.variance_pct);
            const fc = row.forecast_usd ?? row.plan_usd;
            const da = scaleUsd(row.actual_usd, annual);
            const dp = planForView(row, annual);
            const df = scaleUsd(fc, annual);

            // Subtotal row — bold/emphasized with top border.
            if (rowKind === "subtotal") {
              return (
                <Fragment key={`sub-${label}-${row.display_order}-${idx}`}>
                  <div className="border-b border-border/60 border-t-2 border-t-sky-500/40 bg-sky-500/[0.04]">
                    <div
                      className={cn(
                        summaryGrid,
                        "font-display font-semibold text-foreground",
                      )}
                    >
                      <span className="min-w-0">{label || "—"}</span>
                      <span className={cn("text-right text-base", ragClass(sumRag))}>{formatUsdCompact(da)}</span>
                      <span className="text-right text-base tabular-nums text-foreground/95">{formatUsdCompact(dp)}</span>
                      <span className="text-right text-base tabular-nums text-sky-700 dark:text-sky-200">{formatUsdCompact(df)}</span>
                      <span className={cn("text-right", ragClass(sumRag))}>
                        {row.variance_pct >= 0 ? "+" : ""}
                        {row.variance_pct.toFixed(2)}%
                      </span>
                      <span className="text-left text-[11px] leading-snug text-muted-foreground line-clamp-3">
                        {row.ai_insight_why || "—"}
                      </span>
                    </div>
                  </div>
                </Fragment>
              );
            }

            const drillable = isPnlLineDrillable(label) && !!onLineItemClick;
            const handleClick = drillable
              ? () => onLineItemClick?.(label)
              : undefined;

            return (
              <Fragment key={`${row.lob}-${label}-${row.display_order}-${idx}`}>
                <div className="border-b border-border/60">
                  <div
                    onClick={handleClick}
                    role={drillable ? "button" : undefined}
                    tabIndex={drillable ? 0 : undefined}
                    onKeyDown={
                      drillable
                        ? (e) => {
                            if (e.key === "Enter" || e.key === " ") {
                              e.preventDefault();
                              handleClick?.();
                            }
                          }
                        : undefined
                    }
                    title={drillable ? `Investigate drivers of ${label}` : undefined}
                    className={cn(
                      summaryGrid,
                      "border-l-4 border-l-sky-500/70 bg-muted/[0.06] font-medium text-foreground",
                      drillable &&
                        "cursor-pointer transition-colors hover:bg-sky-500/[0.08] hover:border-l-sky-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500/60",
                    )}
                  >
                    <span className="min-w-0 inline-flex items-center gap-1.5">
                      <span className="truncate">{label || "—"}</span>
                      {drillable && (
                        <ChevronRight
                          className="h-3.5 w-3.5 shrink-0 text-sky-700 dark:text-sky-300/80 opacity-60 group-hover:opacity-100"
                          aria-hidden
                        />
                      )}
                    </span>
                    <span className={cn("text-right", ragClass(sumRag))}>{formatUsdCompact(da)}</span>
                    <span className="text-right tabular-nums text-muted-foreground">{formatUsdCompact(dp)}</span>
                    <span className="text-right tabular-nums text-sky-700 dark:text-sky-200/90">{formatUsdCompact(df)}</span>
                    <span className={cn("text-right", ragClass(sumRag))}>
                      {row.variance_pct >= 0 ? "+" : ""}
                      {row.variance_pct.toFixed(2)}%
                    </span>
                    <span className="text-left text-[11px] leading-snug text-muted-foreground line-clamp-3">
                      {row.ai_insight_why || "—"}
                    </span>
                  </div>

                  {detailRows.length > 0 && (
                    <div className="border-l-2 border-l-teal-500/40 bg-teal-500/[0.06] dark:bg-teal-950/25">
                      <p className="px-4 pt-2 pb-1 text-[10px] font-semibold uppercase tracking-wide text-teal-700/90 dark:text-teal-300/90">
                        Drivers &amp; detail
                      </p>
                      {detailRows.map((d: PnlDrillRow) => {
                        const base = d.tone;
                        const aTone = d.actualTone ?? base;
                        const pTone = d.planTone;
                        const vTone = d.varianceTone ?? base;
                        return (
                          <div
                            key={`${row.lob}-${label}-${d.label}`}
                            className={cn(
                              driverGrid,
                              "text-foreground/90 last:border-b-0 dark:text-foreground/85",
                            )}
                          >
                            <span className="leading-snug text-muted-foreground">{d.label}</span>
                            <span className={cn("text-right", ragClass(aTone))}>{d.actual}</span>
                            <span className={cn("text-right", planCellClass(pTone))}>{d.plan}</span>
                            <span className="text-right text-muted-foreground/80">—</span>
                            <span className={cn("text-right", ragClass(vTone))}>{d.variance}</span>
                            <span />
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </Fragment>
            );
          })}
        </div>
      </div>
    </div>
  );
}
