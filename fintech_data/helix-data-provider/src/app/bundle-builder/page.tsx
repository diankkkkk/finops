"use client";

import { useMemo, useState } from "react";
import {
  AlertCircle,
  Calculator,
  CheckCircle2,
  Database,
  Filter,
  Loader2,
  Package,
  Play,
  RefreshCw,
} from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { SqlBlock } from "@/components/helix/sql-block";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { RequestBundleDialog } from "@/components/helix/request-bundle-dialog";
import { PRODUCTS, type Product } from "@/lib/products";
import {
  BUNDLE_FAMILIES,
  getProductsForFamily,
  type BundleFamily,
} from "@/lib/bundle-families";
import {
  buildPreviewSql,
  priceBundle,
  type BundleSelection,
  type RefreshFrequency,
} from "@/lib/bundle-pricing";

type ResultRow = unknown[];
type LiveResult = {
  schema: { name: string; type: string }[];
  rows: ResultRow[];
  rowCount: number;
  elapsedMs: number;
};

const FREQUENCIES: { id: RefreshFrequency; label: string; description: string }[] = [
  { id: "monthly", label: "Monthly", description: "0.7× base" },
  { id: "daily", label: "Daily", description: "1.0× base" },
  { id: "hourly", label: "Hourly", description: "1.6× base" },
];

export default function BundleBuilderPage() {
  const [familyId, setFamilyId] = useState<string | null>(null);
  const [perProduct, setPerProduct] = useState<Record<string, Set<string>>>({});
  const [filter, setFilter] = useState("");
  const [frequency, setFrequency] = useState<RefreshFrequency>("daily");
  const [recipientName, setRecipientName] = useState("Acme Asset Management");

  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<LiveResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Products available in the chosen family. Empty until a family is picked.
  const familyProducts = useMemo(
    () => (familyId ? getProductsForFamily(familyId) : []),
    [familyId],
  );

  // Constrain selection state to current family — when family changes, drop
  // any selected columns from products outside the new family so pricing +
  // SQL stay coherent.
  const constrainedSelection = useMemo<Record<string, Set<string>>>(() => {
    if (!familyId) return {};
    const familyProductIds = new Set(familyProducts.map((p) => p.id));
    const next: Record<string, Set<string>> = {};
    for (const id of Object.keys(perProduct)) {
      if (familyProductIds.has(id)) next[id] = perProduct[id];
    }
    return next;
  }, [familyId, familyProducts, perProduct]);

  const selection: BundleSelection = useMemo(
    () => ({ perProduct: constrainedSelection, filter, frequency, recipientName }),
    [constrainedSelection, filter, frequency, recipientName],
  );

  const price = useMemo(
    () => priceBundle(selection, familyProducts),
    [selection, familyProducts],
  );
  const previewSql = useMemo(
    () => buildPreviewSql(selection, familyProducts),
    [selection, familyProducts],
  );

  const includedCount = Object.values(constrainedSelection).filter((s) => s.size > 0).length;

  const handlePickFamily = (id: string) => {
    setFamilyId(id);
    setPerProduct({});
    setResult(null);
    setError(null);
  };

  const toggleColumn = (productId: string, column: string) => {
    setPerProduct((prev) => {
      const next = { ...prev };
      const existing = new Set(next[productId] ?? new Set<string>());
      if (existing.has(column)) {
        existing.delete(column);
      } else {
        existing.add(column);
      }
      next[productId] = existing;
      return next;
    });
  };

  const toggleAllColumns = (product: Product) => {
    setPerProduct((prev) => {
      const next = { ...prev };
      const existing = next[product.id] ?? new Set<string>();
      if (existing.size === product.columns.length) {
        next[product.id] = new Set();
      } else {
        next[product.id] = new Set(product.columns.map((c) => c.name));
      }
      return next;
    });
  };

  const handlePreview = async () => {
    if (!previewSql) return;
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const res = await fetch("/api/sql/execute/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sql: previewSql }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(typeof data?.error === "string" ? data.error : `Request failed (${res.status})`);
        return;
      }
      setResult(data as LiveResult);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRunning(false);
    }
  };

  return (
      <ModulePage
        breadcrumb={[
          { label: "Data Bundle Builder" },
        ]}
        title="Data Bundle Builder"
        blurb="Configure a tailored Helix data product: choose a bundle family, pick the products and columns you need within that family, optionally narrow the rows with a filter, and choose a refresh cadence. Helix provisions it as a SQL view over open-format (Iceberg-compatible) tables and serves it via open sharing protocols — every additional bundle is just SQL, so the architecture stays maintenance-free at thousands of subscribers."
        toolbar={<WhyDatabricks sectionId="bundle-builder" />}
      >
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-5">
          {/* ─────── Left: configurator ─────── */}
          <div className="space-y-5 min-w-0">
            {/* Step 1 — pick a bundle family */}
            <SectionCard title="1. Choose a bundle family">
              <p className="text-[12.5px] text-slate-600 mb-3">
                Families are pre-validated to combine — joins, refresh schedules,
                and pricing are coherent within a family. Cross-family combinations
                require separate shares (handled outside the Data Bundle Builder).
              </p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {BUNDLE_FAMILIES.map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => handlePickFamily(f.id)}
                    className={`text-left border rounded p-3 transition-colors ${
                      familyId === f.id
                        ? "border-[color:var(--brand-topbar)] bg-blue-50/40 ring-2 ring-blue-100"
                        : "border-slate-200 hover:border-slate-300 bg-white"
                    }`}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <Package className="h-3.5 w-3.5 text-[color:var(--brand-topbar)] shrink-0" />
                      <span className="text-[13px] font-semibold text-slate-900">
                        {f.name}
                      </span>
                      <span className="ml-auto text-[10.5px] text-slate-500">
                        {f.productIds.length} product{f.productIds.length === 1 ? "" : "s"}
                      </span>
                    </div>
                    <div className="text-[11.5px] text-slate-600 leading-snug">
                      {f.tagline}
                    </div>
                  </button>
                ))}
              </div>
              {familyId && (
                <FamilyDescription family={BUNDLE_FAMILIES.find((f) => f.id === familyId)!} />
              )}
            </SectionCard>

            {/* Step 2 — pick products + columns (gated on family selection) */}
            {!familyId ? (
              <div className="border border-slate-200 rounded p-6 bg-white text-center text-[12.5px] text-slate-500">
                Pick a bundle family above to see products and start configuring.
              </div>
            ) : (
              <SectionCard title="2. Pick products and columns">
              <div className="space-y-3">
                {familyProducts.map((product) => {
                  const selectedCols = constrainedSelection[product.id] ?? new Set<string>();
                  const allSelected = selectedCols.size === product.columns.length && product.columns.length > 0;
                  const someSelected = selectedCols.size > 0;
                  return (
                    <div
                      key={product.id}
                      className={`border rounded p-3 transition-colors ${
                        someSelected
                          ? "border-[color:var(--brand-topbar)] bg-blue-50/30"
                          : "border-slate-200"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <Database className="h-3.5 w-3.5 text-slate-500 shrink-0" />
                          <div className="min-w-0">
                            <div className="text-[13px] font-semibold text-slate-900 truncate">
                              {product.name}
                            </div>
                            <div className="text-[10.5px] text-slate-500 font-mono truncate">
                              {product.table}
                            </div>
                            {product.joins && product.joins.length > 0 && (
                              <div className="text-[10.5px] text-slate-500 mt-0.5">
                                Joins to{" "}
                                {product.joins
                                  .map((j) => {
                                    const target = PRODUCTS.find((p) => p.id === j.productId);
                                    return target ? `${target.name} on ${j.on.join(", ")}` : null;
                                  })
                                  .filter(Boolean)
                                  .join(" · ")}
                              </div>
                            )}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => toggleAllColumns(product)}
                          className="text-[11px] text-[color:var(--brand-topbar)] hover:underline shrink-0"
                        >
                          {allSelected ? "Clear" : "Select all"}
                        </button>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {product.columns.map((col) => {
                          const checked = selectedCols.has(col.name);
                          return (
                            <button
                              key={col.name}
                              type="button"
                              onClick={() => toggleColumn(product.id, col.name)}
                              className={`px-2 py-0.5 rounded font-mono text-[11px] border transition-colors ${
                                checked
                                  ? "border-[color:var(--brand-topbar)] bg-[color:var(--brand-topbar)] text-white"
                                  : "border-slate-300 text-slate-700 hover:border-slate-400"
                              }`}
                              title={col.description}
                            >
                              {col.name}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
              </SectionCard>
            )}

            {familyId && (
            <SectionCard
              title="3. Refine (optional)"
              action={<Filter className="h-3.5 w-3.5 text-slate-400" />}
            >
              <div className="space-y-3">
                <div>
                  <label className="text-[11.5px] font-medium text-slate-700 block mb-1">
                    Row filter (SQL WHERE clause — applied to all included products)
                  </label>
                  <input
                    type="text"
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                    placeholder="e.g., sector IN ('Information Technology','Health Care')"
                    className="w-full px-3 py-1.5 text-[12.5px] font-mono rounded border border-slate-300 focus:border-[color:var(--brand-topbar)] focus:outline-none focus:ring-2 focus:ring-blue-100"
                  />
                </div>
                <div>
                  <label className="text-[11.5px] font-medium text-slate-700 block mb-1.5">
                    Refresh frequency
                  </label>
                  <div className="flex gap-2">
                    {FREQUENCIES.map((f) => (
                      <button
                        key={f.id}
                        type="button"
                        onClick={() => setFrequency(f.id)}
                        className={`flex-1 px-3 py-2 rounded border text-left transition-colors ${
                          frequency === f.id
                            ? "border-[color:var(--brand-topbar)] bg-blue-50/30"
                            : "border-slate-200 hover:border-slate-300"
                        }`}
                      >
                        <div className="text-[12.5px] font-semibold text-slate-900 inline-flex items-center gap-1.5">
                          <RefreshCw className="h-3 w-3" />
                          {f.label}
                        </div>
                        <div className="text-[10.5px] text-slate-500 mt-0.5">{f.description}</div>
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <label className="text-[11.5px] font-medium text-slate-700 block mb-1">
                    Recipient organization
                  </label>
                  <input
                    type="text"
                    value={recipientName}
                    onChange={(e) => setRecipientName(e.target.value)}
                    placeholder="Acme Asset Management"
                    className="w-full px-3 py-1.5 text-[12.5px] rounded border border-slate-300 focus:border-[color:var(--brand-topbar)] focus:outline-none focus:ring-2 focus:ring-blue-100"
                  />
                  <div className="text-[10.5px] text-slate-500 mt-1">
                    Used for the share name + recipient identifier in the generated SQL.
                  </div>
                </div>
              </div>
            </SectionCard>
            )}

            {familyId && (
            <SectionCard title="4. Try the bundle live">
              <div className="space-y-3">
                <p className="text-[12.5px] text-slate-700">
                  Run the bundle&apos;s first table against the warehouse to preview
                  what the subscriber would actually see when their share lands.
                </p>
                {previewSql && (
                  <SqlBlock title="Preview query" sql={previewSql} runnable={false} />
                )}
                <button
                  type="button"
                  onClick={handlePreview}
                  disabled={running || !previewSql}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-[12.5px] font-medium text-white disabled:opacity-50"
                  style={{ background: "var(--brand-topbar)" }}
                >
                  {running ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Running
                    </>
                  ) : (
                    <>
                      <Play className="h-3.5 w-3.5" />
                      Run preview
                    </>
                  )}
                </button>

                {error && (
                  <div className="border border-red-200 bg-red-50 rounded p-3 text-[12px] text-red-700 font-mono whitespace-pre-wrap flex items-start gap-2">
                    <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                    <div>{error}</div>
                  </div>
                )}

                {result && (
                  <div className="border border-slate-200 rounded overflow-hidden">
                    <div className="px-3 py-2 bg-slate-50 border-b border-slate-200 text-[11.5px] text-slate-600 flex items-center gap-2">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      <span>
                        {result.rowCount.toLocaleString()} rows ·{" "}
                        {(result.elapsedMs / 1000).toFixed(2)}s
                      </span>
                    </div>
                    <div className="overflow-x-auto max-h-[360px]">
                      <table className="w-full text-[12px] border-collapse">
                        <thead className="sticky top-0 bg-white">
                          <tr>
                            {result.schema.map((c) => (
                              <th
                                key={c.name}
                                className="text-left px-2 py-1.5 border-b border-slate-200 font-semibold text-slate-700 whitespace-nowrap"
                              >
                                {c.name}
                                <div className="text-[9px] font-normal text-slate-400 font-mono">{c.type}</div>
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {result.rows.slice(0, 50).map((row, i) => (
                            <tr key={i} className="border-b border-slate-100">
                              {row.map((cell, j) => (
                                <td
                                  key={j}
                                  className="px-2 py-1 whitespace-nowrap text-slate-700 font-mono text-[11.5px]"
                                >
                                  {cell === null || cell === undefined
                                    ? "—"
                                    : String(cell)}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            </SectionCard>
            )}

          </div>

          {/* ─────── Right: live quote ─────── */}
          <aside className="space-y-4 min-w-0">
            <div className="border border-slate-200 rounded-md p-4 bg-white sticky top-4">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-3 flex items-center gap-1.5">
                <Calculator className="h-3 w-3" /> Live quote
              </div>

              {price.total === 0 ? (
                <div className="text-[12.5px] text-slate-500 italic">
                  {familyId
                    ? "Select at least one product to see a quote."
                    : "Pick a bundle family to start building."}
                </div>
              ) : (
                <>
                  <div className="text-[28px] font-semibold text-slate-900 tabular-nums">
                    ${price.total.toLocaleString()}
                    <span className="text-[12px] font-normal text-slate-500 ml-1">/mo</span>
                  </div>
                  <div className="text-[11.5px] text-slate-500 mt-0.5">
                    Per-recipient subscription · {frequency} refresh
                  </div>

                  <div className="mt-4 space-y-1.5 text-[11.5px]">
                    {price.notes.map((n, i) => (
                      <div key={i} className="text-slate-600">{n}</div>
                    ))}
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100 grid grid-cols-2 gap-2 text-[11.5px]">
                    <Stat label="Products" value={String(includedCount)} />
                    <Stat
                      label="Columns"
                      value={String(
                        Object.values(constrainedSelection).reduce((sum, set) => sum + set.size, 0),
                      )}
                    />
                  </div>

                  <RequestBundleDialog
                    disabled={includedCount === 0}
                    family={BUNDLE_FAMILIES.find((f) => f.id === familyId) ?? null}
                    selection={selection}
                    familyProducts={familyProducts}
                    price={price}
                    includedProductCount={includedCount}
                    columnCount={Object.values(constrainedSelection).reduce(
                      (sum, set) => sum + set.size,
                      0,
                    )}
                  />
                  <div className="mt-2 text-[10.5px] text-slate-500 italic text-center">
                    Demo: a real submit files a request to provider ops; Delta Share lands within minutes.
                  </div>
                </>
              )}
            </div>
          </aside>
        </div>
      </ModulePage>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-slate-500">{label}</div>
      <div className="font-semibold text-slate-900 tabular-nums">{value}</div>
    </div>
  );
}

function FamilyDescription({ family }: { family: BundleFamily }) {
  return (
    <div className="mt-3 pt-3 border-t border-slate-100 text-[12px] text-slate-700 leading-relaxed">
      {family.description}
    </div>
  );
}
