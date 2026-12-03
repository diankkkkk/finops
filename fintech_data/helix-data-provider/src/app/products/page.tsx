"use client";

import { useMemo } from "react";
import Link from "next/link";
import { ArrowRight, Check, Database, Lock } from "lucide-react";
import { ModulePage } from "@/components/helix/module-page";
import { QualityBadge } from "@/components/helix/quality-badge";
import { AIReadyChips } from "@/components/helix/ai-ready-chips";
import { PRODUCTS } from "@/lib/products";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { usePersona } from "@/components/helix/persona-context";

export default function ProductsPage() {
  const { persona } = usePersona();

  // Re-order so the active persona's entitled datasets surface first.
  const entitled = useMemo(() => new Set(persona.entitlements), [persona.entitlements]);
  const sortedProducts = useMemo(
    () => [...PRODUCTS].sort((a, b) => {
      const ae = entitled.has(a.id) ? 0 : 1;
      const be = entitled.has(b.id) ? 0 : 1;
      return ae - be;
    }),
    [entitled],
  );

  return (
    <ModulePage
      breadcrumb={[{ label: "Datasets" }]}
      title="Datasets"
      blurb="Governed open-format (Iceberg-compatible) tables. Pull them into your warehouse via any cloud marketplace, query directly via SQL or Genie, or embed dashboards built on top. For models you run against your data, see Analytical models."
      toolbar={<WhyDatabricks sectionId="products-catalog" />}
    >
      <div className="mb-4 flex items-center gap-2 text-[11px] uppercase tracking-wide text-slate-500 font-semibold">
        <Database className="h-3.5 w-3.5" />
        <span>{PRODUCTS.length} datasets</span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {sortedProducts.map((p) => {
          const hasEntitlement = entitled.has(p.id);
          return (
            <Link
              key={p.id}
              href={`/products/${p.id}`}
              className={`group border rounded-md p-5 hover:shadow-sm transition-all flex flex-col ${
                hasEntitlement
                  ? "bg-white border-slate-200 hover:border-[color:var(--brand-topbar)]"
                  : "bg-slate-50/60 border-slate-200 hover:border-amber-300"
              }`}
            >
              <div className="flex items-start justify-between gap-3 mb-2">
                <div className="flex items-center gap-2">
                  <div className="h-8 w-8 rounded bg-blue-50 text-[color:var(--brand-topbar)] inline-flex items-center justify-center shrink-0">
                    <Database className="h-4 w-4" />
                  </div>
                  <h3 className="text-[14.5px] font-semibold text-slate-900 leading-snug">
                    {p.name}
                  </h3>
                </div>
                <EntitlementBadge entitled={hasEntitlement} tier={persona.tier} />
              </div>
              <p className="text-[12.5px] text-slate-600 leading-relaxed line-clamp-3 flex-1">
                {p.description}
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-1">
                {p.tags.slice(0, 3).map((t) => (
                  <span
                    key={t}
                    className="text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600"
                  >
                    {t}
                  </span>
                ))}
              </div>
              <div className="mt-3">
                <AIReadyChips product={p} size="sm" />
              </div>
              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-[11.5px] text-slate-500 gap-2">
                <span className="flex items-center gap-2 min-w-0">
                  <span className="font-mono">{p.rowCount} rows</span>
                  <span>·</span>
                  <QualityBadge product={p} size="sm" />
                </span>
                <ArrowRight className="h-3.5 w-3.5 text-slate-400 group-hover:text-[color:var(--brand-topbar)] group-hover:translate-x-0.5 transition shrink-0" />
              </div>
            </Link>
          );
        })}
      </div>

    </ModulePage>
  );
}

/**
 * Visible commercial signal on each dataset card. Tells the active
 * subscriber at a glance whether the dataset is included in their bundle,
 * available as a Trial preview, or behind an upgrade rail.
 */
function EntitlementBadge({
  entitled,
  tier,
}: {
  entitled: boolean;
  tier: "Enterprise" | "Standard" | "Trial";
}) {
  if (entitled) {
    // Trial users see "Trial license" to distinguish from a full
    // commercial license; everyone else just sees "Licensed".
    const label = tier === "Trial" ? "Trial license" : "Licensed";
    return (
      <span className="inline-flex items-center gap-1 text-[10px] uppercase tracking-wide font-semibold px-1.5 py-[1px] rounded-full border border-emerald-200 bg-emerald-50 text-emerald-700 shrink-0">
        <Check className="h-2.5 w-2.5" />
        {label}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-[10px] uppercase tracking-wide font-semibold px-1.5 py-[1px] rounded-full border border-amber-200 bg-amber-50 text-amber-700 shrink-0">
      <Lock className="h-2.5 w-2.5" />
      License required
    </span>
  );
}
