import { CheckCircle2 } from "lucide-react";
import type { Product } from "@/lib/products";

/**
 * Trust signal — backed by Lakehouse Monitoring + UC data-quality expectations
 * in a real deployment. Values are deterministically derived from the
 * product's id + frequency so they feel realistic without being hardcoded.
 */
function qualityFor(product: Product): {
  status: "healthy" | "degraded";
  lastSync: string;
  completeness: number;
} {
  // Stable hash of product id → 0..1 jitter so completeness feels per-product
  // but doesn't change on every render.
  let h = 0;
  for (let i = 0; i < product.id.length; i++) {
    h = (h * 31 + product.id.charCodeAt(i)) >>> 0;
  }
  const jitter = (h % 100) / 10000; // 0..0.0099
  const completeness = 99.95 - jitter * 100; // 99.95..99.05

  // Map the declared frequency to a plausible "last sync" relative time.
  const freq = product.frequency.toLowerCase();
  let lastSync: string;
  if (freq.includes("daily")) lastSync = `${4 + (h % 8)}h ago`;
  else if (freq.includes("quarterly")) lastSync = "yesterday";
  else if (freq.includes("monthly")) lastSync = `${3 + (h % 10)}d ago`;
  else if (freq.includes("annual")) lastSync = "last quarter";
  else if (freq.includes("varies")) lastSync = `${1 + (h % 4)}h ago`;
  else lastSync = `${15 + (h % 45)}m ago`;

  return {
    status: "healthy",
    lastSync,
    completeness: Math.round(completeness * 100) / 100,
  };
}

export function QualityBadge({
  product,
  size = "md",
}: {
  product: Product;
  size?: "sm" | "md";
}) {
  const q = qualityFor(product);
  const isSmall = size === "sm";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded ${
        isSmall ? "text-[10.5px] px-1.5 py-0.5" : "text-[11.5px] px-2 py-0.5"
      } bg-emerald-50 text-emerald-700 border border-emerald-100`}
      title={`Quality: ${q.status} · ${q.completeness.toFixed(2)}% completeness · last sync ${q.lastSync}`}
    >
      <CheckCircle2
        className={`${isSmall ? "h-2.5 w-2.5" : "h-3 w-3"} text-emerald-600 shrink-0`}
      />
      <span className="font-medium">Healthy</span>
      <span className="text-emerald-600/70">·</span>
      <span className="text-emerald-700/80">
        synced {q.lastSync}
      </span>
      {!isSmall && (
        <>
          <span className="text-emerald-600/70">·</span>
          <span className="text-emerald-700/80 tabular-nums">
            {q.completeness.toFixed(2)}%
          </span>
        </>
      )}
    </span>
  );
}
