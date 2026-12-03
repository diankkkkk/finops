"use client";

import { useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Database,
  Loader2,
  Lock,
  Package,
  Repeat,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import type { Product } from "@/lib/products";
import type { BundleFamily } from "@/lib/bundle-families";
import type {
  BundleSelection,
  PriceBreakdown,
  RefreshFrequency,
} from "@/lib/bundle-pricing";

type Props = {
  /** Disabled when no family or empty selection. */
  disabled?: boolean;
  family: BundleFamily | null;
  selection: BundleSelection;
  familyProducts: Product[];
  price: PriceBreakdown;
  includedProductCount: number;
  columnCount: number;
};

/**
 * "Request this bundle" — the submit action on /bundle-builder.
 *
 * Opens a confirmation dialog that explains what will happen after submit:
 * Helix Ops provisions a SQL view over the open-format source tables, serves
 * it via Delta Sharing into the subscriber's UC catalog, and the data is
 * queryable in their workspace within minutes — no ETL on their side. After
 * confirmation, the dialog transitions to a success state showing the
 * preview catalog identifier and the platforms it's reachable from.
 *
 * Demo-only: the submit doesn't actually call provider ops. The simulated
 * latency mirrors what the real Delta Sharing provisioning takes.
 */
export function RequestBundleDialog({
  disabled,
  family,
  selection,
  familyProducts,
  price,
  includedProductCount,
  columnCount,
}: Props) {
  const [open, setOpen] = useState(false);
  const [stage, setStage] = useState<"confirm" | "submitting" | "done">("confirm");

  const recipient = selection.recipientName || "your team";
  const catalogPreview = previewCatalogName(recipient);
  const sharePreview = `${catalogPreview}.${familySchema(family)}`;

  const submit = async () => {
    setStage("submitting");
    // Simulated provisioning delay. In real life this is a Helix Ops API
    // call that returns a share id; the share itself lands within minutes.
    await new Promise((r) => setTimeout(r, 1100));
    setStage("done");
  };

  const close = () => {
    setOpen(false);
    // Let the close animation finish before resetting state so it doesn't
    // flash on the way out.
    window.setTimeout(() => setStage("confirm"), 250);
  };

  return (
    <Dialog open={open} onOpenChange={(o) => (o ? setOpen(true) : close())}>
      <DialogTrigger asChild>
        <button
          type="button"
          disabled={disabled}
          className="mt-4 w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded text-[12.5px] font-semibold text-white hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed"
          style={{ background: "var(--brand-topbar)" }}
        >
          <Package className="h-3.5 w-3.5" />
          Request this bundle
        </button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-[640px] max-h-[85vh] overflow-y-auto">
        {stage !== "done" ? (
          <>
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2 text-slate-900">
                <Package className="h-4 w-4 text-[color:var(--brand-topbar)]" />
                Provision this bundle to{" "}
                <span className="font-semibold text-[color:var(--brand-topbar)]">{recipient}</span>
              </DialogTitle>
              <DialogDescription className="text-slate-600">
                Confirm the configuration below. After you click <em>Provision</em>, Helix Ops will spin
                up a per-recipient share pointing at this bundle — typically usable within a few
                minutes.
              </DialogDescription>
            </DialogHeader>

            <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-3">
              <SummaryRow
                icon={<Package className="h-3.5 w-3.5 text-[color:var(--brand-topbar)]" />}
                label="Bundle family"
                value={family?.name ?? "—"}
              />
              <SummaryRow
                icon={<Database className="h-3.5 w-3.5 text-[color:var(--brand-topbar)]" />}
                label="Products / columns"
                value={`${includedProductCount} product${includedProductCount === 1 ? "" : "s"} · ${columnCount} columns`}
              />
              <SummaryRow
                icon={<Repeat className="h-3.5 w-3.5 text-[color:var(--brand-topbar)]" />}
                label="Refresh cadence"
                value={frequencyLabel(selection.frequency)}
              />
              <SummaryRow
                icon={<Sparkles className="h-3.5 w-3.5 text-[color:var(--brand-topbar)]" />}
                label="Indicative price"
                value={`${price.formatted} / month`}
              />
            </div>

            {selection.filter && (
              <div className="mt-3 rounded border border-slate-200 bg-slate-50 px-3 py-2">
                <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">
                  Row filter
                </div>
                <code className="font-mono text-[11.5px] text-slate-800 break-all">
                  {selection.filter}
                </code>
              </div>
            )}

            <div className="mt-4 rounded border border-blue-100 bg-blue-50/50 p-3">
              <div className="flex items-center gap-2 mb-2">
                <ShieldCheck className="h-4 w-4 text-[color:var(--brand-topbar)]" />
                <div className="text-[12.5px] font-semibold text-slate-900">
                  What happens after you click <em>Provision</em>
                </div>
              </div>
              <ol className="space-y-1.5 text-[12px] text-slate-700 leading-relaxed list-decimal pl-4 marker:text-slate-400">
                <li>
                  Helix Ops creates a per-recipient SQL view over the bundle's open-format
                  (Iceberg-compatible) source tables — no data is copied.
                </li>
                <li>
                  A Delta Share is opened to{" "}
                  <span className="font-mono text-[11px] bg-white px-1.5 py-0.5 rounded border border-slate-200">
                    {sharePreview}
                  </span>{" "}
                  in your Unity Catalog. Same dataset is reachable from Snowflake / BigQuery / on-prem
                  via Iceberg REST or Delta Sharing protocols.
                </li>
                <li>
                  Refresh on the Helix side flows through automatically — no scheduled job for you
                  to maintain.
                </li>
                <li>
                  Per-recipient grants and a metered audit log are attached so usage tracks back to
                  this share for billing.
                </li>
              </ol>
              <details className="mt-3 group">
                <summary className="cursor-pointer text-[11.5px] font-medium text-slate-700 hover:text-slate-900 inline-flex items-center gap-1">
                  <ChevronDown className="h-3.5 w-3.5 transition-transform group-open:rotate-180" />
                  Member products
                </summary>
                <ul className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-1 text-[11.5px] text-slate-700">
                  {familyProducts
                    .filter((p) => (selection.perProduct[p.id]?.size ?? 0) > 0)
                    .map((p) => (
                      <li key={p.id} className="flex items-baseline gap-1 truncate">
                        <span className="font-medium text-slate-900">{p.name}</span>
                        <span className="text-slate-500">
                          · {selection.perProduct[p.id]?.size ?? 0} col
                          {(selection.perProduct[p.id]?.size ?? 0) === 1 ? "" : "s"}
                        </span>
                      </li>
                    ))}
                </ul>
              </details>
            </div>

            <DialogFooter className="mt-4 gap-2">
              <button
                type="button"
                onClick={close}
                className="inline-flex items-center justify-center px-3 py-2 rounded text-[12.5px] font-medium text-slate-700 border border-slate-300 bg-white hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={submit}
                disabled={stage === "submitting"}
                className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded text-[12.5px] font-semibold text-white hover:opacity-90 disabled:opacity-60"
                style={{ background: "var(--brand-topbar)" }}
              >
                {stage === "submitting" ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Provisioning…
                  </>
                ) : (
                  <>
                    Provision share
                    <ArrowRight className="h-3.5 w-3.5" />
                  </>
                )}
              </button>
            </DialogFooter>
          </>
        ) : (
          <>
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2 text-slate-900">
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                Share opened to {recipient}
              </DialogTitle>
              <DialogDescription className="text-slate-600">
                The bundle is live in your Unity Catalog. Open a SQL editor or a notebook and query
                it like any other table — no ETL, no copy.
              </DialogDescription>
            </DialogHeader>

            <div className="mt-3 rounded border border-emerald-100 bg-emerald-50/50 p-3 space-y-2">
              <div className="flex items-baseline gap-2 text-[12px]">
                <span className="uppercase tracking-wide text-[10.5px] font-semibold text-slate-500 w-32 shrink-0">
                  Catalog
                </span>
                <code className="font-mono text-[11.5px] text-slate-900 break-all">
                  {sharePreview}.*
                </code>
              </div>
              <div className="flex items-baseline gap-2 text-[12px]">
                <span className="uppercase tracking-wide text-[10.5px] font-semibold text-slate-500 w-32 shrink-0">
                  Refresh
                </span>
                <span className="text-slate-800">
                  {frequencyLabel(selection.frequency)} (managed by Helix)
                </span>
              </div>
              <div className="flex items-baseline gap-2 text-[12px]">
                <span className="uppercase tracking-wide text-[10.5px] font-semibold text-slate-500 w-32 shrink-0">
                  Reachable from
                </span>
                <span className="text-slate-800">
                  Databricks · Snowflake · BigQuery · Spark · DuckDB (Delta Sharing + Iceberg REST)
                </span>
              </div>
              <div className="flex items-baseline gap-2 text-[12px]">
                <span className="uppercase tracking-wide text-[10.5px] font-semibold text-slate-500 w-32 shrink-0">
                  Governance
                </span>
                <span className="text-slate-800 inline-flex items-center gap-1">
                  <Lock className="h-3 w-3 text-slate-500" />
                  Per-recipient UC grants · audit logged in <code className="font-mono text-[11px] bg-white px-1 py-0.5 rounded border border-slate-200">system.access.audit</code>
                </span>
              </div>
            </div>

            <div className="mt-3 rounded border border-slate-200 bg-slate-50 p-3">
              <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1">
                Quickstart query
              </div>
              <pre className="font-mono text-[11px] text-slate-800 overflow-x-auto whitespace-pre">{`SELECT *
FROM ${sharePreview}.${exampleTable(family)}
LIMIT 100;`}</pre>
            </div>

            <DialogFooter className="mt-4">
              <button
                type="button"
                onClick={close}
                className="inline-flex items-center justify-center px-3 py-2 rounded text-[12.5px] font-semibold text-white hover:opacity-90"
                style={{ background: "var(--brand-topbar)" }}
              >
                Done
              </button>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

function SummaryRow({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded border border-slate-200 bg-white px-3 py-2">
      <div className="flex items-center gap-1.5 text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-0.5">
        {icon}
        {label}
      </div>
      <div className="text-[12.5px] font-medium text-slate-900 truncate">{value}</div>
    </div>
  );
}

function previewCatalogName(recipient: string): string {
  // "Acme Asset Management" → acme_asset_management
  const slug = recipient
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 32);
  return `${slug || "subscriber"}_helix`;
}

function familySchema(family: BundleFamily | null): string {
  if (!family) return "bundle";
  return family.id.replace(/-/g, "_");
}

function exampleTable(family: BundleFamily | null): string {
  if (!family) return "bundle_view";
  // Family-flavored example table name for the quickstart query.
  const map: Record<string, string> = {
    "equity-markets": "equity_prices_daily_view",
    "bond-risk": "bond_etfs_view",
    "stress-testing": "bank_financials_view",
    research: "analyst_reports_view",
  };
  return map[family.id] ?? "bundle_view";
}

function frequencyLabel(f: RefreshFrequency): string {
  switch (f) {
    case "monthly":
      return "Monthly refresh";
    case "daily":
      return "Daily refresh";
    case "hourly":
      return "Hourly refresh";
    default:
      return f;
  }
}
