import Link from "next/link";
import { ArrowRight, Database, Link2 } from "lucide-react";
import { getProduct, type Product } from "@/lib/products";

/**
 * Subscriber-facing "Related products" — companion datasets you'd JOIN with
 * this product. The "relation" column from PRODUCTS (upstream/downstream) is
 * provider-internal lineage language; this component re-frames it as
 * actionable info for the data consumer:
 *
 *   - The join keys derived from common column names
 *   - A short snippet of the related product's description
 *   - A link to its detail page
 */
export function RelatedProducts({ product }: { product: Product }) {
  const baseCols = new Set(product.columns.map((c) => c.name));
  const items = product.related
    .map((r) => getProduct(r.id))
    .filter((p): p is Product => !!p)
    .map((p) => {
      const joinKeys = p.columns
        .map((c) => c.name)
        .filter((n) => baseCols.has(n));
      return { product: p, joinKeys };
    });

  if (items.length === 0) {
    return (
      <p className="text-[13px] text-slate-500">
        No related products configured for this dataset yet.
      </p>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      {items.map(({ product: p, joinKeys }) => (
        <Link
          key={p.id}
          href={`/products/${p.id}`}
          className="group border border-slate-200 rounded-md p-4 bg-white hover:border-[color:var(--brand-topbar)] hover:shadow-sm transition-all"
        >
          <div className="flex items-start justify-between gap-3 mb-1.5">
            <div className="flex items-center gap-2 min-w-0">
              <Database className="h-3.5 w-3.5 text-[color:var(--brand-topbar)] shrink-0" />
              <span className="text-[13.5px] font-semibold text-slate-900 group-hover:text-[color:var(--brand-topbar)] truncate">
                {p.name}
              </span>
            </div>
            <ArrowRight className="h-3.5 w-3.5 text-slate-400 group-hover:text-[color:var(--brand-topbar)] group-hover:translate-x-0.5 transition shrink-0" />
          </div>
          <div className="font-mono text-[10.5px] text-slate-500 mb-2 break-all">
            {p.table}
          </div>
          <p className="text-[12px] text-slate-600 leading-relaxed line-clamp-2">
            {p.description}
          </p>
          <div className="mt-3 pt-3 border-t border-slate-100">
            {joinKeys.length > 0 ? (
              <div className="flex items-center gap-1.5 text-[11.5px]">
                <Link2 className="h-3 w-3 text-slate-400 shrink-0" />
                <span className="text-slate-600">Joins on</span>
                <span className="flex flex-wrap gap-1">
                  {joinKeys.map((k) => (
                    <code
                      key={k}
                      className="font-mono px-1.5 py-0.5 rounded bg-blue-50 text-[color:var(--brand-topbar)] text-[10.5px]"
                    >
                      {k}
                    </code>
                  ))}
                </span>
              </div>
            ) : (
              <div className="text-[11.5px] text-slate-500 italic">
                Companion dataset · no shared join key
              </div>
            )}
          </div>
        </Link>
      ))}
    </div>
  );
}
