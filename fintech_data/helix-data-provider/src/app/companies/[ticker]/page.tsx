"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  Building2,
  CalendarDays,
  ChevronRight,
  Newspaper,
} from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { AppAgentCard } from "@/components/helix/app-agent-card";
import { usePersona } from "@/components/helix/persona-context";
import { useResearchNoteModal } from "@/components/helix/research-note-modal";
import {
  SkeletonAgentTile,
  SkeletonBar,
  SkeletonCard,
} from "@/components/helix/skeleton";
import {
  fetchCompany,
  fetchEarningsForTicker,
  fetchNewsForTicker,
  fetchResearchForTicker,
  formatChange,
  formatMktCap,
  type CompanyRow,
  type EarningsRow,
  type NewsEvent,
  type ResearchMention,
} from "@/lib/companies-data";

export default function CompanyDetailPage() {
  const params = useParams<{ ticker: string }>();
  const ticker = (params?.ticker ?? "").toUpperCase();
  const { persona } = usePersona();
  const { open: openResearchNote } = useResearchNoteModal();

  const [company, setCompany] = useState<CompanyRow | null>(null);
  const [news, setNews] = useState<NewsEvent[]>([]);
  const [earnings, setEarnings] = useState<EarningsRow[]>([]);
  const [research, setResearch] = useState<ResearchMention[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!ticker) return;
    let cancelled = false;
    setLoading(true);
    setErr(null);
    Promise.all([
      fetchCompany(ticker),
      fetchNewsForTicker(ticker, 6),
      fetchEarningsForTicker(ticker),
      fetchResearchForTicker(ticker),
    ])
      .then(([c, n, e, r]) => {
        if (cancelled) return;
        setCompany(c);
        setNews(n);
        setEarnings(e);
        setResearch(r);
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
  }, [ticker]);

  // Page context for the AI agents. Includes everything the MAS would need
  // to ground responses about this ticker.
  const pageContext = useMemo(() => {
    if (!company) return null;
    return {
      view: "company-detail",
      ticker: company.ticker,
      identity: {
        name: company.name,
        sector: company.sector,
        sub_industry: company.sub_industry,
        hq_city: company.hq_city,
        hq_country: company.hq_country,
        mkt_cap_usd_b: company.mkt_cap_usd_b,
        employees_k: company.employees_k,
        founded: company.founded,
      },
      price: {
        last_close: company.last_close,
        pct_chg_1d: company.pct_chg_1d,
        pct_chg_1w: company.pct_chg_1w,
        pct_chg_1m: company.pct_chg_1m,
        pct_chg_ytd: company.pct_chg_ytd,
      },
      factor_exposures: {
        quality: company.factor_quality,
        momentum: company.factor_momentum,
        value: company.factor_value,
        low_vol: company.factor_low_vol,
      },
      esg: {
        letter: company.esg_letter,
        score: company.esg_score,
        climate_letter: company.climate_letter,
        carbon_intensity_t_per_m_rev: company.carbon_intensity_t_per_m_rev,
      },
      holders: [
        { holder: company.top_holder_1, pct: company.top_holder_1_pct },
        { holder: company.top_holder_2, pct: company.top_holder_2_pct },
        { holder: company.top_holder_3, pct: company.top_holder_3_pct },
      ],
      research_mentions: research.map((r) => ({
        report_id: r.report_id,
        title: r.title,
        category: r.category,
        published_at: r.published_at,
        summary: r.summary,
      })),
      recent_news: news.slice(0, 5).map((n) => ({
        event_date: n.event_date,
        category: n.category,
        sentiment: n.sentiment,
        headline: n.headline,
      })),
      next_earnings: earnings.find((e) => e.is_future) ?? null,
      last_earnings: earnings.find((e) => !e.is_future) ?? null,
    };
  }, [company, news, earnings, research]);

  const subject = company ? `${company.ticker} (${company.name})` : ticker;
  // refreshKey bifurcates fixtures per ticker. Persona is intentionally
  // NOT in the key — AAPL is AAPL regardless of who's looking, so all
  // personas share the same cached tile content. Persona-tuning happens
  // live via the MAS grounding when the tile is regenerated.
  const refreshKey = ticker;

  if (loading) {
    return (
        <ModulePage
          breadcrumb={[{ label: "Companies", href: "/companies" }, { label: ticker }]}
          title={ticker}
        >
          {/* Stats strip skeleton — mirrors the real layout's two pill clusters */}
          <div className="mb-5 flex flex-wrap items-stretch gap-2">
            <div className="bg-white border border-slate-200 rounded-md px-3 py-2 flex flex-wrap gap-3">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="space-y-1.5">
                  <SkeletonBar width={28} height={8} />
                  <SkeletonBar width={56} height={14} />
                </div>
              ))}
            </div>
            <div className="bg-white border border-slate-200 rounded-md px-3 py-2 flex flex-wrap gap-3">
              {Array.from({ length: 2 }).map((_, i) => (
                <div key={i} className="space-y-1.5">
                  <SkeletonBar width={40} height={8} />
                  <SkeletonBar width={64} height={14} />
                </div>
              ))}
            </div>
          </div>

          {/* 3×2 agent panel skeleton — mirrors the live layout: 6 tiles in
              a 3-column grid (collapses to 2-col at md, 1-col on mobile). */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 mb-6">
            <SkeletonAgentTile />
            <SkeletonAgentTile />
            <SkeletonAgentTile />
            <SkeletonAgentTile />
            <SkeletonAgentTile />
            <SkeletonAgentTile />
          </div>

          {/* Full-width body — events, earnings, research mentions sections.
              No sidebar in the loaded version, so the skeleton matches. */}
          <div className="space-y-5">
            <SkeletonCard bodyLines={4} />
            <SkeletonCard bodyLines={3} />
            <SkeletonCard bodyLines={3} />
          </div>
        </ModulePage>
    );
  }

  if (err || !company) {
    return (
        <ModulePage breadcrumb={[{ label: "Companies", href: "/companies" }, { label: ticker }]} title={ticker}>
          <div className="py-8 text-[13px] text-slate-600">
            {err ?? `No data found for ticker ${ticker}.`}{" "}
            <Link href="/companies" className="text-[color:var(--brand-topbar)] hover:underline">
              Back to companies →
            </Link>
          </div>
        </ModulePage>
    );
  }

  const day = formatChange(company.pct_chg_1d);
  const wk = formatChange(company.pct_chg_1w);
  const mo = formatChange(company.pct_chg_1m);
  const ytd = formatChange(company.pct_chg_ytd);

  return (
      <ModulePage
        breadcrumb={[
          { label: "Companies", href: "/companies" },
          { label: company.ticker },
        ]}
        title={
          <span className="inline-flex items-baseline gap-3">
            <span>{company.ticker}</span>
            <span className="text-[20px] font-normal text-slate-600 truncate">{company.name}</span>
          </span>
        }
        blurb={`${company.sub_industry} · ${company.hq_city}, ${company.hq_country} · ${formatMktCap(company.mkt_cap_usd_b)} market cap · ${Math.round(company.employees_k * 1000).toLocaleString()} employees · founded ${company.founded}.`}
        toolbar={<WhyDatabricks sectionId="company-detail" />}
      >
        {/* Compact price + ESG strip — single row, less visual real estate
            than the previous 7 tiles. Each cluster is its own pill so the
            categories read distinctly. */}
        <div className="mb-5 flex flex-wrap items-stretch gap-2">
          <StatStrip
            items={[
              { label: "Last close", value: `$${company.last_close.toFixed(2)}` },
              { label: "1d",  value: day.label, tone: day.tone },
              { label: "1w",  value: wk.label,  tone: wk.tone },
              { label: "1m",  value: mo.label,  tone: mo.tone },
              { label: "YTD", value: ytd.label, tone: ytd.tone },
            ]}
          />
          <StatStrip
            items={[
              { label: "ESG",     value: `${company.esg_letter} · ${company.esg_score}` },
              { label: "Climate", value: company.climate_letter },
            ]}
          />
        </div>

        {/* Single 3×2 agent grid — all six tiles in one layout. Stagger
            spreads MAS fetches across ~2.4s. Order is intentional: the
            "what is this name" tiles (Profiler, Factor Lens, ESG Lens)
            run across the top, the "what does it mean / what to do"
            tiles (Research Link, Next Steps, Holdings) on the bottom. */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 mb-6">
          <AppAgentCard index={0} agentId="profiler"      subject={subject} pageContext={pageContext ?? undefined} pathname={`/companies/${ticker}`} refreshKey={refreshKey} />
          <AppAgentCard index={1} agentId="factor-lens"   subject={subject} pageContext={pageContext ?? undefined} pathname={`/companies/${ticker}`} refreshKey={refreshKey} />
          <AppAgentCard index={2} agentId="esg-lens"      subject={subject} pageContext={pageContext ?? undefined} pathname={`/companies/${ticker}`} refreshKey={refreshKey} />
          <AppAgentCard index={3} agentId="research-link" subject={subject} pageContext={pageContext ?? undefined} pathname={`/companies/${ticker}`} refreshKey={refreshKey} />
          <AppAgentCard index={4} agentId="holdings"      subject={subject} pageContext={pageContext ?? undefined} pathname={`/companies/${ticker}`} refreshKey={refreshKey} />
          <AppAgentCard index={5} agentId="next-steps"    subject={subject} pageContext={pageContext ?? undefined} pathname={`/companies/${ticker}`} refreshKey={refreshKey} />
        </div>

        {/* Single-column lower section: events, earnings, research mentions
            now span the full width. The previous sidebar (Next Steps +
            Holdings) is gone — those tiles moved up under the lens panel. */}
        <div className="space-y-5">
          <div className="space-y-5">
            <SectionCard title="Recent events">
              {news.length === 0 ? (
                <div className="text-[12.5px] text-slate-500 italic">No recent events for {ticker}.</div>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {news.map((n, i) => (
                    <li key={`${n.ticker}-${i}`} className="py-2.5">
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-0.5">
                            <span className="text-[10px] uppercase tracking-wide font-semibold text-slate-500 bg-slate-100 px-1.5 py-[1px] rounded">
                              {n.category}
                            </span>
                            <SentimentBadge sentiment={n.sentiment} />
                          </div>
                          <div className="text-[13px] font-medium text-slate-900 leading-snug">{n.headline}</div>
                          <div className="mt-1 text-[11.5px] text-slate-600 leading-snug">{n.body}</div>
                        </div>
                        <span className="shrink-0 text-[11px] text-slate-500 whitespace-nowrap mt-1">{n.event_date}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard title="Earnings">
              <div className="overflow-x-auto">
                <table className="w-full text-[12.5px]">
                  <thead>
                    <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
                      <th className="py-2 pr-3">Quarter</th>
                      <th className="py-2 pr-3">Reporting date</th>
                      <th className="py-2 pr-3 text-right">Est. EPS</th>
                      <th className="py-2 pr-3 text-right">Actual</th>
                      <th className="py-2 text-right">Surprise</th>
                    </tr>
                  </thead>
                  <tbody>
                    {earnings.map((e) => (
                      <tr key={`${e.ticker}-${e.quarter}`} className="border-b border-slate-100">
                        <td className="py-2 pr-3 font-medium text-slate-800">{e.quarter}</td>
                        <td className="py-2 pr-3 text-slate-700">
                          {e.reporting_date}
                          {e.is_future && (
                            <span className="ml-2 text-[10px] uppercase tracking-wide font-semibold text-amber-700 bg-amber-50 border border-amber-200 px-1.5 py-[1px] rounded">
                              upcoming
                            </span>
                          )}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono text-slate-800">
                          {e.eps_estimate != null ? `$${e.eps_estimate.toFixed(2)}` : "—"}
                        </td>
                        <td className="py-2 pr-3 text-right font-mono text-slate-800">
                          {e.eps_actual != null ? `$${e.eps_actual.toFixed(2)}` : "—"}
                        </td>
                        <td className="py-2 text-right font-mono">
                          {e.surprise_pct != null ? (
                            <span className={e.surprise_pct >= 0 ? "text-emerald-700" : "text-rose-700"}>
                              {e.surprise_pct >= 0 ? "+" : ""}
                              {e.surprise_pct.toFixed(2)}%
                            </span>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </SectionCard>

            <SectionCard
              title="Research mentions"
              action={
                <span className="text-[10.5px] uppercase tracking-wide text-slate-500 font-semibold">
                  {research.length} note{research.length === 1 ? "" : "s"}
                </span>
              }
            >
              {research.length === 0 ? (
                <div className="text-[12.5px] text-slate-500 italic">No Helix research notes reference {ticker}.</div>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {research.map((r) => (
                    <li key={r.report_id} className="py-2.5 first:pt-0 last:pb-0">
                      <div className="flex items-center gap-1.5 mb-1 flex-wrap">
                        <span className="text-[10px] uppercase tracking-wide font-semibold text-slate-500 bg-slate-100 px-1.5 py-[1px] rounded font-mono">
                          {r.report_id}
                        </span>
                        <span className="text-[10px] uppercase tracking-wide font-semibold text-slate-500">
                          {r.category}
                        </span>
                        <span className="text-[10.5px] text-slate-500">{r.published_at}</span>
                      </div>
                      <button
                        type="button"
                        onClick={() => openResearchNote(r.report_id)}
                        className="block w-full text-left font-medium text-[13px] text-slate-900 hover:text-[color:var(--brand-topbar)] leading-snug"
                        title="Open full research note"
                      >
                        {r.title}
                      </button>
                      <div className="mt-0.5 text-[12px] text-slate-600 leading-relaxed">{r.summary}</div>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>
          </div>
        </div>

        {/* Footer nav */}
        <div className="mt-6 flex items-center gap-3 text-[12.5px]">
          <Link
            href="/companies"
            className="inline-flex items-center gap-1 text-slate-600 hover:text-slate-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All companies
          </Link>
        </div>
      </ModulePage>
  );
}

function StatStrip({
  items,
}: {
  items: { label: string; value: string; tone?: "up" | "down" | "neutral" }[];
}) {
  return (
    <div className="inline-flex items-stretch bg-white border border-slate-200 rounded-md overflow-hidden">
      {items.map((s, i) => {
        const valueCls =
          s.tone === "up" ? "text-emerald-700" : s.tone === "down" ? "text-rose-700" : "text-slate-900";
        return (
          <div
            key={s.label}
            className={`px-3 py-1.5 flex flex-col justify-center ${i > 0 ? "border-l border-slate-200" : ""}`}
          >
            <div className="text-[9.5px] uppercase tracking-wide font-semibold text-slate-500">{s.label}</div>
            <div className={`mt-0.5 text-[13px] font-mono font-semibold tabular-nums ${valueCls}`}>{s.value}</div>
          </div>
        );
      })}
    </div>
  );
}

function SentimentBadge({ sentiment }: { sentiment: string }) {
  const cls =
    sentiment === "positive"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : sentiment === "negative"
        ? "bg-rose-50 text-rose-700 border-rose-200"
        : "bg-slate-50 text-slate-600 border-slate-200";
  return (
    <span className={`text-[10px] uppercase tracking-wide font-semibold px-1.5 py-[1px] rounded border ${cls}`}>
      {sentiment}
    </span>
  );
}
