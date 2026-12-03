"use client";

import { useState } from "react";
import { Loader2, Search, CheckCircle2, AlertCircle } from "lucide-react";
import {
  getVectorExamples,
  matchExample,
  type VectorResult,
} from "@/lib/vector-search-examples";
import type { Product } from "@/lib/products";

type LiveResult = {
  report_id: string;
  title: string;
  summary?: string;
  category?: string;
  region?: string;
  author?: string;
  published_at?: string;
  tags?: string;
  score: number;
};

const RESEARCH_INDEX = "analyst_reports_idx";

const EXAMPLE_QUERIES = [
  "yield curve inversion and recession risk",
  "biodiversity and TNFD financial materiality",
  "AI infrastructure spend and S&P 500 concentration",
  "DFAST severely adverse scenario for regional banks",
  "renewable energy and the IRA policy outlook",
];

export function VectorSearchTryIt({ product }: { product: Product }) {
  const examples = getVectorExamples(product.id);
  const [query, setQuery] = useState("");
  const [liveResults, setLiveResults] = useState<LiveResult[] | null>(null);
  const [cannedResults, setCannedResults] = useState<VectorResult[] | null>(null);
  const [source, setSource] = useState<"live" | "canned" | null>(null);
  const [running, setRunning] = useState(false);
  const [elapsedMs, setElapsedMs] = useState<number | null>(null);

  const liveIndex = RESEARCH_INDEX;

  const handleSearch = async (q: string) => {
    setQuery(q);
    setRunning(true);
    setLiveResults(null);
    setCannedResults(null);
    setSource(null);
    try {
      const res = await fetch("/api/vector-search/query/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q, indexName: liveIndex, numResults: 6 }),
      });
      if (res.ok) {
        const data = (await res.json()) as { results: LiveResult[]; elapsedMs: number };
        setLiveResults(data.results);
        setSource("live");
        setElapsedMs(data.elapsedMs);
        return;
      }
      if (examples) {
        const ex = matchExample(product.id, q);
        setCannedResults(ex?.results ?? []);
        setSource("canned");
      }
    } catch {
      if (examples) {
        const ex = matchExample(product.id, q);
        setCannedResults(ex?.results ?? []);
        setSource("canned");
      }
    } finally {
      setRunning(false);
    }
  };

  const canRun = !!query.trim() && !running;
  const totalCount =
    source === "live" ? liveResults?.length ?? 0 :
    source === "canned" ? cannedResults?.length ?? 0 :
    0;

  return (
    <div className="space-y-5">
      {/* Examples + Search button — mirrors the Query tab's chip+Run row.
          Outer is flex (no wrap) so the button stays pinned right while the
          chip column wraps internally. */}
      <div className="flex items-start gap-2">
        <div className="flex-1 min-w-0 flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] text-slate-500 mr-1">Examples:</span>
          {EXAMPLE_QUERIES.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => handleSearch(q)}
              disabled={running}
              className={`px-2.5 py-1 rounded text-[12px] border transition-colors ${
                query === q
                  ? "border-[color:var(--brand-topbar)] bg-blue-50 text-[color:var(--brand-topbar)] font-medium"
                  : "border-slate-300 bg-white text-slate-700 hover:border-slate-400"
              }`}
            >
              {q}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => handleSearch(query)}
          disabled={!canRun}
          className="shrink-0 inline-flex items-center gap-1 px-3 py-1 rounded text-[12px] font-medium text-white hover:opacity-90 disabled:opacity-60"
          style={{ background: "var(--brand-topbar)" }}
        >
          {running ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Searching
            </>
          ) : (
            <>
              <Search className="h-3.5 w-3.5" />
              Search
            </>
          )}
        </button>
      </div>

      {/* Search input — the "editor" equivalent */}
      <form
        className="relative"
        onSubmit={(e) => {
          e.preventDefault();
          if (canRun) handleSearch(query);
        }}
      >
        <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by meaning — e.g. 'how does AI capex affect index concentration?'"
          className="w-full bg-white pl-9 pr-3 py-2.5 text-[13px] rounded-md border border-slate-300 focus:border-[color:var(--brand-topbar)] focus:outline-none focus:ring-2 focus:ring-blue-100"
        />
      </form>

      {/* Result card — mirrors workbench result panel */}
      <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
        <div className="flex items-center gap-2 px-4 py-2 border-b border-slate-200 bg-white text-[12.5px]">
          {running ? (
            <>
              <Loader2 className="h-3.5 w-3.5 text-blue-600 animate-spin" />
              <span className="text-slate-600">Running semantic search…</span>
            </>
          ) : source === "canned" ? (
            <>
              <AlertCircle className="h-3.5 w-3.5 text-amber-600" />
              <span className="text-amber-700">
                Live index unavailable — showing{" "}
                <span className="font-semibold">{totalCount}</span> illustrative result
                {totalCount === 1 ? "" : "s"}.
              </span>
            </>
          ) : source === "live" ? (
            <>
              <CheckCircle2 className="h-3.5 w-3.5 text-green-600" />
              <span className="text-slate-600">
                Top{" "}
                <span className="font-semibold text-slate-900">{totalCount}</span>{" "}
                {totalCount === 1 ? "match" : "matches"}
                {elapsedMs !== null && (
                  <>
                    {" · "}
                    <span className="font-semibold text-slate-900">
                      {elapsedMs.toLocaleString()} ms
                    </span>
                  </>
                )}
                {" · "}
                <span className="text-slate-500">live Vector Search index</span>
              </span>
            </>
          ) : (
            <span className="text-slate-500">
              Type a query above or pick an example to run a semantic search.
            </span>
          )}
        </div>

        <div className="p-3 bg-slate-50/40">
          {running && (
            <div className="space-y-2">
              {[0, 1, 2].map((i) => (
                <div
                  key={i}
                  className="h-16 rounded border border-slate-200 bg-slate-50 animate-pulse"
                />
              ))}
            </div>
          )}

          {!running && liveResults && liveResults.length > 0 && (
            <ul className="space-y-1.5">
              {liveResults.map((r) => (
                <li
                  key={r.report_id}
                  className="p-3 rounded border border-slate-200 bg-white hover:border-slate-300 transition-colors"
                >
                  <div className="flex items-start justify-between gap-3 mb-1">
                    <div className="font-mono text-[10.5px] text-slate-500">
                      {r.report_id}
                    </div>
                    <ScoreChip score={r.score} />
                  </div>
                  <div className="text-[13px] font-semibold text-slate-900 leading-snug">
                    {r.title}
                  </div>
                  {r.summary && (
                    <div className="text-[11.5px] text-slate-600 mt-1 leading-snug line-clamp-2">
                      {r.summary}
                    </div>
                  )}
                  <div className="mt-2 flex items-center gap-2 text-[10.5px] text-slate-500 flex-wrap">
                    {r.category && (
                      <span className="px-1.5 py-0.5 rounded bg-blue-50 text-[color:var(--brand-topbar)] font-medium">
                        {r.category}
                      </span>
                    )}
                    {r.region && <span>{r.region}</span>}
                    {r.author && (
                      <>
                        <span>·</span>
                        <span>{r.author}</span>
                      </>
                    )}
                    {r.published_at && (
                      <>
                        <span>·</span>
                        <span>{r.published_at}</span>
                      </>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}

          {!running && cannedResults && cannedResults.length > 0 && (
            <ul className="space-y-1.5">
              {cannedResults.map((r) => (
                <li
                  key={r.id}
                  className="flex items-center gap-3 p-2.5 rounded border border-slate-200 bg-white"
                >
                  <div className="font-mono text-[11.5px] font-semibold text-slate-900 w-16 shrink-0">
                    {r.id}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-[13px] text-slate-900 truncate">
                      {r.title}
                    </div>
                    {r.subtitle && (
                      <div className="text-[11px] text-slate-500 truncate">
                        {r.subtitle}
                      </div>
                    )}
                  </div>
                  <ScoreChip score={r.score} />
                </li>
              ))}
            </ul>
          )}

          {!running && !liveResults && !cannedResults && (
            <div className="px-2 py-6 text-[12.5px] text-slate-400 italic">
              Results will appear here.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function ScoreChip({ score }: { score: number }) {
  const pct = Math.round(score * 100);
  const color =
    score >= 0.7 ? "bg-emerald-50 text-emerald-700 border-emerald-100" :
    score >= 0.55 ? "bg-blue-50 text-blue-700 border-blue-100" :
    "bg-slate-100 text-slate-600 border-slate-200";
  return (
    <div
      className={`shrink-0 text-[11px] font-semibold tabular-nums px-2 py-0.5 rounded border ${color}`}
      title={`Cosine similarity: ${score.toFixed(3)}`}
    >
      {isFinite(pct) ? `${pct}%` : score.toFixed(2)}
    </div>
  );
}
