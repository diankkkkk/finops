"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { FileText, Loader2, Sparkles } from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { AppAgentCard } from "@/components/helix/app-agent-card";
import { useResearchNoteModal } from "@/components/helix/research-note-modal";
import { fetchAllAnalystReports, type AnalystReport } from "@/lib/companies-data";

export default function ResearchPage() {
  const { open: openResearchNote } = useResearchNoteModal();
  const [reports, setReports] = useState<AnalystReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [category, setCategory] = useState<string | null>(null);
  const [region, setRegion] = useState<string | null>(null);

  // Deep-link: /research?open=<reportId> opens that note's modal (used by
  // AI/topbar search results so they land on the specific note, not the list).
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("open");
    if (id) openResearchNote(id);
  }, [openResearchNote]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    fetchAllAnalystReports()
      .then((rows) => {
        if (!cancelled) setReports(rows);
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

  const categories = useMemo(() => Array.from(new Set(reports.map((r) => r.category))).sort(), [reports]);
  const regions = useMemo(() => Array.from(new Set(reports.map((r) => r.region))).sort(), [reports]);

  const visible = useMemo(() => {
    let out = reports;
    if (category) out = out.filter((r) => r.category === category);
    if (region) out = out.filter((r) => r.region === region);
    return out;
  }, [reports, category, region]);

  // Compact projection for the AI agents — title + category + summary is
  // enough for a corpus-level synthesis or persona-tuned reading list.
  const pageContext = useMemo(
    () => ({
      view: "research-corpus",
      category_filter: category,
      region_filter: region,
      visible_count: visible.length,
      categories_present: categories,
      regions_present: regions,
      reports: visible.slice(0, 25).map((r) => ({
        report_id: r.report_id,
        title: r.title,
        category: r.category,
        region: r.region,
        published_at: r.published_at,
        tags: r.tags,
        summary: r.summary,
        mention_count: r.mention_count,
      })),
    }),
    [visible, categories, regions, category, region],
  );

  const subject = (() => {
    const bits: string[] = [];
    if (category) bits.push(category);
    if (region && region !== "Global") bits.push(region);
    if (bits.length === 0) return `the full Helix research corpus (${reports.length} notes)`;
    return `${bits.join(" / ")} research (${visible.length} notes)`;
  })();

  // Corpus is global, no persona dimension. Tiles here are static, so
  // refreshKey is largely informational, but keep it consistent with
  // other surfaces (no persona prefix).
  const refreshKey = `${category ?? "all"}|${region ?? "all"}`;

  return (
      <ModulePage
        breadcrumb={[{ label: "Research" }]}
        title="Research"
        blurb="Helix's analyst notes corpus — 50 publisher-curated notes across Equities, Fixed Income, Stress Testing, ESG, Climate, Macro, and Methodology. Cited by the Helix AI dock's Knowledge Assistant on every research question."
        toolbar={<WhyDatabricks sectionId="research-library" />}
      >
        {/* Two agent tiles — corpus brief + reading list. The corpus is
            fixed (50 notes, 7 categories), so both tiles ship static
            content instead of re-billing the MAS on every page load. */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-5">
          <AppAgentCard
            agentId="profiler"
            subject={subject}
            pathname="/research"
            staticContent={STATIC_CORPUS_BRIEF}
          />
          <AppAgentCard
            agentId="next-steps"
            subject={subject}
            pathname="/research"
            staticContent={STATIC_CORPUS_NEXT_STEPS}
          />
        </div>

        {/* Filter row */}
        <div className="mb-3 flex flex-wrap items-center gap-1.5">
          <FilterChip active={category === null} onClick={() => setCategory(null)} label="All categories" count={reports.length} />
          {categories.map((c) => (
            <FilterChip
              key={c}
              active={category === c}
              onClick={() => setCategory(c)}
              label={c}
              count={reports.filter((r) => r.category === c).length}
            />
          ))}
        </div>
        <div className="mb-5 flex flex-wrap items-center gap-1.5">
          <FilterChip active={region === null} onClick={() => setRegion(null)} label="All regions" count={reports.length} muted />
          {regions.map((r) => (
            <FilterChip
              key={r}
              active={region === r}
              onClick={() => setRegion(r)}
              label={r}
              count={reports.filter((rr) => rr.region === r).length}
              muted
            />
          ))}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2">
            <SectionCard
              title={category ? `${category} notes` : "Latest notes"}
              action={
                <span className="text-[10.5px] uppercase tracking-wide text-slate-500 font-semibold">
                  {visible.length} of {reports.length}
                </span>
              }
            >
              {loading && (
                <div className="py-6 flex items-center justify-center gap-2 text-[12.5px] text-slate-500">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Loading research notes…
                </div>
              )}
              {err && (
                <div className="py-3 text-[12.5px] text-rose-700">Couldn&apos;t load research: {err}</div>
              )}
              {!loading && !err && visible.length === 0 && (
                <div className="py-3 text-[12.5px] text-slate-500 italic">No notes match the current filters.</div>
              )}
              {!loading && !err && visible.length > 0 && (
                <ul className="divide-y divide-slate-100">
                  {visible.map((r) => (
                    <li key={r.report_id} className="first:pt-0 last:pb-0">
                      <button
                        type="button"
                        onClick={() => openResearchNote(r.report_id)}
                        className="w-full flex items-start gap-3 py-3 text-left rounded-md hover:bg-slate-50 transition-colors"
                      >
                        <div className="mt-0.5 h-8 w-8 rounded bg-slate-100 inline-flex items-center justify-center text-slate-500 shrink-0">
                          <FileText className="h-3.5 w-3.5" />
                        </div>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1 flex-wrap">
                            <span className="text-[10px] font-mono font-semibold uppercase tracking-wide text-slate-500 bg-slate-100 px-1.5 py-[1px] rounded">
                              {r.report_id}
                            </span>
                            <CategoryBadge category={r.category} />
                            <span className="text-[10.5px] text-slate-500">{r.region}</span>
                            <span className="text-slate-300">·</span>
                            <span className="text-[10.5px] text-slate-500">{r.published_at}</span>
                            <span className="text-slate-300">·</span>
                            <span className="text-[10.5px] text-slate-500 truncate">{r.author}</span>
                            {r.mention_count > 0 && (
                              <>
                                <span className="text-slate-300">·</span>
                                <span className="text-[10.5px] text-slate-500">
                                  mentions {r.mention_count} {r.mention_count === 1 ? "ticker" : "tickers"}
                                </span>
                              </>
                            )}
                          </div>
                          <div className="text-[14px] font-semibold text-slate-900 leading-snug">{r.title}</div>
                          <p className="mt-1 text-[12.5px] text-slate-600 leading-relaxed">{r.summary}</p>
                          {r.tags && (
                            <div className="mt-1.5 flex flex-wrap gap-1">
                              {r.tags.split(",").map((t) => t.trim()).filter(Boolean).slice(0, 5).map((t) => (
                                <span key={t} className="text-[10px] px-1.5 py-[1px] rounded bg-slate-50 border border-slate-200 text-slate-600">
                                  {t}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>
          </div>

          <div className="space-y-5">
            {/* Try-in-dock CTAs — each item dispatches a `helix:ask` event
                that opens the side dock with the question pre-filled and
                fires it. The supervisor decides whether to route to the
                Knowledge Assistant (cited research synthesis) or to a
                Genie space (metadata + structured joins). The workbench
                is still reachable when the supervisor returns SQL — via
                the "Run in workbench" action on returned ```sql blocks. */}
            <SectionCard
              title="Try in Helix AI"
              action={
                <span className="text-[10.5px] uppercase tracking-wide text-slate-500 font-semibold inline-flex items-center gap-1">
                  <Sparkles className="h-3 w-3 text-[color:var(--brand-topbar)]" />
                  opens the dock
                </span>
              }
            >
              <p className="text-[11.5px] text-slate-600 leading-relaxed mb-2">
                Pick a question — the dock opens, the question fires, and Helix AI picks the right engine (research synthesis or structured Q&amp;A) to answer.
              </p>
              <ul className="space-y-1.5">
                {ASK_STARTERS.map((s) => (
                  <li key={s.label}>
                    <button
                      type="button"
                      onClick={() => {
                        window.dispatchEvent(
                          new CustomEvent("helix:ask", {
                            detail: { question: s.question, autoSend: true },
                          }),
                        );
                      }}
                      className="group w-full flex items-start gap-2 px-2.5 py-2 rounded-md border border-slate-200 hover:border-[color:var(--brand-topbar)] hover:bg-blue-50/40 transition-colors text-left"
                    >
                      <Sparkles className="h-3.5 w-3.5 text-[color:var(--brand-topbar)] mt-0.5 shrink-0" />
                      <div className="flex-1 min-w-0">
                        <div className="text-[12px] font-medium text-slate-900 group-hover:text-[color:var(--brand-topbar)] leading-snug">
                          {s.label}
                        </div>
                        <div className="text-[10.5px] text-slate-500 leading-snug">{s.detail}</div>
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            </SectionCard>

            <SectionCard
              title="By category"
              action={<span className="text-[10.5px] text-slate-500">{reports.length} notes</span>}
            >
              <ul className="space-y-1 text-[12.5px]">
                {categories.map((c) => {
                  const count = reports.filter((r) => r.category === c).length;
                  return (
                    <li key={c}>
                      <button
                        type="button"
                        onClick={() => setCategory(c)}
                        className={`w-full flex items-center justify-between py-1 px-1 rounded ${
                          category === c ? "bg-blue-50 text-[color:var(--brand-topbar)] font-medium" : "text-slate-700 hover:bg-slate-50"
                        }`}
                      >
                        <span>{c}</span>
                        <span className="text-[10.5px] text-slate-500">{count}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </SectionCard>
          </div>
        </div>
      </ModulePage>
  );
}

/* ── Static content for the corpus-level tiles ────────────────────── */

// Corpus is fixed (50 notes, 7 categories). No reason to re-bill the MAS
// to generate this every page load — ship it as static markdown.
const STATIC_CORPUS_BRIEF = `The Helix research corpus is **50 institutional-grade analyst notes** spanning **Equities, Fixed Income, Stress Testing, ESG, Climate, Macro, and Methodology** — fully searchable in natural language and joined to S&P 500 prices through \`report_ticker_mentions\`. Notes are cited (\`RPT-NNN\`) so every claim traces back to a source.

For cross-domain reads — e.g., how AI-infrastructure tickers have performed since the first AI-infra note — Helix AI joins the research with the live equity universe in one prompt.`;

const STATIC_CORPUS_NEXT_STEPS = `**Synthesize climate transition risk across the corpus**
\`\`\`ask
What does our research say about climate transition risk and portfolio positioning? Cite the key notes.
\`\`\`

**Compare IG vs HY credit positioning**
\`\`\`ask
What are the key differences in our research recommendations between investment-grade and high-yield credit positioning?
\`\`\`

**Explore equity sector views**
\`\`\`ask
Which S&P 500 sectors does our research favor or caution against, and what are the key drivers?
\`\`\``;

/* ── Ask-Helix-AI starters on /research sidebar ────────────────────── */

const ASK_STARTERS: { label: string; detail: string; question: string }[] = [
  {
    label: "Note volume by category",
    detail: "How the 50 notes are distributed across coverage areas",
    question:
      "How many analyst notes do we have in each category? Show the breakdown.",
  },
  {
    label: "Most-mentioned tickers",
    detail: "Which S&P 500 names our research touches most",
    question:
      "Which S&P 500 tickers are most frequently mentioned across our analyst notes? Top 10.",
  },
  {
    label: "Recent ESG coverage",
    detail: "ESG-category notes published in the last 90 days",
    question:
      "What ESG-category research notes have we published in the last 90 days? List them with summaries.",
  },
  {
    label: "Notes that mention AAPL",
    detail: "Cross-reference: which analyst notes touch Apple",
    question:
      "Which of our analyst notes mention AAPL? List each with the report_id, title, and date.",
  },
];

function FilterChip({
  active,
  label,
  count,
  onClick,
  muted,
}: {
  active: boolean;
  label: string;
  count: number;
  onClick: () => void;
  muted?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11.5px] border transition-colors ${
        active
          ? "border-[color:var(--brand-topbar)] bg-blue-50 text-[color:var(--brand-topbar)] font-medium"
          : muted
            ? "border-slate-200 bg-white text-slate-600 hover:border-slate-400"
            : "border-slate-300 bg-white text-slate-700 hover:border-slate-400"
      }`}
    >
      <span>{label}</span>
      <span
        className={`inline-flex items-center justify-center min-w-[16px] h-[14px] px-1 rounded-full text-[9.5px] font-semibold ${
          active ? "bg-[color:var(--brand-topbar)] text-white" : "bg-slate-100 text-slate-600"
        }`}
      >
        {count}
      </span>
    </button>
  );
}

const CATEGORY_TONES: Record<string, string> = {
  Equities:        "bg-blue-50 text-blue-700 border-blue-200",
  "Fixed Income":  "bg-violet-50 text-violet-700 border-violet-200",
  "Stress Testing": "bg-rose-50 text-rose-700 border-rose-200",
  ESG:             "bg-emerald-50 text-emerald-700 border-emerald-200",
  Climate:         "bg-cyan-50 text-cyan-700 border-cyan-200",
  Macro:           "bg-amber-50 text-amber-700 border-amber-200",
  Methodology:     "bg-slate-50 text-slate-700 border-slate-200",
};

function CategoryBadge({ category }: { category: string }) {
  const cls = CATEGORY_TONES[category] ?? "bg-slate-50 text-slate-700 border-slate-200";
  return (
    <span className={`text-[10px] uppercase tracking-wide font-semibold px-1.5 py-[1px] rounded border ${cls}`}>
      {category}
    </span>
  );
}
