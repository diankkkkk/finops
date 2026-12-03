"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, ChevronDown, Share2, Store } from "lucide-react";
import { ShareModal } from "@/components/helix/share-button";
import { getListingForProduct } from "@/lib/marketplace";
import type { Product } from "@/lib/products";

/**
 * Compact "Get from Store" CTA for product AND model detail headers.
 *
 * The "Get from Store" button opens a dropdown of marketplaces the
 * publisher's catalog is listed on — Databricks, Snowflake, AWS Data
 * Exchange, Google Cloud Analytics Hub. The narrative: publish ONCE,
 * surface in every cloud's native marketplace via open protocols
 * (Delta Sharing, Iceberg REST, UC Federation for datasets; managed
 * Model Serving + Native App / Bedrock for models). One publication,
 * every consumer surface.
 *
 * "Direct share" only renders for products (kind="product") — it mints
 * a per-recipient Delta Share targeting the named partner's UC
 * metastore. Models are endpoint-based and don't share a table, so we
 * suppress that button for kind="model".
 */

type StoreOption = {
  id: string;
  label: string;
  cloudForProduct: string;
  cloudForModel: string;
  logoSrc: string;
  href: (entityId: string) => string;
  badge?: string;
};

const STORES: StoreOption[] = [
  {
    id: "databricks",
    label: "Databricks Marketplace",
    cloudForProduct: "Cross-cloud · open Delta Sharing",
    cloudForModel: "Managed Model Serving · cross-cloud",
    logoSrc: "/logos/databricks.svg",
    href: () => "https://marketplace.databricks.com/?itm_source=www&itm_category=product&itm_page=marketplace&itm_location=body&itm_component=hero",
    badge: "Open",
  },
  {
    id: "snowflake",
    label: "Snowflake Marketplace",
    cloudForProduct: "Snowflake-native via Iceberg / open Delta Sharing",
    cloudForModel: "Snowflake-native via Native App / Cortex",
    logoSrc: "/logos/snowflake.svg",
    href: () => "https://app.snowflake.com/marketplace",
  },
  {
    id: "aws",
    label: "AWS Data Exchange",
    cloudForProduct: "AWS-native via Iceberg REST catalog",
    cloudForModel: "AWS-native via Bedrock / SageMaker",
    logoSrc: "/logos/redshift.svg",
    href: () => "https://aws.amazon.com/data-exchange/",
  },
  {
    id: "gcp",
    label: "Google Cloud Analytics Hub",
    cloudForProduct: "BigQuery-native via Iceberg / BigLake",
    cloudForModel: "GCP-native via Vertex AI / Model Garden",
    logoSrc: "/logos/bigquery.svg",
    href: () => "https://cloud.google.com/analytics-hub",
  },
];

/** Generic entity shape — accepts either a Product or a Model. */
export type StoreEntity = {
  id: string;
  name: string;
  /** Fully-qualified UC table name. Required for kind="product"; ignored
   *  for kind="model" (models are endpoints, not tables). */
  table?: string;
};

export function GetDataActions({
  product,
  entity,
  kind = "product",
}: {
  /** @deprecated pass `entity={product}` and `kind="product"` instead */
  product?: Product;
  entity?: StoreEntity;
  kind?: "product" | "model";
}) {
  const [shareOpen, setShareOpen] = useState(false);
  const [dropOpen, setDropOpen] = useState(false);
  const dropRef = useRef<HTMLDivElement>(null);
  // Back-compat: if the older `product` prop is passed, treat it as the
  // entity. New call sites should pass `entity` + `kind` explicitly.
  const e = entity ?? (product ? { id: product.id, name: product.name, table: product.table } : null);
  const listing = e ? getListingForProduct(e.id) : undefined;

  useEffect(() => {
    if (!dropOpen) return;
    const onDown = (e: MouseEvent) => {
      if (dropRef.current && !dropRef.current.contains(e.target as Node)) {
        setDropOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDropOpen(false);
    };
    window.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [dropOpen]);

  if (!e) return null;
  const isProduct = kind === "product";
  const storesForEntity = STORES.map((s) =>
    isProduct && s.id === "databricks" && listing?.externalUrl
      ? { ...s, href: () => listing.externalUrl }
      : s,
  );
  const blurb = isProduct
    ? "Helix publishes once as open-format Iceberg / Delta tables. The same dataset surfaces on every cloud's marketplace via open protocols — no per-target pipelines."
    : "Helix publishes the model once via Mosaic AI Model Serving. The same endpoint surfaces on every cloud's marketplace + native model catalog (Bedrock, Vertex, Cortex) — no per-target deployment.";

  return (
    <div className="flex items-center gap-2">
      <div className="relative" ref={dropRef}>
        <button
          type="button"
          onClick={() => setDropOpen((v) => !v)}
          className="inline-flex items-center gap-1.5 h-9 px-4 rounded text-[13px] font-semibold text-white hover:opacity-90"
          style={{ background: "var(--brand-topbar)" }}
          aria-expanded={dropOpen}
          aria-haspopup="menu"
        >
          <Store className="h-3.5 w-3.5" />
          Get from Store
          <ChevronDown className={`h-3.5 w-3.5 transition-transform ${dropOpen ? "rotate-180" : ""}`} />
        </button>

        {dropOpen && (
          <div
            role="menu"
            className="absolute right-0 top-full mt-1.5 w-[360px] bg-white border border-slate-200 rounded-md shadow-lg z-30 overflow-hidden"
          >
            <div className="px-3 py-2 border-b border-slate-100 bg-slate-50">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Available on
              </div>
              <div className="text-[11.5px] text-slate-500 mt-0.5 leading-relaxed">
                {blurb}
              </div>
            </div>
            <ul className="py-1">
              {storesForEntity.map((s) => (
                <li key={s.id}>
                  <a
                    href={s.href(e.id)}
                    target="_blank"
                    rel="noopener noreferrer"
                    role="menuitem"
                    className="flex items-center gap-3 px-3 py-2.5 hover:bg-slate-50"
                    onClick={() => setDropOpen(false)}
                  >
                    <span className="h-7 w-7 inline-flex items-center justify-center rounded bg-white border border-slate-200 shrink-0">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={s.logoSrc} alt="" className="h-4 w-4" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-1.5">
                        <span className="text-[13px] font-medium text-slate-900 truncate">
                          {s.label}
                        </span>
                        {s.badge && (
                          <span className="text-[9.5px] font-semibold uppercase tracking-wide px-1 py-[1px] rounded bg-blue-50 text-[color:var(--brand-topbar)] border border-blue-100">
                            {s.badge}
                          </span>
                        )}
                      </span>
                      <span className="block text-[11.5px] text-slate-500 truncate">
                        {isProduct ? s.cloudForProduct : s.cloudForModel}
                      </span>
                    </span>
                    <ArrowUpRight className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                  </a>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {isProduct && e.table && (
        <>
          <button
            type="button"
            onClick={() => setShareOpen(true)}
            className="inline-flex items-center gap-1.5 h-9 px-3 rounded text-[12.5px] font-medium border border-slate-300 hover:bg-slate-50 text-slate-700"
            title="For named partners — Helix mints a Delta Share targeting your UC metastore directly. No marketplace involved."
          >
            <Share2 className="h-3.5 w-3.5" />
            Direct share
          </button>

          <ShareModal
            open={shareOpen}
            onClose={() => setShareOpen(false)}
            table={e.table}
            productName={e.name}
          />
        </>
      )}
    </div>
  );
}
