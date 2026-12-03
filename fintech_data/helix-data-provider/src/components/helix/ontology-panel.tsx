"use client";

import { useState } from "react";
import Link from "next/link";
import { ExternalLink, GitBranch, Ruler, Tag } from "lucide-react";
import type { Product, StandardRef } from "@/lib/products";
import { metricsForConcept, metricsUsingProduct } from "@/lib/metric-views";

/**
 * Ontology panel — surfaces the formal concepts referenced by a dataset, with
 * synonyms, parent terms, machine-readable cross-references to industry
 * standards (FIBO, GICS, ISO, FRED, FRB, XBRL US GAAP, etc.), and the certified
 * UC Metric Views that operationalize those concepts on top of this product.
 *
 * IA mirrors the governance Ontology page (`/ontology`):
 *   • Tab toggle: Business glossary terms / Certified metrics
 *   • Count badges (circles) on each tab so analysts know what's there
 *   without clicking
 * The styling is intentionally identical so the two surfaces feel like
 * the same governance concept viewed at different scopes (one dataset vs.
 * the full ontology).
 */
export function OntologyPanel({ product }: { product: Product }) {
  const productMetrics = metricsUsingProduct(product.id);
  const concepts = product.concepts ?? [];
  const hasConcepts = concepts.length > 0;
  const hasMetrics = productMetrics.length > 0;

  // Default to whichever tab has content. If both, prefer the glossary
  // (matches the governance page's default).
  const [tab, setTab] = useState<"concepts" | "metrics">(
    hasConcepts ? "concepts" : "metrics",
  );

  if (!hasConcepts && !hasMetrics) {
    return (
      <p className="text-[13px] text-slate-500">
        No ontology concepts or certified metrics configured for this dataset yet.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <div className="inline-flex rounded-md border border-slate-200 bg-white p-0.5">
        <TabButton
          active={tab === "concepts"}
          onClick={() => setTab("concepts")}
          label="Business glossary terms"
          count={concepts.length}
          disabled={!hasConcepts}
        />
        <TabButton
          active={tab === "metrics"}
          onClick={() => setTab("metrics")}
          label="Certified metrics"
          count={productMetrics.length}
          disabled={!hasMetrics}
        />
      </div>

      {tab === "concepts" && hasConcepts && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {concepts.map((c) => {
            const metrics = metricsForConcept(c.term);
            return (
              <div
                key={c.term}
                className="border border-slate-200 rounded-md p-3.5 bg-white hover:border-slate-300 transition-colors flex flex-col"
              >
                <div className="text-[13px] font-semibold text-slate-900 mb-0.5">
                  {c.term}
                </div>
                {c.aka && c.aka.length > 0 && (
                  <div className="text-[10.5px] text-slate-500 mb-1.5">
                    <span className="uppercase tracking-wide font-medium">Also: </span>
                    {c.aka.join(" · ")}
                  </div>
                )}
                <p className="text-[12px] text-slate-600 leading-relaxed mb-2 flex-1">
                  {c.definition}
                </p>

                {(c.parent || c.source) && (
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10.5px] text-slate-500 mb-2">
                    {c.parent && (
                      <span className="inline-flex items-center gap-1">
                        <GitBranch className="h-2.5 w-2.5" />
                        <span className="uppercase tracking-wide font-medium">Parent:</span>
                        <span className="text-slate-700">{c.parent}</span>
                      </span>
                    )}
                    {c.source && (
                      <span className="inline-flex items-center gap-1">
                        <span className="uppercase tracking-wide font-medium">Source:</span>
                        <span className="text-slate-700">{c.source}</span>
                      </span>
                    )}
                  </div>
                )}

                {c.standardRefs && c.standardRefs.length > 0 && (
                  <div className="pt-2 mt-1 border-t border-slate-100 flex flex-col gap-1">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 inline-flex items-center gap-1">
                      <Tag className="h-2.5 w-2.5" /> Standards
                    </div>
                    {c.standardRefs.map((r) => (
                      <StandardRefRow key={`${r.standard}-${r.id}`} stdRef={r} />
                    ))}
                  </div>
                )}

                {metrics.length > 0 && (
                  <div className="pt-2 mt-2 border-t border-slate-100 flex flex-col gap-1">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 inline-flex items-center gap-1">
                      <Ruler className="h-2.5 w-2.5" /> Certified metric
                    </div>
                    {metrics.map((m) => (
                      <Link
                        key={m.id}
                        href={`/ontology#metric-${m.id}`}
                        className="inline-flex items-center gap-1.5 hover:bg-slate-50 rounded px-1 -mx-1 py-0.5"
                        title={m.description}
                      >
                        <Ruler className="h-2.5 w-2.5 text-emerald-600 shrink-0" />
                        <span className="font-mono text-[10.5px] text-[color:var(--brand-topbar)] truncate">
                          {m.name}
                        </span>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {tab === "metrics" && hasMetrics && (
        <div className="border border-slate-200 rounded-md bg-white p-4">
          <p className="text-[11.5px] text-slate-600 leading-relaxed mb-3">
            These Unity Catalog Metric Views declare measures + dimensions on top
            of this table (and related ones). Genie spaces and AI/BI dashboards
            resolve to the same canonical computation, so every consumer gets the
            same number for the same metric.
          </p>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-2.5">
            {productMetrics.map((m) => (
              <Link
                key={m.id}
                href={`/ontology#metric-${m.id}`}
                className="group border border-slate-200 rounded-md p-3 bg-white hover:border-emerald-300 hover:shadow-sm transition"
              >
                <div className="flex items-start justify-between gap-2 mb-1">
                  <div className="min-w-0">
                    <div className="inline-flex items-center gap-1.5">
                      <Ruler className="h-3 w-3 text-emerald-600 shrink-0" />
                      <span className="font-mono text-[12.5px] text-slate-900 font-semibold truncate">
                        {m.name}
                      </span>
                    </div>
                    <div className="font-mono text-[10px] text-slate-500 mt-0.5 truncate">
                      {m.fullName}
                    </div>
                  </div>
                  <span className="text-[10.5px] text-slate-500 font-mono shrink-0">
                    v{m.version}
                  </span>
                </div>
                <p className="text-[11.5px] text-slate-600 leading-snug mb-2">
                  {m.description}
                </p>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[10px] text-slate-500">Implements:</span>
                  <span className="text-[10.5px] font-medium px-1.5 py-0.5 rounded bg-blue-50 text-[color:var(--brand-topbar)]">
                    {m.implementsConcept}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/** Tab pill with count badge — matches the governance /ontology page styling
 *  so the two surfaces feel like the same control. */
function TabButton({
  active,
  onClick,
  label,
  count,
  disabled,
}: {
  active: boolean;
  onClick: () => void;
  label: string;
  count: number;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center gap-2 px-3 py-1.5 rounded text-[12.5px] font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${
        active
          ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
          : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
      }`}
    >
      {label}
      <span
        className={`inline-flex items-center justify-center min-w-[20px] h-[18px] px-1.5 rounded-full text-[10.5px] font-semibold ${
          active ? "bg-white/20 text-white" : "bg-slate-100 text-slate-600"
        }`}
      >
        {count}
      </span>
    </button>
  );
}

function StandardRefRow({ stdRef }: { stdRef: StandardRef }) {
  const inner = (
    <>
      <span className="font-mono text-[10.5px] px-1.5 py-0.5 rounded bg-blue-50 text-[color:var(--brand-topbar)] font-medium shrink-0">
        {stdRef.standard}
      </span>
      <span className="font-mono text-[10.5px] text-slate-700 truncate">
        {stdRef.id}
      </span>
      {stdRef.url && <ExternalLink className="h-2.5 w-2.5 text-slate-400 shrink-0" />}
    </>
  );

  if (stdRef.url) {
    return (
      <a
        href={stdRef.url}
        target="_blank"
        rel="noopener noreferrer"
        className="flex items-center gap-1.5 hover:bg-slate-50 rounded px-1 -mx-1 py-0.5"
      >
        {inner}
      </a>
    );
  }
  return (
    <div className="flex items-center gap-1.5 px-1 -mx-1 py-0.5">{inner}</div>
  );
}
