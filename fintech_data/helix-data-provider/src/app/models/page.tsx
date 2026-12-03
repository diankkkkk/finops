import Link from "next/link";
import { ArrowRight, Boxes, Code2, LockKeyhole, Tags } from "lucide-react";
import { ModulePage } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { MODELS } from "@/lib/models";
import { relativeTimeShort } from "@/lib/relative-time";

export default function ModelsPage() {
  const analyticalModels = MODELS.filter((m) => m.category !== "Enrichment");
  const enrichmentServices = MODELS.filter((m) => m.category === "Enrichment");

  return (
    <ModulePage
      breadcrumb={[{ label: "Models" }]}
      title="Models"
      blurb="Analytical services you call against your data. Analytical Models compute new values (Climate VaR, factor risk, ESG forward scoring); Enrichment Services append reference columns to your holdings. Both delivered via REST API or a private execution environment."
      toolbar={<WhyDatabricks sectionId="models-catalog" />}
    >
      {/* Section: Analytical Models */}
      <section className="mb-10">
        <div className="flex items-end justify-between mb-3">
          <div>
            <div className="flex items-center gap-2 text-[11px] uppercase tracking-wide text-violet-700 font-semibold">
              <Boxes className="h-3.5 w-3.5" />
              <span>Analytical Models · {analyticalModels.length}</span>
            </div>
            <h2 className="mt-1 text-[18px] font-semibold text-slate-900">
              Run our models against your data — privately
            </h2>
            <p className="mt-1 text-[12.5px] text-slate-600 max-w-3xl">
              Climate VaR, factor risk, ESG forward scoring. Try with a small JSON payload via the API; upgrade to a private execution environment when you&apos;re ready to run real portfolios at scale.
            </p>
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {analyticalModels.map((m) => (
            <ModelCard key={m.id} m={m} accent="violet" />
          ))}
        </div>
      </section>

      {/* Section: Enrichment Services */}
      {enrichmentServices.length > 0 && (
        <section>
          <div className="flex items-end justify-between mb-3">
            <div>
              <div className="flex items-center gap-2 text-[11px] uppercase tracking-wide text-emerald-700 font-semibold">
                <Tags className="h-3.5 w-3.5" />
                <span>Enrichment Services · {enrichmentServices.length}</span>
              </div>
              <h2 className="mt-1 text-[18px] font-semibold text-slate-900">
                Send holdings, receive reference columns
              </h2>
              <p className="mt-1 text-[12.5px] text-slate-600 max-w-3xl">
                The lookup pattern, privately. You send a ticker + weight list; we return the same rows with GICS, ESG, climate, and factor reference columns appended. Your portfolio composition never leaves the private compute environment.
              </p>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {enrichmentServices.map((m) => (
              <ModelCard key={m.id} m={m} accent="emerald" />
            ))}
          </div>
        </section>
      )}
    </ModulePage>
  );
}

type Model = (typeof MODELS)[number];

function ModelCard({ m, accent }: { m: Model; accent: "violet" | "emerald" }) {
  const isEnrichment = accent === "emerald";
  const Icon = isEnrichment ? Tags : Boxes;
  const iconBg = isEnrichment ? "bg-emerald-50 text-emerald-600" : "bg-violet-50 text-violet-600";
  const hoverBorder = isEnrichment ? "hover:border-emerald-400" : "hover:border-violet-400";
  const hoverArrow = isEnrichment ? "group-hover:text-emerald-600" : "group-hover:text-violet-600";

  return (
    <Link
      href={`/models/${m.id}`}
      className={`group bg-white border border-slate-200 rounded-md p-5 ${hoverBorder} hover:shadow-sm transition-all flex flex-col`}
    >
      <div className="flex items-start justify-between gap-3 mb-2">
        <div className="flex items-center gap-2">
          <div className={`h-8 w-8 rounded inline-flex items-center justify-center shrink-0 ${iconBg}`}>
            <Icon className="h-4 w-4" />
          </div>
          <h3 className="text-[14.5px] font-semibold text-slate-900 leading-snug">
            {m.name}
          </h3>
        </div>
      </div>
      <p className="text-[12.5px] text-slate-600 leading-relaxed line-clamp-3 flex-1">
        {m.tagline}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-1">
        {m.tags.slice(0, 3).map((t) => (
          <span
            key={t}
            className="text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600"
          >
            {t}
          </span>
        ))}
      </div>
      <div className="mt-3 flex items-center gap-1.5">
        <ProductionModePill mode={m.productionMode} />
      </div>
      <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-[11.5px] text-slate-500 gap-2">
        <span className="flex items-center gap-2 min-w-0 truncate">
          <span className="font-mono text-slate-700">{m.version}</span>
          <span>·</span>
          <span className="truncate">Updated {relativeTimeShort(m.lastUpdated)}</span>
        </span>
        <ArrowRight className={`h-3.5 w-3.5 text-slate-400 ${hoverArrow} group-hover:translate-x-0.5 transition shrink-0`} />
      </div>
    </Link>
  );
}

function ProductionModePill({ mode }: { mode: "api" | "clean-room" }) {
  if (mode === "api") {
    return (
      <span className="inline-flex items-center gap-1 text-[10.5px] font-medium px-1.5 py-[1px] rounded-full border border-blue-200 bg-blue-50 text-[color:var(--brand-topbar)]">
        <Code2 className="h-2.5 w-2.5" />
        REST API
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-[10.5px] font-medium px-1.5 py-[1px] rounded-full border border-violet-200 bg-violet-50 text-violet-700">
      <LockKeyhole className="h-2.5 w-2.5" />
      Privacy-Enhancing
    </span>
  );
}
