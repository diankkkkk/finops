import Link from "next/link";
import { ArrowRight, Database, ScrollText } from "lucide-react";
import {
  KpiTile,
  ModulePage,
  SectionCard,
} from "@/components/helix/module-page";
import { QualityBadge } from "@/components/helix/quality-badge";
import { BrandedText } from "@/components/helix/branded-text";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { PRODUCTS } from "@/lib/products";

export default function DataExplorerPage() {
  // Pull tile stats from PRODUCTS — single source of truth.
  const schemas = new Set(
    PRODUCTS.map((p) => p.table.split(".").slice(0, 2).join(".")),
  );
  const sources = new Set(PRODUCTS.map((p) => p.source));
  const totalRows = PRODUCTS.reduce((acc, p) => {
    const n = Number(p.rowCount.replace(/[^\d]/g, ""));
    return acc + (Number.isFinite(n) ? n : 0);
  }, 0);

  return (
      <ModulePage
        breadcrumb={[
          { label: "Apps", href: "/apps" },
          { label: "Data Explorer" },
        ]}
        title="Data Explorer"
        blurb="Browse the datasets that power the Helix demo. Every Genie use case is grounded on tables in the governed catalog."
        toolbar={<WhyDatabricks sectionId="data-explorer" />}
      >
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
          <KpiTile
            label="Datasets"
            value={String(PRODUCTS.length)}
            sub={`${schemas.size} schemas`}
          />
          <KpiTile
            label="Total rows"
            value={`${(totalRows / 1000).toFixed(0)}K+`}
          />
          <KpiTile
            label="Sources"
            value={String(sources.size)}
            sub={<BrandedText>{[...sources].join(", ")}</BrandedText>}
          />
          <KpiTile label="Refresh" value="Daily" />
        </div>

        <SectionCard title="Datasets">
          <table className="w-full text-[13px]">
            <thead>
              <tr className="text-left text-[11px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Rows</th>
                <th className="py-2 pr-3">Source</th>
                <th className="py-2 pr-3">Quality</th>
                <th className="py-2 pr-3">Table</th>
                <th className="py-2 pr-0"></th>
              </tr>
            </thead>
            <tbody>
              {PRODUCTS.map((p) => (
                <tr
                  key={p.id}
                  className="border-b border-slate-100 group cursor-pointer"
                >
                  <DatasetCell product={p}>
                    <div className="flex items-start gap-2">
                      <Database className="h-3.5 w-3.5 text-slate-400 mt-0.5 shrink-0 group-hover:text-[color:var(--brand-topbar)]" />
                      <div>
                        <div className="font-medium text-slate-900 group-hover:text-[color:var(--brand-topbar)]">
                          {p.name}
                        </div>
                        <div className="text-[12px] text-slate-500 mt-0.5 line-clamp-2">
                          {p.description}
                        </div>
                      </div>
                    </div>
                  </DatasetCell>
                  <DatasetCell product={p}>
                    <span className="font-mono text-slate-700">{p.rowCount}</span>
                  </DatasetCell>
                  <DatasetCell product={p}>
                    <span className="text-slate-700">{p.source}</span>
                  </DatasetCell>
                  <DatasetCell product={p}>
                    <QualityBadge product={p} size="sm" />
                  </DatasetCell>
                  <DatasetCell product={p}>
                    <span className="font-mono text-[11.5px] text-slate-600 break-all">
                      {p.table}
                    </span>
                  </DatasetCell>
                  <DatasetCell product={p}>
                    <ArrowRight className="h-3.5 w-3.5 text-slate-300 group-hover:text-[color:var(--brand-topbar)] group-hover:translate-x-0.5 transition" />
                  </DatasetCell>
                </tr>
              ))}
            </tbody>
          </table>
        </SectionCard>

        <div className="mt-5">
          <SectionCard
            title="Documentation"
            action={<ScrollText className="h-4 w-4 text-slate-400" />}
          >
            <p className="text-[13px] text-slate-600 leading-relaxed">
              Click any dataset above to see its full schema, ontology, sample
              SQL, and access methods. To explore the data conversationally,
              jump into a{" "}
              <Link
                href="/apps"
                className="text-[color:var(--brand-topbar)] hover:underline"
              >
                Genie use case <ArrowRight className="inline h-3 w-3" />
              </Link>
              .
            </p>
          </SectionCard>
        </div>
      </ModulePage>
  );
}

/**
 * Wraps each `<td>` cell with a `<Link>` that fills the cell, so any click on
 * the row routes to /products/[id]. We can't nest `<a>` inside `<tr>` per
 * HTML rules, so the link goes on each cell.
 */
function DatasetCell({
  product,
  children,
}: {
  product: { id: string };
  children: React.ReactNode;
}) {
  return (
    <td className="py-2.5 pr-3 align-top group-hover:bg-slate-50">
      <Link
        href={`/products/${product.id}`}
        className="block h-full w-full"
      >
        {children}
      </Link>
    </td>
  );
}
