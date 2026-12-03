"use client";

import { useState } from "react";
import Link from "next/link";
import { ExternalLink, FileCode2, GitBranch, Ruler, Tag } from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { BrandedText } from "@/components/helix/branded-text";
import { buildFlatConcepts } from "@/lib/ontology-export";
import { METRIC_VIEWS, UNIVERSAL_METRIC_CONSUMERS, toMetricViewYaml } from "@/lib/metric-views";

/** Chip label + color per consumer kind. Per-metric Genie/dashboard chips carry
 *  a sub-label (the space/dashboard name); the universal surfaces don't. */
const CONSUMER_META: Record<string, { tag: string; cls: string }> = {
  genie:     { tag: "Genie",          cls: "bg-violet-50 text-violet-700 border-violet-200" },
  dashboard: { tag: "Dashboard",      cls: "bg-amber-50 text-amber-700 border-amber-200" },
  workbench: { tag: "SQL Workbench",  cls: "bg-sky-50 text-sky-700 border-sky-200" },
  dock:      { tag: "Ask Helix",      cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  mcp:       { tag: "MCP agents",     cls: "bg-indigo-50 text-indigo-700 border-indigo-200" },
  sql:       { tag: "Subscriber SQL", cls: "bg-teal-50 text-teal-700 border-teal-200" },
};

/**
 * Ontology Catalog — the live view of concept instances and the certified
 * UC Metric Views that operationalize them. The formal W3C OWL documentation
 * (classes, properties, prefixes) lives at /ontology/schema.
 */
export default function OntologyPage() {
  const concepts = buildFlatConcepts();
  // Tab toggle so the page doesn't require scrolling to reach the
  // metric views — the two sections are equal-rank content, not a
  // primary + secondary stack.
  const [tab, setTab] = useState<"concepts" | "metrics">("concepts");

  // Quick rollups for the KPI tiles.
  const standardsCount = new Set<string>();
  for (const c of concepts) {
    if (c.standardRefs) for (const r of c.standardRefs) standardsCount.add(r.standard);
  }

  return (
      <ModulePage
        breadcrumb={[{ label: "Ontology" }]}
        title="Helix Ontology"
        blurb="The live business glossary. Each term carries a definition, synonyms, taxonomic parent, mappings to FIBO / GICS / ISO / FRB standards, and (where applicable) the certified metric that operationalizes it. Looking for the formal schema view? Browse it on the Schema page."
        toolbar={
          <div className="flex items-center gap-2">
            <WhyDatabricks sectionId="ontology" />
            <Link
              href="/ontology/schema"
              className="h-8 px-3 inline-flex items-center gap-1.5 text-[12.5px] rounded border border-slate-300 hover:bg-slate-50 text-slate-700"
            >
              <FileCode2 className="h-3.5 w-3.5" />
              Schema
            </Link>
          </div>
        }
      >
        {/* KPI tiles */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
          <Tile label="Glossary terms"    value={String(concepts.length)} />
          <Tile label="Standards mapped"  value={String(standardsCount.size)} sub={[...standardsCount].join(" · ")} />
          <Tile label="Certified metrics" value={String(METRIC_VIEWS.length)} sub="Governed measures" />
          <Tile label="Products covered"  value="9" />
        </div>

        {/* Tab toggle — concepts vs metric views. Equal-rank content;
            without tabs the user has to scroll to the metric views. */}
        <div className="mb-4 inline-flex rounded-md border border-slate-200 bg-white p-0.5">
          <button
            type="button"
            onClick={() => setTab("concepts")}
            className={`inline-flex items-center gap-2 px-3 py-1.5 rounded text-[12.5px] font-medium transition-colors ${
              tab === "concepts"
                ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
            }`}
          >
            Business glossary terms
            <span
              className={`inline-flex items-center justify-center min-w-[20px] h-[18px] px-1.5 rounded-full text-[10.5px] font-semibold ${
                tab === "concepts" ? "bg-white/20 text-white" : "bg-slate-100 text-slate-600"
              }`}
            >
              {concepts.length}
            </span>
          </button>
          <button
            type="button"
            onClick={() => setTab("metrics")}
            className={`inline-flex items-center gap-2 px-3 py-1.5 rounded text-[12.5px] font-medium transition-colors ${
              tab === "metrics"
                ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
            }`}
          >
            Certified metrics
            <span
              className={`inline-flex items-center justify-center min-w-[20px] h-[18px] px-1.5 rounded-full text-[10.5px] font-semibold ${
                tab === "metrics" ? "bg-white/20 text-white" : "bg-slate-100 text-slate-600"
              }`}
            >
              {METRIC_VIEWS.length}
            </span>
          </button>
        </div>

        {/* Business Glossary Terms (the Databricks UC product name for
            governed business definitions; formally these are
            individuals of helix:Concept — that OWL framing lives on
            /ontology/schema where the schema language is load-bearing). */}
        {tab === "concepts" && (
        <SectionCard
          title="Business glossary terms"
          action={
            <span className="text-[11px] text-slate-500">
              See the formal{" "}
              <Link href="/ontology/schema" className="font-mono text-[color:var(--brand-topbar)] hover:underline">
                helix:Concept
              </Link>{" "}
              schema
            </span>
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full text-[12.5px] border-collapse">
              <thead>
                <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
                  <th className="py-2 pr-3 sticky top-0 bg-white">Term</th>
                  <th className="py-2 pr-3 sticky top-0 bg-white">Definition</th>
                  <th className="py-2 pr-3 sticky top-0 bg-white">Parent</th>
                  <th className="py-2 pr-3 sticky top-0 bg-white">Standards</th>
                  <th className="py-2 pr-3 sticky top-0 bg-white">Certified metric</th>
                  <th className="py-2 pr-3 sticky top-0 bg-white">Appears in</th>
                </tr>
              </thead>
              <tbody>
                {concepts.map((c) => (
                  <tr key={c.slug} id={c.slug} className="border-b border-slate-100 align-top">
                    <td className="py-2 pr-3">
                      <div className="font-semibold text-slate-900">{c.term}</div>
                      {c.aka && c.aka.length > 0 && (
                        <div className="text-[10.5px] text-slate-500 mt-0.5">
                          aka {c.aka.join(", ")}
                        </div>
                      )}
                      <div className="font-mono text-[10px] text-slate-400 mt-0.5">
                        helix:{c.slug}
                      </div>
                    </td>
                    <td className="py-2 pr-3 max-w-md">
                      <div className="text-slate-700 leading-snug">{c.definition}</div>
                      {c.source && (
                        <div className="text-[10.5px] text-slate-500 mt-0.5">
                          Source: {c.source}
                        </div>
                      )}
                    </td>
                    <td className="py-2 pr-3">
                      {c.parent ? (
                        <span className="inline-flex items-center gap-1 text-slate-700">
                          <GitBranch className="h-3 w-3 text-slate-400" />
                          {c.parent}
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="py-2 pr-3">
                      {c.standardRefs && c.standardRefs.length > 0 ? (
                        <div className="flex flex-col gap-0.5">
                          {c.standardRefs.map((r) => (
                            <a
                              key={`${r.standard}-${r.id}`}
                              href={r.url ?? "#"}
                              target={r.url ? "_blank" : undefined}
                              rel={r.url ? "noopener noreferrer" : undefined}
                              className={`inline-flex items-center gap-1.5 ${
                                r.url ? "hover:underline" : "cursor-default"
                              }`}
                            >
                              <span className="font-mono text-[10px] px-1 py-0.5 rounded bg-blue-50 text-[color:var(--brand-topbar)] font-medium shrink-0">
                                {r.standard}
                              </span>
                              <span className="font-mono text-[10.5px] text-slate-700">
                                {r.id}
                              </span>
                              {r.url && <ExternalLink className="h-2.5 w-2.5 text-slate-400" />}
                            </a>
                          ))}
                        </div>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="py-2 pr-3">
                      {c.metricViews.length > 0 ? (
                        <div className="flex flex-col gap-0.5">
                          {c.metricViews.map((m) => (
                            <a
                              key={m.id}
                              href={`#metric-${m.id}`}
                              className="inline-flex items-center gap-1.5 hover:underline"
                              title={m.description}
                            >
                              <Ruler className="h-3 w-3 text-emerald-600 shrink-0" />
                              <span className="font-mono text-[10.5px] text-[color:var(--brand-topbar)]">
                                {m.name}
                              </span>
                            </a>
                          ))}
                        </div>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="py-2 pr-3">
                      <div className="flex flex-col gap-0.5">
                        {c.appearsIn.map((a) => (
                          <Link
                            key={a.productId}
                            href={`/products/${a.productId}`}
                            className="text-[color:var(--brand-topbar)] hover:underline text-[11.5px]"
                          >
                            {a.productName}
                          </Link>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SectionCard>
        )}

        {/* Certified Metric Views */}
        {tab === "metrics" && (
        <div>
          <SectionCard
            title="Certified metrics"
            action={
              <span className="text-[11px] text-slate-500">
                Governed measures · published once, resolved everywhere
              </span>
            }
          >
            <p className="text-[12.5px] text-slate-600 leading-relaxed mb-2.5">
              Each metric below is a governed business measure with declared dimensions and aggregations.
              Every surface resolves the <em>same</em> canonical computation, so &quot;YTD return&quot; means
              the same thing whether asked in natural language, queried in SQL, or read from a dashboard tile.
              Each metric is tagged with the glossary term it implements; the chips on each card show the
              <em>specific</em> Genie space and dashboard it powers.
            </p>

            {/* Universal consumers — identical for every metric, so stated once
                here instead of repeated in each card. */}
            <div className="flex flex-wrap items-center gap-1.5 mb-4">
              <span className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 mr-0.5">
                Every metric also resolves in
              </span>
              {UNIVERSAL_METRIC_CONSUMERS.map((cn, i) => {
                const meta = CONSUMER_META[cn.kind];
                const chip = (
                  <span className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10.5px] font-medium border ${meta.cls}`}>
                    {meta.tag}
                  </span>
                );
                return cn.href ? (
                  <Link key={`${cn.kind}-${i}`} href={cn.href}>{chip}</Link>
                ) : (
                  <span key={`${cn.kind}-${i}`}>{chip}</span>
                );
              })}
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {METRIC_VIEWS.map((m) => {
                const conceptSlug = m.implementsConcept
                  .toLowerCase()
                  .replace(/[^a-z0-9\s-]/g, "")
                  .replace(/\s+/g, "-");
                return (
                  <div
                    key={m.id}
                    id={`metric-${m.id}`}
                    className="bg-white border border-slate-200 rounded-md overflow-hidden scroll-mt-20"
                  >
                    <div className="px-4 py-3 border-b border-slate-100">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="inline-flex items-center gap-2">
                            <Ruler className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                            <span className="font-mono text-[13px] text-slate-900 font-semibold">
                              {m.name}
                            </span>
                          </div>
                          <div className="font-mono text-[10.5px] text-slate-500 mt-0.5">
                            {m.fullName}
                          </div>
                        </div>
                        <div className="text-right shrink-0">
                          <div className="text-[10.5px] text-slate-500">v{m.version}</div>
                          <div className="text-[10px] text-slate-400">Updated {m.lastUpdated}</div>
                        </div>
                      </div>
                      <p className="text-[12px] text-slate-600 leading-relaxed mt-2">{m.description}</p>
                      <div className="flex flex-wrap gap-1.5 mt-2.5 items-center">
                        <span className="text-[10.5px] text-slate-500">Implements:</span>
                        <a
                          href={`#${conceptSlug}`}
                          className="inline-flex items-center gap-1 text-[10.5px] font-medium px-1.5 py-0.5 rounded bg-blue-50 text-[color:var(--brand-topbar)] hover:bg-blue-100"
                        >
                          <Tag className="h-2.5 w-2.5" />
                          {m.implementsConcept}
                        </a>
                        <span className="text-[10.5px] text-slate-500 ml-2">Sources:</span>
                        {m.sourceProductIds.map((pid) => (
                          <Link
                            key={pid}
                            href={`/products/${pid}`}
                            className="text-[10.5px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 hover:bg-slate-200"
                          >
                            {pid}
                          </Link>
                        ))}
                      </div>
                    </div>

                    <div className="px-4 py-3 border-b border-slate-100 grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 mb-1">
                          Measures
                        </div>
                        <ul className="space-y-1.5">
                          {m.measures.map((me) => (
                            <li key={me.name} className="text-[11.5px]">
                              <span className="font-mono text-slate-900">{me.name}</span>
                              <div className="text-slate-500 leading-snug">{me.description}</div>
                            </li>
                          ))}
                        </ul>
                      </div>
                      <div>
                        <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 mb-1">
                          Dimensions
                        </div>
                        <ul className="space-y-1.5">
                          {m.dimensions.map((d) => (
                            <li key={d.name} className="text-[11.5px]">
                              <span className="font-mono text-slate-900">{d.name}</span>
                              <div className="text-slate-500 leading-snug">{d.description}</div>
                            </li>
                          ))}
                        </ul>
                      </div>
                    </div>

                    <div className="px-4 py-3 border-b border-slate-100">
                      <div className="text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
                        Powers
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {m.consumers.map((cn, i) => {
                          const meta = CONSUMER_META[cn.kind];
                          const chip = (
                            <span
                              className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10.5px] font-medium border ${meta.cls}`}
                            >
                              {meta.tag}{cn.label ? ` · ${cn.label}` : ""}
                            </span>
                          );
                          return cn.href ? (
                            <Link key={`${cn.kind}-${cn.label ?? ""}-${i}`} href={cn.href}>
                              {chip}
                            </Link>
                          ) : (
                            <span key={`${cn.kind}-${cn.label ?? ""}-${i}`}>{chip}</span>
                          );
                        })}
                      </div>
                    </div>

                    <details className="group">
                      <summary className="px-4 py-2 text-[11px] text-slate-600 cursor-pointer hover:bg-slate-50 inline-flex items-center gap-1.5 select-none">
                        <FileCode2 className="h-3 w-3" />
                        View metric definition
                        <span className="text-slate-400 group-open:hidden">▾</span>
                        <span className="text-slate-400 hidden group-open:inline">▴</span>
                      </summary>
                      <pre className="bg-slate-900 text-slate-100 text-[10.5px] leading-relaxed font-mono px-4 py-3 overflow-x-auto whitespace-pre">
{toMetricViewYaml(m)}
                      </pre>
                    </details>
                  </div>
                );
              })}
            </div>
          </SectionCard>
        </div>
        )}
      </ModulePage>
  );
}

function Tile({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4">
      <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">
        {label}
      </div>
      <div className="mt-1 text-[20px] font-semibold text-slate-900 tabular-nums">
        {value}
      </div>
      {sub && <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>}
    </div>
  );
}
