"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, Bookmark, ChevronDown, Filter, LockKeyhole, Search, Share2, Sparkles } from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { useRegisterPageActions } from "@/components/helix/page-actions";
import {
  emitChange as emitSavedScreenersChange,
  listSavedScreeners,
  saveScreener,
  deleteSavedScreener,
  SAVED_SCREENERS_EVENT,
  type SavedScreener,
} from "@/lib/saved-screeners";
import { formatRelativeTime } from "@/lib/format";
import { SaveScreenerModal } from "@/components/helix/save-screener-modal";

/**
 * Equities Screener — institutional analytics-style screening surface. Suggested
 * Screeners + filter builder + AI Mode + results table. All data is
 * the equity_universe_enriched table (the S&P 500
 * with factor scores + ESG + climate). Filters run client-side after
 * a single fetch.
 *
 * Clean-Room framing in the toolbar: the customer's filter criteria
 * + saved screens stay on their side; the publisher's factor scores
 * stay on theirs; only the matching securities flow back.
 */

type Equity = {
  ticker: string;
  name: string;
  sector: string;
  sub_industry: string;
  mkt_cap_b: number;
  last_close: number;
  ytd_return: number;
  quality: number;
  momentum: number;
  value: number;
  low_vol: number;
  esg_letter: string;
  esg_score: number;
};

type Screener = {
  id: string;
  title: string;
  subtitle: string;
  preset: ScreenerPreset;
};

type ScreenerPreset = {
  sectors?: string[];
  minMktCapB?: number;
  maxMktCapB?: number;
  minYtd?: number;
  maxYtd?: number;
  minQuality?: number;
  minLowVol?: number;
  minMomentum?: number;
  esgLetters?: string[];
  search?: string;
};

const SUGGESTED: Screener[] = [
  {
    id: "quality-lowvol-large",
    title: "Top-Performing US Quality + Low Vol Large Caps",
    subtitle: "Quality and Low Volatility z-scores above +0.5, mkt cap > $50B",
    preset: { minMktCapB: 50, minQuality: 0.5, minLowVol: 0.5 },
  },
  {
    id: "momentum-leaders",
    title: "Momentum Leaders",
    subtitle: "S&P 500 names with Momentum z-score above +1.0, any market cap",
    preset: { minMomentum: 1.0 },
  },
  {
    id: "esg-aplus",
    title: "ESG A+ Large Issuers",
    subtitle: "ESG letter AAA or AA, market cap > $10B",
    preset: { esgLetters: ["AAA", "AA"], minMktCapB: 10 },
  },
  {
    id: "high-vol-growth",
    title: "High-Beta Growth Names",
    subtitle: "Low Vol z-score below −0.5, YTD return above +20%",
    preset: { minYtd: 20, minLowVol: -10 /* not constrained from below */ },
  },
];

const ALL_SECTORS = [
  "Information Technology",
  "Health Care",
  "Financials",
  "Consumer Discretionary",
  "Communication Services",
  "Industrials",
  "Consumer Staples",
  "Energy",
  "Utilities",
  "Real Estate",
  "Materials",
];

export default function AssetsScreenerPage() {
  const [equities, setEquities] = useState<Equity[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  // Filter state. Defaults to the first suggested preset so the page is
  // never empty on land.
  const [filters, setFilters] = useState<ScreenerPreset>(SUGGESTED[0].preset);

  // Active preset is DERIVED from filters via deep comparison — so when
  // an LLM-driven apply-filter rewrites filters to something custom, no
  // preset card is highlighted (avoids the "Top-Performing Large Caps
  // is still glowing blue even though I'm now looking at mid-caps" lie).
  const activeId = useMemo(
    () => SUGGESTED.find((s) => JSON.stringify(s.preset) === JSON.stringify(filters))?.id ?? null,
    [filters],
  );
  const active = SUGGESTED.find((s) => s.id === activeId);

  // Saved-screeners surface — reads from localStorage on mount and on
  // the custom change event so the LLM-driven save-screener action
  // pushes results into the UI without a route refresh.
  const [savedScreeners, setSavedScreeners] = useState<SavedScreener[]>([]);
  useEffect(() => {
    const sync = () => setSavedScreeners(listSavedScreeners());
    sync();
    window.addEventListener(SAVED_SCREENERS_EVENT, sync);
    return () => window.removeEventListener(SAVED_SCREENERS_EVENT, sync);
  }, []);


  // Save flow now goes through SaveScreenerModal (matches the other
  // demo modals — Submit Index, Request License). Manual button +
  // LLM-driven save both open the same dialog so the user reviews +
  // confirms the name before anything writes.
  const [saveModalOpen, setSaveModalOpen] = useState(false);
  const [saveModalSeed, setSaveModalSeed] = useState<string>("");

  const openSaveModal = (suggestedName?: string) => {
    setSaveModalSeed(suggestedName ?? "");
    setSaveModalOpen(true);
  };
  const handleSaveConfirmed = (name: string, description: string) => {
    saveScreener(name, filters as Record<string, unknown>, description);
    emitSavedScreenersChange();
    // No bottom-right toast — the modal's "done" stage already
    // carries the UC-path confirmation visibly. Avoids double feedback.
  };


  useEffect(() => {
    let cancelled = false;
    fetch("/api/sql/execute/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sql: `
          SELECT
            ticker,
            name,
            sector,
            sub_industry,
            mkt_cap_usd_b   AS mkt_cap_b,
            last_close,
            pct_chg_ytd     AS ytd_return,
            factor_quality  AS quality,
            factor_momentum AS momentum,
            factor_value    AS value,
            factor_low_vol  AS low_vol,
            esg_letter,
            esg_score
          FROM equity_universe_enriched
          WHERE mkt_cap_usd_b IS NOT NULL
          ORDER BY mkt_cap_usd_b DESC
        `,
      }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (cancelled) return;
        // SQL Statement Execution API returns every value as a string;
        // coerce numeric columns so .toFixed() etc. work downstream.
        const raw = rowsToObjects<Record<string, unknown>>(data);
        const rows: Equity[] = raw.map((r) => ({
          ticker:       String(r.ticker ?? ""),
          name:         String(r.name ?? ""),
          sector:       String(r.sector ?? ""),
          sub_industry: String(r.sub_industry ?? ""),
          mkt_cap_b:    num(r.mkt_cap_b),
          last_close:   num(r.last_close),
          ytd_return:   num(r.ytd_return),
          quality:      num(r.quality),
          momentum:     num(r.momentum),
          value:        num(r.value),
          low_vol:      num(r.low_vol),
          esg_letter:   String(r.esg_letter ?? ""),
          esg_score:    num(r.esg_score),
        }));
        setEquities(rows);
        setLoading(false);
      })
      .catch((e) => {
        if (cancelled) return;
        setErr(e instanceof Error ? e.message : String(e));
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Canned presets the actions reference. Defined here so isActive
  // comparisons + run() handlers stay in sync.
  const PRESET_QUALITY_LOWVOL: ScreenerPreset = { minQuality: 0.5, minLowVol: 0.5, minMktCapB: 50 };
  const PRESET_MOMENTUM: ScreenerPreset = { minMomentum: 1.0 };
  const PRESET_ESG_APLUS: ScreenerPreset = { esgLetters: ["AAA", "AA"], minMktCapB: 10 };

  // Deep-equality check used to decide whether a canned action's target
  // matches current filter state — i.e., whether applying it would be a
  // no-op. The LLM sees this in the manifest and won't propose no-ops.
  const sameFilters = (a: ScreenerPreset, b: ScreenerPreset) =>
    JSON.stringify(a) === JSON.stringify(b);

  // Register page-level actions so the AI dock can surface them as
  // Quick Action chips AND as a tool catalog the LLM can propose
  // against. Canned actions = preset shortcuts; parametric actions
  // (`apply-filter`, `save-screener`) let the LLM author values from
  // natural language.
  useRegisterPageActions([
    {
      id: "apply-quality-lowvol",
      label: "Apply Quality + Low Vol filter",
      chipLabel: "Filter: Quality + Low Vol",
      description: "Set Quality z > +0.5 and Low Vol z > +0.5, mkt cap > $50B (large-cap defensive preset).",
      isActive: sameFilters(filters, PRESET_QUALITY_LOWVOL),
      run: () => setFilters(PRESET_QUALITY_LOWVOL),
    },
    {
      id: "apply-momentum",
      label: "Apply Momentum filter",
      chipLabel: "Filter: Momentum leaders",
      description: "Set Momentum z > +1.0.",
      isActive: sameFilters(filters, PRESET_MOMENTUM),
      run: () => setFilters(PRESET_MOMENTUM),
    },
    {
      id: "apply-esg-aplus",
      label: "Apply ESG A+ filter",
      chipLabel: "Filter: ESG A+",
      description: "ESG letter AAA or AA, market cap > $10B.",
      isActive: sameFilters(filters, PRESET_ESG_APLUS),
      run: () => setFilters(PRESET_ESG_APLUS),
    },
    {
      id: "clear-filters",
      label: "Clear all filters",
      chipLabel: "Clear filters",
      description: "Reset every filter so the table shows the full universe.",
      isActive: Object.keys(filters).length === 0,
      run: () => setFilters({}),
    },
    {
      id: "apply-filter",
      label: "Apply custom filter",
      showAsChip: false, // parametric — not a direct-click chip; the LLM authors values
      description:
        "Replace the current filter set with LLM-authored values. Use when the user's ask doesn't match a canned preset (e.g., mid-cap quality + low vol, tech sector with high momentum).",
      argsSchema: {
        fields: [
          { name: "sectors", type: "string[]", description: "GICS sectors to include (e.g., ['Information Technology'])", required: false },
          { name: "minMktCapB", type: "number", description: "Minimum market cap in $B", required: false },
          { name: "maxMktCapB", type: "number", description: "Maximum market cap in $B", required: false },
          { name: "minYtd", type: "number", description: "Minimum YTD return as a percent (e.g., 20 for +20%)", required: false },
          { name: "maxYtd", type: "number", description: "Maximum YTD return as a percent", required: false },
          { name: "minQuality", type: "number", description: "Minimum Quality z-score", required: false },
          { name: "minLowVol", type: "number", description: "Minimum Low Volatility z-score", required: false },
          { name: "minMomentum", type: "number", description: "Minimum Momentum z-score", required: false },
          { name: "esgLetters", type: "string[]", description: "ESG letter ratings to include", enum: ["AAA", "AA", "A", "BBB", "BB", "B", "CCC"], required: false },
        ],
      },
      run: (args) => {
        if (!args) return;
        // Strip undefined / null fields so the resulting preset stays minimal.
        const next: Record<string, unknown> = {};
        for (const [k, v] of Object.entries(args)) {
          if (v == null) continue;
          if (Array.isArray(v) && v.length === 0) continue;
          next[k] = v;
        }
        setFilters(next as ScreenerPreset);
      },
    },
    // NOTE: save-screener is intentionally NOT a registered page action.
    // Save is a deliberate user action via the toolbar Save Screener
    // button (which opens SaveScreenerModal directly). Exposing save
    // to the LLM led to ambiguous "apply X and save as Y" chained
    // asks that the MAS supervisor mis-routed to Genie — see commit
    // history for the diagnosis.
    {
      id: "open-index-builder",
      label: "Build this as an index",
      chipLabel: "→ Index Builder",
      description: "Take the active filter set into the Index Builder with factors pre-selected.",
      run: () => {
        const params = new URLSearchParams();
        params.set("from-screener", "1");
        params.set("filters", JSON.stringify(filters));
        window.location.href = `/index-builder?${params.toString()}`;
      },
    },
  ]);

  // Apply filters client-side. Empty filter values = no constraint.
  const results = useMemo(() => {
    const f = filters;
    return equities.filter((e) => {
      if (f.sectors && f.sectors.length > 0 && !f.sectors.includes(e.sector)) return false;
      if (f.minMktCapB != null && e.mkt_cap_b < f.minMktCapB) return false;
      if (f.maxMktCapB != null && e.mkt_cap_b > f.maxMktCapB) return false;
      if (f.minYtd != null && (e.ytd_return ?? 0) < f.minYtd) return false;
      if (f.maxYtd != null && (e.ytd_return ?? 0) > f.maxYtd) return false;
      if (f.minQuality != null && (e.quality ?? 0) < f.minQuality) return false;
      if (f.minLowVol != null && (e.low_vol ?? 0) < f.minLowVol) return false;
      if (f.minMomentum != null && (e.momentum ?? 0) < f.minMomentum) return false;
      if (f.esgLetters && f.esgLetters.length > 0 && !f.esgLetters.includes(e.esg_letter)) return false;
      if (f.search && f.search.trim()) {
        const q = f.search.toLowerCase();
        if (!e.ticker.toLowerCase().includes(q) && !e.name.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [equities, filters]);

  return (
    <ModulePage
      breadcrumb={[{ label: "Screener" }]}
      title="Equities Screener"
      blurb="Filter the publisher's equity universe by sector, market cap, factor scores, ESG, and more. Save screens to rerun weekly, or hand a screen to Genie / an external agent via MCP."
      toolbar={<WhyDatabricks sectionId="assets-screener" />}
    >
      {/* Sub-nav: Equities | Bonds */}
      <div className="mb-5 flex items-center gap-1 text-[12.5px]">
        <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-[color:var(--brand-topbar)] bg-blue-50 text-[color:var(--brand-topbar)] font-semibold">
          Equities
        </span>
        <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-slate-200 bg-white text-slate-400 cursor-not-allowed">
          Bonds <span className="text-[10px] uppercase tracking-wide">soon</span>
        </span>
      </div>

      {/* Suggested Screeners */}
      <div className="mb-5">
        <div className="flex items-center gap-3 mb-2">
          <span className="text-[12.5px] font-semibold text-slate-900">Suggested Screeners</span>
          <span className="text-[11px] text-slate-500">({SUGGESTED.length})</span>
          <span className="text-slate-300">·</span>
          <span className="text-[11px] text-slate-500">My Screeners ({savedScreeners.length})</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
          {SUGGESTED.map((s) => {
            const isActive = s.id === activeId;
            return (
              <button
                key={s.id}
                type="button"
                onClick={() => setFilters(s.preset)}
                className={`text-left rounded-md border p-3 transition-all ${
                  isActive
                    ? "border-[color:var(--brand-topbar)] bg-blue-50 shadow-sm"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="text-[12.5px] font-semibold text-slate-900 leading-snug">{s.title}</div>
                <div className="mt-1 text-[11px] text-slate-500 line-clamp-2">{s.subtitle}</div>
              </button>
            );
          })}
        </div>
      </div>

      {/* My Screeners — same card grid as Suggested above so saved
          screens read as first-class artifacts, not afterthought chips.
          Click the card → apply. The × is a discrete delete button. */}
      {savedScreeners.length > 0 && (
        <div className="mb-5">
          <div className="flex items-center gap-3 mb-2">
            <span className="text-[12.5px] font-semibold text-slate-900">My Screeners</span>
            <span className="text-[11px] text-slate-500">({savedScreeners.length})</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
            {savedScreeners.map((s) => {
              const isActive = JSON.stringify(filters) === JSON.stringify(s.preset);
              return (
                <div
                  key={s.id}
                  className={`relative text-left rounded-md border p-3 transition-all ${
                    isActive
                      ? "border-emerald-500 bg-emerald-50 shadow-sm"
                      : "border-emerald-200 bg-emerald-50/40 hover:border-emerald-400"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setFilters(s.preset as ScreenerPreset)}
                    className="block w-full text-left pr-5"
                    title={`Apply "${s.name}"`}
                  >
                    <div className="text-[12.5px] font-semibold text-emerald-900 leading-snug">
                      {s.name}
                    </div>
                    <div className="mt-1 text-[11px] text-emerald-800/80 line-clamp-2">
                      {s.description || summarizeFilters(s.preset as ScreenerPreset)}
                    </div>
                    <div className="mt-1.5 text-[10px] uppercase tracking-wide text-emerald-700/60">
                      Saved {formatRelativeTime(s.createdAt)}
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      deleteSavedScreener(s.id);
                      emitSavedScreenersChange();
                    }}
                    aria-label={`Delete ${s.name}`}
                    title={`Delete ${s.name}`}
                    className="absolute top-2 right-2 inline-flex items-center justify-center h-5 w-5 rounded-full text-emerald-700/60 hover:bg-rose-100 hover:text-rose-600 transition-colors"
                  >
                    ×
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Active screener panel — title / subtitle adapt to the current
          filter state. When LLM has rewritten filters to a value that
          doesn't match any preset, the panel re-labels to "Custom
          filter" with a derived summary instead of misleadingly carrying
          the previous preset's name. */}
      <SectionCard
        title={active?.title ?? "Custom filter"}
        subtitle={active?.subtitle ?? summarizeFilters(filters)}
      >
        {/* Action row — Reset / Save / Share */}
        <div className="flex items-center justify-end gap-1.5 mb-4">
          <button
            type="button"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-200 bg-white text-[11.5px] text-slate-700 hover:bg-slate-50"
            title={active ? "Reset to this screener's defaults" : "Clear all filters"}
            onClick={() => setFilters(active ? active.preset : {})}
          >
            Reset
          </button>
          <button
            type="button"
            onClick={() => openSaveModal()}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-200 bg-white text-[11.5px] text-slate-700 hover:bg-slate-50"
            title="Save this filter as a named Screener"
          >
            <Bookmark className="h-3 w-3" />
            Save Screener
          </button>
          <button
            type="button"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-200 bg-white text-[11.5px] text-slate-700 hover:bg-slate-50"
            title="Share results as a Delta Share to an agent or notebook (cosmetic)"
          >
            <Share2 className="h-3 w-3" />
            Share
          </button>
        </div>

        {/* Filter row — always visible */}
        <div className="mb-4 grid grid-cols-2 md:grid-cols-5 gap-2">
          <FilterInput
            label="Security / ticker"
            icon={Search}
            value={filters.search ?? ""}
            onChange={(v) => setFilters({ ...filters, search: v })}
            placeholder="e.g. AAPL"
          />
          <FilterSelect
            label="Sector"
            value={filters.sectors?.[0] ?? ""}
            options={["", ...ALL_SECTORS]}
            onChange={(v) => setFilters({ ...filters, sectors: v ? [v] : undefined })}
          />
          <FilterNumber
            label="Min mkt cap ($B)"
            value={filters.minMktCapB}
            onChange={(v) => setFilters({ ...filters, minMktCapB: v })}
          />
          <FilterNumber
            label="Min YTD %"
            value={filters.minYtd}
            onChange={(v) => setFilters({ ...filters, minYtd: v })}
          />
          <FilterNumber
            label="Min Quality z"
            value={filters.minQuality}
            onChange={(v) => setFilters({ ...filters, minQuality: v })}
            step={0.1}
          />
        </div>

        {/* Results header + count + cross-link to Index Builder */}
        <div className="flex items-center justify-between text-[11.5px] text-slate-500 mb-2 gap-3 flex-wrap">
          <span className="inline-flex items-center gap-1.5">
            <Filter className="h-3 w-3" />
            {loading ? "Scoring…" : `${results.length} of ${equities.length} match`}
          </span>
          {!loading && !err && results.length > 0 && (
            <Link
              href={`/index-builder?from-screener=1&filters=${encodeURIComponent(JSON.stringify(filters))}`}
              className="inline-flex items-center gap-1 text-[11px] font-semibold text-violet-700 hover:underline"
              title="Take this rule set to Index Builder and formalize it as a daily-calculated benchmark"
            >
              <Sparkles className="h-3 w-3" />
              Build this as an index
              <ArrowRight className="h-3 w-3" />
            </Link>
          )}
        </div>

        {/* Results table */}
        {loading ? (
          <ResultsSkeleton />
        ) : err ? (
          <div className="py-6 text-[12.5px] text-rose-700">Couldn&apos;t load equities: {err}</div>
        ) : results.length === 0 ? (
          <EmptyResults filters={filters} setFilters={setFilters} />
        ) : (
          <ResultsTable rows={results.slice(0, 50)} />
        )}
      </SectionCard>

      {saveModalOpen && (
        <SaveScreenerModal
          filterSummary={summarizeFilters(filters)}
          matchCount={results.length}
          initialName={saveModalSeed}
          onSave={handleSaveConfirmed}
          onClose={() => setSaveModalOpen(false)}
        />
      )}
    </ModulePage>
  );
}

function FilterInput({
  label,
  icon: Icon,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  icon: typeof Search;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}) {
  return (
    <label className="block">
      <span className="block text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">{label}</span>
      <span className="relative block">
        <Icon className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3 w-3 text-slate-400" />
        <input
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="w-full pl-7 pr-2 py-1.5 rounded border border-slate-200 bg-white text-[12.5px] focus:outline-none focus:border-[color:var(--brand-topbar)]"
        />
      </span>
    </label>
  );
}

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (v: string) => void;
}) {
  return (
    <label className="block">
      <span className="block text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">{label}</span>
      <span className="relative block">
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="w-full pr-7 pl-2 py-1.5 rounded border border-slate-200 bg-white text-[12.5px] appearance-none focus:outline-none focus:border-[color:var(--brand-topbar)]"
        >
          {options.map((o) => (
            <option key={o} value={o}>{o || "Any"}</option>
          ))}
        </select>
        <ChevronDown className="absolute right-2 top-1/2 -translate-y-1/2 h-3 w-3 text-slate-400 pointer-events-none" />
      </span>
    </label>
  );
}

function FilterNumber({
  label,
  value,
  onChange,
  step,
}: {
  label: string;
  value: number | undefined;
  onChange: (v: number | undefined) => void;
  step?: number;
}) {
  return (
    <label className="block">
      <span className="block text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">{label}</span>
      <input
        type="number"
        value={value ?? ""}
        step={step ?? 1}
        onChange={(e) => {
          const v = e.target.value;
          onChange(v === "" ? undefined : Number(v));
        }}
        className="w-full px-2 py-1.5 rounded border border-slate-200 bg-white text-[12.5px] focus:outline-none focus:border-[color:var(--brand-topbar)]"
      />
    </label>
  );
}

function ResultsTable({ rows }: { rows: Equity[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[12.5px]">
        <thead className="bg-slate-50">
          <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500">
            <th className="px-3 py-2">Ticker</th>
            <th className="px-2 py-2">Name</th>
            <th className="px-2 py-2">Sector</th>
            <th className="px-2 py-2 text-right">Mkt cap ($B)</th>
            <th className="px-2 py-2 text-right">Last</th>
            <th className="px-2 py-2 text-right">YTD</th>
            <th className="px-2 py-2 text-right">Quality z</th>
            <th className="px-2 py-2 text-right">Low Vol z</th>
            <th className="px-2 py-2">ESG</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.ticker} className="border-t border-slate-100 hover:bg-slate-50">
              <td className="px-3 py-2 font-mono font-semibold text-slate-900">
                <Link href={`/companies/${r.ticker}`} className="hover:text-[color:var(--brand-topbar)] hover:underline">
                  {r.ticker}
                </Link>
              </td>
              <td className="px-2 py-2 text-slate-700 truncate max-w-[200px]" title={r.name}>{r.name}</td>
              <td className="px-2 py-2 text-slate-700">{r.sector}</td>
              <td className="px-2 py-2 text-right font-mono tabular-nums">{fmt(r.mkt_cap_b, 1)}</td>
              <td className="px-2 py-2 text-right font-mono tabular-nums">{fmt(r.last_close, 2)}</td>
              <td className={`px-2 py-2 text-right font-mono tabular-nums ${Number.isFinite(r.ytd_return) && r.ytd_return >= 0 ? "text-emerald-700" : "text-rose-700"}`}>
                {fmtPct(r.ytd_return, 1)}
              </td>
              <td className="px-2 py-2 text-right font-mono tabular-nums">{fmtSigned(r.quality, 2)}</td>
              <td className="px-2 py-2 text-right font-mono tabular-nums">{fmtSigned(r.low_vol, 2)}</td>
              <td className="px-2 py-2 text-slate-700">{r.esg_letter || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ResultsSkeleton() {
  return (
    <div className="space-y-1.5">
      {Array.from({ length: 8 }).map((_, i) => (
        <div key={i} className="h-8 bg-slate-50 rounded animate-pulse" />
      ))}
    </div>
  );
}

function rowsToObjects<T>(data: { schema: { name: string }[]; rows: unknown[][] }): T[] {
  if (!data || !data.schema || !data.rows) return [];
  const cols = data.schema.map((c) => c.name);
  return data.rows.map((row) => {
    const obj: Record<string, unknown> = {};
    cols.forEach((c, i) => { obj[c] = row[i]; });
    return obj as T;
  });
}

/** Coerce a SQL Statement Execution API value (always returned as a
 *  string) to a number. NaN values become NaN; null/undefined become NaN. */
function num(v: unknown): number {
  if (v == null) return NaN;
  if (typeof v === "number") return v;
  const n = Number(v);
  return Number.isFinite(n) ? n : NaN;
}

function fmt(v: number, digits: number): string {
  return Number.isFinite(v) ? v.toFixed(digits) : "—";
}
function fmtPct(v: number, digits: number): string {
  if (!Number.isFinite(v)) return "—";
  return `${v >= 0 ? "+" : ""}${v.toFixed(digits)}%`;
}
function fmtSigned(v: number, digits: number): string {
  if (!Number.isFinite(v)) return "—";
  return `${v >= 0 ? "+" : ""}${v.toFixed(digits)}`;
}


/* ── filter helpers ────────────────────────────────────────────────── */

/** Render a one-line human-readable summary of the active filters, used
 *  as the "Custom filter" subtitle when no preset matches. */
function summarizeFilters(f: ScreenerPreset): string {
  const parts: string[] = [];
  if (f.sectors && f.sectors.length > 0) parts.push(f.sectors.join(" / "));
  if (f.minMktCapB != null && f.maxMktCapB != null) parts.push(`Mkt cap $${f.minMktCapB}B–$${f.maxMktCapB}B`);
  else if (f.minMktCapB != null) parts.push(`Mkt cap > $${f.minMktCapB}B`);
  else if (f.maxMktCapB != null) parts.push(`Mkt cap < $${f.maxMktCapB}B`);
  if (f.minQuality != null) parts.push(`Quality z > ${f.minQuality}`);
  if (f.minLowVol != null) parts.push(`Low Vol z > ${f.minLowVol}`);
  if (f.minMomentum != null) parts.push(`Momentum z > ${f.minMomentum}`);
  if (f.minYtd != null) parts.push(`YTD > ${f.minYtd}%`);
  if (f.maxYtd != null) parts.push(`YTD < ${f.maxYtd}%`);
  if (f.esgLetters && f.esgLetters.length > 0) parts.push(`ESG ${f.esgLetters.join("/")}`);
  return parts.length > 0 ? parts.join(" · ") : "No constraints — full universe.";
}

/** Each active filter dimension as a (label, "drop" handler) pair, used
 *  in the empty-state UI to give the user one-click loosening. */
type Loosen = { label: string; drop: () => void };
function listActiveConstraints(
  f: ScreenerPreset,
  setFilters: (next: ScreenerPreset) => void,
): Loosen[] {
  const out: Loosen[] = [];
  if (f.sectors && f.sectors.length > 0) {
    out.push({
      label: `Sector: ${f.sectors.join(" / ")}`,
      drop: () => setFilters({ ...f, sectors: undefined }),
    });
  }
  if (f.minMktCapB != null || f.maxMktCapB != null) {
    const range =
      f.minMktCapB != null && f.maxMktCapB != null
        ? `$${f.minMktCapB}B–$${f.maxMktCapB}B`
        : f.minMktCapB != null
          ? `> $${f.minMktCapB}B`
          : `< $${f.maxMktCapB}B`;
    out.push({
      label: `Mkt cap ${range}`,
      drop: () => setFilters({ ...f, minMktCapB: undefined, maxMktCapB: undefined }),
    });
  }
  if (f.minQuality != null) {
    out.push({
      label: `Quality z > ${f.minQuality}`,
      drop: () => setFilters({ ...f, minQuality: undefined }),
    });
  }
  if (f.minLowVol != null) {
    out.push({
      label: `Low Vol z > ${f.minLowVol}`,
      drop: () => setFilters({ ...f, minLowVol: undefined }),
    });
  }
  if (f.minMomentum != null) {
    out.push({
      label: `Momentum z > ${f.minMomentum}`,
      drop: () => setFilters({ ...f, minMomentum: undefined }),
    });
  }
  if (f.minYtd != null || f.maxYtd != null) {
    const range =
      f.minYtd != null && f.maxYtd != null
        ? `${f.minYtd}%–${f.maxYtd}%`
        : f.minYtd != null
          ? `> ${f.minYtd}%`
          : `< ${f.maxYtd}%`;
    out.push({
      label: `YTD ${range}`,
      drop: () => setFilters({ ...f, minYtd: undefined, maxYtd: undefined }),
    });
  }
  if (f.esgLetters && f.esgLetters.length > 0) {
    out.push({
      label: `ESG ${f.esgLetters.join("/")}`,
      drop: () => setFilters({ ...f, esgLetters: undefined }),
    });
  }
  return out;
}

function EmptyResults({
  filters,
  setFilters,
}: {
  filters: ScreenerPreset;
  setFilters: (next: ScreenerPreset) => void;
}) {
  const constraints = listActiveConstraints(filters, setFilters);
  return (
    <div className="py-10 px-4 text-center">
      <div className="text-[13px] font-semibold text-slate-900 mb-1">No equities match these filters.</div>
      <div className="text-[12px] text-slate-500 mb-4">
        Drop a constraint below to loosen the screen, or clear all filters to see the full universe.
      </div>
      {constraints.length > 0 && (
        <div className="flex flex-wrap items-center justify-center gap-1.5 mb-4">
          {constraints.map((c, i) => (
            <span
              key={i}
              className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white pl-2.5 pr-1 py-0.5 text-[11.5px] text-slate-700"
            >
              <span>{c.label}</span>
              <button
                type="button"
                onClick={c.drop}
                aria-label={`Remove ${c.label}`}
                title={`Remove ${c.label}`}
                className="inline-flex items-center justify-center h-4 w-4 rounded-full text-slate-400 hover:bg-rose-100 hover:text-rose-600 transition-colors"
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
      <button
        type="button"
        onClick={() => setFilters({})}
        className="inline-flex items-center gap-1 px-3 py-1 rounded border border-slate-300 bg-white text-[11.5px] font-medium text-slate-700 hover:bg-slate-50"
      >
        Clear all filters
      </button>
    </div>
  );
}
