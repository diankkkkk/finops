"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowRight, Star } from "lucide-react";
import { SkeletonBar, SkeletonRow } from "@/components/helix/skeleton";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { AppAgentCard } from "@/components/helix/app-agent-card";
import { usePersona } from "@/components/helix/persona-context";
import {
  fetchAllCompanies,
  formatChange,
  formatMktCap,
  type CompanyRow,
} from "@/lib/companies-data";

export default function CompaniesPage() {
  return (
    <Suspense fallback={null}>
      <CompaniesPageInner />
    </Suspense>
  );
}

function CompaniesPageInner() {
  const { persona } = usePersona();
  const params = useSearchParams();
  const [rows, setRows] = useState<CompanyRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  // Sector can be seeded from a `?sector=` URL param so deep links from the
  // Next Steps agent (e.g., "See the IT subset") arrive pre-filtered.
  const initialSector = params.get("sector");
  const [sector, setSector] = useState<string | null>(initialSector);
  // `?view=watchlist` flips the page into per-persona watchlist mode.
  const view = params.get("view") === "watchlist" ? "watchlist" : "all";
  const [sortBy, setSortBy] = useState<keyof CompanyRow>("mkt_cap_usd_b");
  // Pagination — the universe is ~500 names post-reseed; rendering all
  // rows at once is fine functionally but introduces a perceptible
  // first-paint stall and a heavy <tbody>. 50/page keeps the DOM small.
  const PAGE_SIZE = 50;
  const [page, setPage] = useState(1);

  // Keep state in sync if the URL param changes (e.g., user clicks another
  // Next Steps link from inside the dock without leaving the page).
  useEffect(() => {
    const next = params.get("sector");
    if (next !== sector) setSector(next);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    fetchAllCompanies()
      .then((r) => {
        if (!cancelled) setRows(r);
      })
      .catch((e) => {
        if (!cancelled) setErr(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Watchlist filter: when view=watchlist, restrict rows to the persona's
  // curated ticker list BEFORE sector + sort filters apply.
  const watchSet = useMemo(() => new Set(persona.watchlist), [persona.watchlist]);
  // The "scope" for chip counts + sector listing: watchlist subset in
  // watchlist mode, full universe otherwise. Without this, watchlist mode
  // shows chips for sectors with no watchlist tickers (dead clicks) and
  // mis-counts.
  const scopedRows = useMemo(
    () => (view === "watchlist" ? rows.filter((r) => watchSet.has(r.ticker)) : rows),
    [rows, view, watchSet],
  );
  const sectors = useMemo(() => Array.from(new Set(scopedRows.map((r) => r.sector))).sort(), [scopedRows]);

  // Auto-clear sector if the user switches into watchlist mode and the
  // previously selected sector no longer has any watchlist tickers.
  useEffect(() => {
    if (sector && !sectors.includes(sector)) setSector(null);
  }, [sectors, sector]);

  const visible = useMemo(() => {
    const sectorFiltered = sector ? scopedRows.filter((r) => r.sector === sector) : scopedRows;
    const sorted = [...sectorFiltered].sort((a, b) => {
      const av = (a as Record<string, unknown>)[sortBy as string];
      const bv = (b as Record<string, unknown>)[sortBy as string];
      if (typeof av === "number" && typeof bv === "number") return bv - av;
      return String(av).localeCompare(String(bv));
    });
    return sorted;
  }, [scopedRows, sector, sortBy]);

  // Reset to page 1 whenever the underlying filter/sort changes so the
  // user never lands on an empty page after narrowing the result set.
  useEffect(() => {
    setPage(1);
  }, [sector, sortBy, view]);

  const pageCount = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  const pageStart = (page - 1) * PAGE_SIZE;
  const pageEnd = Math.min(pageStart + PAGE_SIZE, visible.length);
  const visiblePaged = useMemo(
    () => visible.slice(pageStart, pageEnd),
    [visible, pageStart, pageEnd],
  );

  // Tickers the persona watches but that aren't in the loaded universe — show
  // as a small footnote so they know the universe doesn't cover them yet.
  const missing = useMemo(() => {
    if (view !== "watchlist" || rows.length === 0) return [];
    const universe = new Set(rows.map((r) => r.ticker));
    return persona.watchlist.filter((t) => !universe.has(t));
  }, [view, rows, persona.watchlist]);

  // Compact projection — MAS sees enough to synthesize without dumping the
  // full 40 rows × 28 columns into the prompt.
  const pageContext = useMemo(
    () => ({
      view: view === "watchlist" ? "companies-watchlist" : "companies-list",
      mode: view,
      watchlist_tickers: view === "watchlist" ? persona.watchlist : undefined,
      sector_filter: sector,
      visible_count: visible.length,
      sectors_present: sectors,
      catalog_summary: visible.slice(0, 20).map((r) => ({
        ticker: r.ticker,
        name: r.name,
        sector: r.sector,
        sub_industry: r.sub_industry,
        mkt_cap_usd_b: r.mkt_cap_usd_b,
        factor_quality: r.factor_quality,
        factor_momentum: r.factor_momentum,
        esg_letter: r.esg_letter,
        climate_letter: r.climate_letter,
        pct_chg_ytd: r.pct_chg_ytd,
      })),
    }),
    [visible, sectors, sector, view, persona.watchlist],
  );

  const subject =
    view === "watchlist"
      ? `${persona.firstName}'s watchlist (${visible.length} companies)`
      : sector
        ? `the ${sector} subset of the S&P 500 (${visible.length} companies)`
        : `the S&P 500 enriched universe (${rows.length} companies across ${sectors.length} sectors)`;

  const breadcrumb =
    view === "watchlist"
      ? [{ label: "Companies", href: "/companies" }, { label: "Watchlist" }]
      : [{ label: "Companies" }];
  const title = view === "watchlist" ? "Watchlist" : "Companies";
  const blurb =
    view === "watchlist"
      ? `Your tracked tickers from the enriched S&P 500 universe — factor exposures, ESG, holders, and live signals.`
      : "S&P 500 constituents enriched with factor exposures (quality / momentum / value / low-vol), ESG + climate scores, top institutional holders, and live signal feeds.";

  return (
      <ModulePage
        breadcrumb={breadcrumb}
        title={title}
        blurb={blurb}
        toolbar={<WhyDatabricks sectionId="companies-catalog" />}
      >
        {/* View toggle: All companies vs Watchlist */}
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <div className="bg-white border border-slate-200 rounded-md p-1 inline-flex gap-1">
            <Link
              href="/companies"
              className={`px-3 py-1.5 rounded text-[12px] font-medium transition-all ${
                view === "all"
                  ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
                  : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
              }`}
            >
              All companies
            </Link>
            <Link
              href="/companies?view=watchlist"
              className={`px-3 py-1.5 rounded text-[12px] font-medium transition-all inline-flex items-center gap-1.5 ${
                view === "watchlist"
                  ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
                  : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
              }`}
            >
              <Star className="h-3 w-3" />
              {persona.firstName}&apos;s watchlist ({persona.watchlist.length})
            </Link>
          </div>
          {view === "watchlist" && (
            <span className="text-[11.5px] text-slate-500 italic">
              Curated for your role: {persona.focusAreas.slice(0, 2).join(" · ")}
            </span>
          )}
        </div>
        {/* AI agent row — Profiler, Movers, Next Steps. */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-5">
          <AppAgentCard
            index={0}
            agentId="profiler"
            subject={subject}
            pageContext={pageContext}
            pathname="/companies"
            refreshKey={`${view}:${sector ?? "all"}`}
          />
          <AppAgentCard
            index={1}
            agentId="movers"
            subject={subject}
            pageContext={pageContext}
            pathname="/companies"
            refreshKey={`${view}:${sector ?? "all"}`}
          />
          <AppAgentCard
            index={2}
            agentId="next-steps"
            subject={subject}
            pageContext={pageContext}
            pathname="/companies"
            refreshKey={`${view}:${sector ?? "all"}`}
          />
        </div>

        {/* Sector filter — chips are scoped to the current view so watchlist
            mode only shows sectors with hits and counts reflect the subset. */}
        <div className="mb-3 flex flex-wrap items-center gap-1.5">
          <FilterChip
            active={sector === null}
            onClick={() => setSector(null)}
            label={view === "watchlist" ? "All sectors" : "All sectors"}
            count={scopedRows.length}
          />
          {sectors.map((s) => (
            <FilterChip
              key={s}
              active={sector === s}
              onClick={() => setSector(s)}
              label={s}
              count={scopedRows.filter((r) => r.sector === s).length}
            />
          ))}
        </div>

        <SectionCard>
          {loading && (
            <div className="border border-slate-200 rounded overflow-hidden">
              <table className="w-full text-[12px] border-collapse">
                <thead className="bg-slate-50">
                  <tr className="text-left">
                    {Array.from({ length: 7 }).map((_, i) => (
                      <th key={i} className="px-2 py-2">
                        <SkeletonBar width={`${50 + (i % 3) * 15}%`} height={9} />
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Array.from({ length: 12 }).map((_, i) => (
                    <SkeletonRow key={i} cols={7} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {err && (
            <div className="py-4 text-[12.5px] text-rose-700">
              Couldn&apos;t load companies: {err}
            </div>
          )}
          {!loading && !err && visible.length === 0 && view === "watchlist" && (
            <div className="py-8 text-center text-[12.5px] text-slate-500">
              None of the tickers in your watchlist are in the loaded universe yet.{" "}
              <Link href="/companies" className="text-[color:var(--brand-topbar)] hover:underline">
                Browse all companies →
              </Link>
            </div>
          )}
          {!loading && !err && visible.length > 0 && (
            <>
              <CompaniesTable rows={visiblePaged} sortBy={sortBy} onSortChange={setSortBy} />
              {pageCount > 1 && (
                <Pagination
                  page={page}
                  pageCount={pageCount}
                  pageStart={pageStart}
                  pageEnd={pageEnd}
                  total={visible.length}
                  onPage={setPage}
                />
              )}
            </>
          )}
          {view === "watchlist" && missing.length > 0 && (
            <p className="mt-3 text-[11.5px] text-slate-500">
              Not yet covered in this universe:{" "}
              <span className="font-mono">{missing.join(", ")}</span>
            </p>
          )}
        </SectionCard>
      </ModulePage>
  );
}

function FilterChip({
  active,
  label,
  count,
  onClick,
}: {
  active: boolean;
  label: string;
  count: number;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[12px] border transition-colors ${
        active
          ? "border-[color:var(--brand-topbar)] bg-blue-50 text-[color:var(--brand-topbar)] font-medium"
          : "border-slate-300 bg-white text-slate-700 hover:border-slate-400"
      }`}
    >
      <span>{label}</span>
      <span
        className={`inline-flex items-center justify-center min-w-[18px] h-[16px] px-1 rounded-full text-[10px] font-semibold ${
          active ? "bg-[color:var(--brand-topbar)] text-white" : "bg-slate-100 text-slate-600"
        }`}
      >
        {count}
      </span>
    </button>
  );
}

function Pagination({
  page,
  pageCount,
  pageStart,
  pageEnd,
  total,
  onPage,
}: {
  page: number;
  pageCount: number;
  pageStart: number;
  pageEnd: number;
  total: number;
  onPage: (p: number) => void;
}) {
  return (
    <div className="mt-3 flex items-center justify-between gap-3 text-[11.5px]">
      <div className="text-slate-500">
        Showing <span className="font-mono text-slate-700">{pageStart + 1}</span>–
        <span className="font-mono text-slate-700">{pageEnd}</span> of{" "}
        <span className="font-mono text-slate-700">{total}</span>
      </div>
      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={() => onPage(Math.max(1, page - 1))}
          disabled={page === 1}
          className="inline-flex items-center px-2 py-1 rounded border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          ← Prev
        </button>
        <span className="px-2 text-slate-600">
          Page <span className="font-mono text-slate-900">{page}</span> of{" "}
          <span className="font-mono text-slate-900">{pageCount}</span>
        </span>
        <button
          type="button"
          onClick={() => onPage(Math.min(pageCount, page + 1))}
          disabled={page === pageCount}
          className="inline-flex items-center px-2 py-1 rounded border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          Next →
        </button>
      </div>
    </div>
  );
}

function CompaniesTable({
  rows,
  sortBy,
  onSortChange,
}: {
  rows: CompanyRow[];
  sortBy: keyof CompanyRow;
  onSortChange: (s: keyof CompanyRow) => void;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[12.5px]">
        <thead>
          <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
            <SortableTh col="ticker"          label="Ticker"   active={sortBy} onClick={onSortChange} />
            <SortableTh col="name"            label="Name"     active={sortBy} onClick={onSortChange} />
            <SortableTh col="sector"          label="Sector"   active={sortBy} onClick={onSortChange} />
            <SortableTh col="mkt_cap_usd_b"   label="Mkt cap"  active={sortBy} onClick={onSortChange} right />
            <SortableTh col="last_close"      label="Close"    active={sortBy} onClick={onSortChange} right />
            <SortableTh col="pct_chg_1d"      label="1d"       active={sortBy} onClick={onSortChange} right />
            <SortableTh col="pct_chg_ytd"     label="YTD"      active={sortBy} onClick={onSortChange} right />
            <SortableTh col="esg_letter"      label="ESG"      active={sortBy} onClick={onSortChange} />
            <SortableTh col="climate_letter"  label="Climate"  active={sortBy} onClick={onSortChange} />
            <SortableTh col="factor_quality"  label="Quality"  active={sortBy} onClick={onSortChange} right />
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const day = formatChange(r.pct_chg_1d);
            const ytd = formatChange(r.pct_chg_ytd);
            return (
              <tr key={r.ticker} className="border-b border-slate-100 hover:bg-slate-50">
                <td className="py-2 pr-3">
                  <Link
                    href={`/companies/${r.ticker}`}
                    className="font-mono font-semibold text-[color:var(--brand-topbar)] hover:underline"
                  >
                    {r.ticker}
                  </Link>
                </td>
                <td className="py-2 pr-3 text-slate-800">
                  <div className="truncate max-w-[18rem]">{r.name}</div>
                  <div className="text-[10.5px] text-slate-500 truncate max-w-[18rem]">{r.sub_industry}</div>
                </td>
                <td className="py-2 pr-3 text-slate-700">{r.sector}</td>
                <td className="py-2 pr-3 text-right font-mono text-slate-800">{formatMktCap(r.mkt_cap_usd_b)}</td>
                <td className="py-2 pr-3 text-right font-mono text-slate-800">{r.last_close != null ? `$${r.last_close.toFixed(2)}` : "—"}</td>
                <td className={`py-2 pr-3 text-right font-mono ${day.tone === "up" ? "text-emerald-700" : day.tone === "down" ? "text-rose-700" : "text-slate-600"}`}>
                  {day.label}
                </td>
                <td className={`py-2 pr-3 text-right font-mono ${ytd.tone === "up" ? "text-emerald-700" : ytd.tone === "down" ? "text-rose-700" : "text-slate-600"}`}>
                  {ytd.label}
                </td>
                <td className="py-2 pr-3"><EsgBadge letter={r.esg_letter} /></td>
                <td className="py-2 pr-3"><ClimateBadge letter={r.climate_letter} /></td>
                <td className="py-2 pr-3 text-right font-mono text-slate-800">
                  {r.factor_quality != null ? `${r.factor_quality >= 0 ? "+" : ""}${r.factor_quality.toFixed(2)}σ` : "—"}
                </td>
                <td className="py-2 pl-1 text-right">
                  <Link
                    href={`/companies/${r.ticker}`}
                    className="text-slate-400 hover:text-[color:var(--brand-topbar)] inline-flex items-center"
                    aria-label={`Open ${r.ticker}`}
                  >
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function SortableTh({
  col,
  label,
  active,
  onClick,
  right,
}: {
  col: keyof CompanyRow;
  label: string;
  active: keyof CompanyRow;
  onClick: (c: keyof CompanyRow) => void;
  right?: boolean;
}) {
  const isActive = active === col;
  return (
    <th className={`py-2 pr-3 ${right ? "text-right" : "text-left"} ${isActive ? "text-[color:var(--brand-topbar)]" : ""}`}>
      <button
        type="button"
        onClick={() => onClick(col)}
        className="hover:text-slate-900 transition-colors"
      >
        {label}
        {isActive && <span className="ml-0.5">↓</span>}
      </button>
    </th>
  );
}

function EsgBadge({ letter }: { letter: string | null | undefined }) {
  if (!letter) return <span className="text-slate-400">—</span>;
  const positive = ["AAA", "AA", "A"].includes(letter);
  const neutral = ["BBB", "BB"].includes(letter);
  const cls = positive
    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
    : neutral
      ? "bg-slate-50 text-slate-700 border-slate-200"
      : "bg-rose-50 text-rose-700 border-rose-200";
  return (
    <span className={`inline-flex items-center font-mono text-[10.5px] font-semibold px-1.5 py-[1px] rounded border ${cls}`}>
      {letter}
    </span>
  );
}

function ClimateBadge({ letter }: { letter: string | null | undefined }) {
  if (!letter) return <span className="text-slate-400">—</span>;
  const positive = ["A", "B"].includes(letter);
  const neutral = letter === "C";
  const cls = positive
    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
    : neutral
      ? "bg-slate-50 text-slate-700 border-slate-200"
      : "bg-rose-50 text-rose-700 border-rose-200";
  return (
    <span className={`inline-flex items-center font-mono text-[10.5px] font-semibold px-1.5 py-[1px] rounded border ${cls}`}>
      {letter}
    </span>
  );
}
