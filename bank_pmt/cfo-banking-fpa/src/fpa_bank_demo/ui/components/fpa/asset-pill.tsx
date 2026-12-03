import { useQuery } from "@tanstack/react-query";
import { Bot, Database, ExternalLink, Sparkles, TableProperties, BarChart3, Layers, Workflow } from "lucide-react";
import { useAppMode } from "@/lib/app-mode-context";
import { cn } from "@/lib/utils";

export type AssetType = "table" | "view" | "metric_view" | "genie" | "model" | "agent" | "pipeline";

export type Asset = {
  name: string;
  type: AssetType;
  url: string;
  description?: string;
};

async function fetchAssetCatalog(): Promise<Record<string, Asset[]>> {
  const r = await fetch("/api/fpa/asset-catalog");
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

function iconFor(type: AssetType) {
  switch (type) {
    case "table":
      return <Database className="h-3 w-3" />;
    case "view":
      return <Layers className="h-3 w-3" />;
    case "metric_view":
      return <BarChart3 className="h-3 w-3" />;
    case "genie":
      return <Sparkles className="h-3 w-3" />;
    case "model":
      return <Bot className="h-3 w-3" />;
    case "agent":
      return <Bot className="h-3 w-3" />;
    case "pipeline":
      return <Workflow className="h-3 w-3" />;
    default:
      return <TableProperties className="h-3 w-3" />;
  }
}

function classFor(type: AssetType): string {
  switch (type) {
    case "table":
      return "border-sky-500/30 bg-sky-500/[0.08] text-sky-700 dark:text-sky-300 hover:bg-sky-500/[0.16]";
    case "view":
      return "border-cyan-500/30 bg-cyan-500/[0.08] text-cyan-700 dark:text-cyan-300 hover:bg-cyan-500/[0.16]";
    case "metric_view":
      return "border-violet-500/30 bg-violet-500/[0.08] text-violet-700 dark:text-violet-300 hover:bg-violet-500/[0.16]";
    case "genie":
      return "border-amber-500/30 bg-amber-500/[0.08] text-amber-700 dark:text-amber-300 hover:bg-amber-500/[0.16]";
    case "model":
      return "border-emerald-500/30 bg-emerald-500/[0.08] text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/[0.16]";
    case "agent":
      return "border-fuchsia-500/30 bg-fuchsia-500/[0.08] text-fuchsia-700 dark:text-fuchsia-300 hover:bg-fuchsia-500/[0.16]";
    case "pipeline":
      return "border-orange-500/30 bg-orange-500/[0.08] text-orange-700 dark:text-orange-300 hover:bg-orange-500/[0.16]";
    default:
      return "border-slate-500/30 bg-slate-500/[0.08] text-slate-700 dark:text-slate-300";
  }
}

/**
 * AssetPill — single deep-link chip to a Databricks asset.
 * Renders ONLY when app is in LIVE UC mode (Fix #32).
 */
export function AssetPill({ asset }: { asset: Asset }) {
  return (
    <a
      href={asset.url}
      target="_blank"
      rel="noopener noreferrer"
      title={asset.description || asset.name}
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[10px] font-mono leading-none transition-colors",
        classFor(asset.type),
      )}
    >
      {iconFor(asset.type)}
      <span className="truncate max-w-[260px]">{asset.name}</span>
      <ExternalLink className="h-2.5 w-2.5 opacity-60" />
    </a>
  );
}

/**
 * AssetPillStrip — fetches the catalog once + renders all pills for one or more sections.
 * Hidden in Demo mode (returns null).
 *
 * Pass either `section="..."` (single) or `sections={["a", "b", ...]}` (multiple, merged into
 * one flex row, de-duped by name+type so the same metric_view doesn't render twice).
 */
export function AssetPillStrip({
  section,
  sections,
  className,
}: {
  section?: string;
  sections?: string[];
  className?: string;
}) {
  const { mode } = useAppMode();
  const { data } = useQuery({
    queryKey: ["fpa", "asset_catalog"],
    queryFn: fetchAssetCatalog,
    enabled: mode === "live",
    staleTime: 60_000,
  });
  if (mode !== "live") return null;
  const sectionKeys = sections ?? (section ? [section] : []);
  const merged: Asset[] = [];
  const seen = new Set<string>();
  for (const k of sectionKeys) {
    for (const a of data?.[k] ?? []) {
      const key = `${a.type}:${a.name}`;
      if (seen.has(key)) continue;
      seen.add(key);
      merged.push(a);
    }
  }
  if (merged.length === 0) return null;
  return (
    <div className={cn("flex flex-wrap items-center gap-1.5", className)}>
      {merged.map((a) => (
        <AssetPill key={`${a.type}:${a.name}`} asset={a} />
      ))}
    </div>
  );
}
