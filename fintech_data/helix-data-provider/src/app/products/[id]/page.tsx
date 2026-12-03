import Link from "next/link";
import { notFound } from "next/navigation";
import { ChevronRight } from "lucide-react";
import { QualityBadge } from "@/components/helix/quality-badge";
import { AIReadyChips } from "@/components/helix/ai-ready-chips";
import { GetDataActions } from "@/components/helix/get-data-actions";
import { ProductDetailTabs } from "@/components/helix/product-detail-tabs";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { BrandedText } from "@/components/helix/branded-text";
import { PRODUCTS, getProduct } from "@/lib/products";
import { getProductExtras } from "@/lib/product-extras";

export function generateStaticParams() {
  return PRODUCTS.map((p) => ({ id: p.id }));
}

export default async function ProductDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const product = getProduct(id);
  if (!product) notFound();
  const extras = getProductExtras(id);

  return (
      <div className="px-10 py-6 h-full overflow-auto">
        {/* Breadcrumb */}
        <nav className="flex items-center gap-1 text-[12px] text-slate-500 mb-3 min-w-0">
          <Link href="/products" className="hover:text-slate-900">Products</Link>
          <ChevronRight className="h-3 w-3" />
          <span className="text-slate-900 font-medium truncate">{product.name}</span>
        </nav>

        {/* Header — title, Get-data CTA, description, metadata.
            Domain chips are neutralized (slate, not blue) so they don't
            visually fight with the blue active tab indicator below. */}
        <div className="pb-6 border-b border-slate-200">
          <div className="flex items-start justify-between gap-4 mb-3">
            <h1 className="text-[28px] font-semibold tracking-tight text-slate-900">
              <BrandedText>{product.name}</BrandedText>
            </h1>
            <div className="shrink-0 flex items-center gap-2">
              <WhyDatabricks sectionId="product-detail" />
              <GetDataActions product={product} />
            </div>
          </div>
          <p className="text-[13.5px] text-slate-700 leading-relaxed max-w-3xl">
            <BrandedText>{product.description}</BrandedText>
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-2 text-[12px]">
            {product.domains.map((d) => (
              <span
                key={d}
                className="px-2 py-0.5 rounded text-slate-700 bg-slate-100 border border-slate-200"
              >
                {d}
              </span>
            ))}
            <span className="text-slate-300 mx-1">·</span>
            <span className="text-slate-600">
              Source: <span className="text-slate-900 font-medium"><BrandedText>{product.source}</BrandedText></span>
            </span>
            <span className="text-slate-300 mx-1">·</span>
            <span className="text-slate-600">
              <span className="font-mono text-slate-900">{product.rowCount}</span> rows
            </span>
            <span className="text-slate-300 mx-1">·</span>
            <QualityBadge product={product} />
            <span className="text-slate-300 mx-1">·</span>
            <AIReadyChips product={product} />
          </div>
        </div>

        {/* Key Information — Use Cases / Benefits / Features.
            Sits above the deep-dive tabs so the narrative lands before schema/SQL. */}
        {extras && (
          <section className="mt-6 mb-6 border-b border-slate-200 pb-6">
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <BulletPanel title="Use Cases" items={extras.useCases} />
              <BulletPanel title="Benefits"  items={extras.benefits} />
              <BulletPanel title="Features"  items={extras.features} />
            </div>
          </section>
        )}

        {/* Tabs — deep-dive technical detail (schema, SQL, semantic search, etc.). */}
        <ProductDetailTabs product={product} />
      </div>
  );
}

/**
 * One column of the Key Information panel. Plain section heading + standard
 * disc-bulleted list, S&P / institutional-listing style — no icons, no color
 * accents competing with the rest of the page.
 */
function BulletPanel({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-5">
      <h2 className="text-[14px] font-semibold text-slate-900 mb-3">{title}</h2>
      <ul className="list-disc pl-5 space-y-1.5 marker:text-slate-400">
        {items.map((it, i) => (
          <li key={i} className="text-[12.5px] text-slate-700 leading-relaxed">
            <BrandedText>{it}</BrandedText>
          </li>
        ))}
      </ul>
    </div>
  );
}
