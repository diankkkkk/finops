"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { ExternalLink, Loader2, Maximize2, Minimize2, Play } from "lucide-react";
import { OntologyPanel } from "@/components/helix/ontology-panel";
import { DashboardEmbed } from "@/components/helix/dashboard-embed";
import { VectorSearchTryIt } from "@/components/helix/vector-search-try-it";
import { EmbeddedWorkbench, type EmbeddedWorkbenchHandle } from "@/components/helix/embedded-workbench";
import { RelatedProducts } from "@/components/helix/related-products";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { getUseCase } from "@/lib/use-cases";
import type { Product } from "@/lib/products";

type TabId = "schema" | "ontology" | "dashboard" | "query" | "semantic" | "related";

type Tab = {
  id: TabId;
  label: string;
  visible: (product: Product) => boolean;
};

const PRODUCTS_WITH_VECTOR_INDEX: ReadonlySet<string> = new Set(["analyst-reports"]);

// The Genie tab was removed from product detail pages — its experience now
// lives on /genie, where the publisher's curation IP is fully visible
// (instructions, certified Q→SQL, joins, etc.). Cross-link from any product
// is done via the dashboard / query tabs instead.
const TABS: Tab[] = [
  { id: "schema",    label: "Schema",           visible: () => true },
  { id: "ontology",  label: "Ontology",         visible: (p) => !!p.concepts?.length },
  { id: "dashboard", label: "Dashboard",        visible: (p) => !!p.genieUseCaseId },
  { id: "query",     label: "Query",            visible: () => true },
  { id: "semantic",  label: "Semantic search",  visible: (p) => PRODUCTS_WITH_VECTOR_INDEX.has(p.id) },
  { id: "related",   label: "Related products", visible: (p) => p.related.length > 0 },
];

export function ProductDetailTabs({ product }: { product: Product }) {
  const visibleTabs = TABS.filter((t) => t.visible(product));
  const [active, setActive] = useState<TabId>(visibleTabs[0]?.id ?? "schema");

  useEffect(() => {
    const fromHash = window.location.hash.replace("#", "");
    if (visibleTabs.some((t) => t.id === fromHash)) {
      setActive(fromHash as TabId);
    }
  }, [visibleTabs]);

  const selectTab = (id: TabId) => {
    setActive(id);
    if (typeof window !== "undefined") {
      window.history.replaceState(null, "", `#${id}`);
    }
  };

  return (
    <div className="mt-2">
      <div className="border-b border-slate-200 mb-5">
        <div className="flex items-end gap-1 overflow-x-auto">
          <div className="flex gap-1 flex-1">
            {visibleTabs.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => selectTab(t.id)}
                className={`px-4 py-2.5 text-[13px] font-medium border-b-2 -mb-px transition-colors whitespace-nowrap ${
                  active === t.id
                    ? "border-[color:var(--brand-topbar)] text-[color:var(--brand-topbar)]"
                    : "border-transparent text-slate-600 hover:text-slate-900"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
          <div className="pb-2 pl-3">
            <WhyDatabricks sectionId={`tab-${active}`} />
          </div>
        </div>
      </div>

      {active === "schema" && <SchemaTab product={product} />}
      {active === "ontology" && <OntologyTab product={product} />}
      {active === "related" && <RelatedTab product={product} />}

      {/* Dashboard, Query, Semantic search, and Ask stay mounted-but-hidden
          so iframe state (Genie chat, dashboard SDK init, SQL results,
          Vector Search results) survives tab switches. Only the active
          tab is visible. */}
      {product.genieUseCaseId && (
        <div className={active === "dashboard" ? "" : "hidden"}>
          <DashboardTab product={product} />
        </div>
      )}
      <div className={active === "query" ? "" : "hidden"}>
        <QueryTab product={product} />
      </div>
      {PRODUCTS_WITH_VECTOR_INDEX.has(product.id) && (
        <div className={active === "semantic" ? "" : "hidden"}>
          <SemanticSearchTab product={product} />
        </div>
      )}
    </div>
  );
}

function SchemaTab({ product }: { product: Product }) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-5">
      <table className="w-full text-[12.5px]">
        <thead>
          <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
            <th className="py-2 pr-4">Column</th>
            <th className="py-2 pr-4">Type</th>
            <th className="py-2 pr-4">Description</th>
          </tr>
        </thead>
        <tbody>
          {product.columns.map((c) => (
            <tr key={c.name} className="border-b border-slate-100">
              <td className="py-2 pr-4 font-mono font-medium text-slate-900">{c.name}</td>
              <td className="py-2 pr-4 font-mono text-[11.5px] text-slate-600">{c.type}</td>
              <td className="py-2 pr-4 text-slate-700">{c.description}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DashboardTab({ product }: { product: Product }) {
  const useCase = product.genieUseCaseId
    ? getUseCase(product.genieUseCaseId)
    : undefined;
  if (!useCase) {
    return (
      <p className="text-[13px] text-slate-500 italic">
        No dashboard family configured for this product.
      </p>
    );
  }
  return <DashboardEmbed useCase={useCase} />;
}

function OntologyTab({ product }: { product: Product }) {
  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <Link
          href="/ontology"
          className="text-[12px] text-[color:var(--brand-topbar)] hover:underline inline-flex items-center gap-1"
        >
          View full ontology <ExternalLink className="h-3 w-3" />
        </Link>
      </div>
      <OntologyPanel product={product} />
    </div>
  );
}

function QueryTab({ product }: { product: Product }) {
  const samples = useMemo(() => {
    const base = product.sampleQueries.map((q) => ({
      title: q.title,
      sql: q.sql,
    }));
    base.push({
      title: "Blank",
      sql: `SELECT *\nFROM ${product.table}\nLIMIT 100;`,
    });
    return base;
  }, [product.sampleQueries, product.table]);

  const [selectedIdx, setSelectedIdx] = useState(0);
  const activeSample = samples[selectedIdx];

  const workbenchRef = useRef<EmbeddedWorkbenchHandle>(null);
  const [running, setRunning] = useState(false);
  const [canRun, setCanRun] = useState(true);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    if (!expanded) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setExpanded(false);
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
    };
  }, [expanded]);

  const samplesAndRun = (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] text-slate-500 mr-1">Sample:</span>
        {samples.map((s, i) => (
          <button
            key={i}
            type="button"
            onClick={() => setSelectedIdx(i)}
            className={`px-2.5 py-1 rounded text-[12px] border transition-colors ${
              selectedIdx === i
                ? "border-[color:var(--brand-topbar)] bg-blue-50 text-[color:var(--brand-topbar)] font-medium"
                : "border-slate-300 bg-white text-slate-700 hover:border-slate-400"
            }`}
          >
            {s.title}
          </button>
        ))}
      </div>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => workbenchRef.current?.run()}
          disabled={running || !canRun}
          className="inline-flex items-center gap-1 px-3 py-1 rounded text-[12px] font-medium text-white hover:opacity-90 disabled:opacity-60"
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
              Run (⌘+Enter)
            </>
          )}
        </button>
        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          className="inline-flex items-center gap-1 px-2.5 py-1 text-[12px] text-slate-700 hover:bg-slate-100 rounded border border-slate-300 bg-white"
        >
          {expanded ? (
            <>
              <Minimize2 className="h-3 w-3" />
              Collapse
            </>
          ) : (
            <>
              <Maximize2 className="h-3 w-3" />
              Expand
            </>
          )}
        </button>
      </div>
    </div>
  );

  return (
    <div className="space-y-5">
      {expanded && (
        <div className="border border-dashed border-slate-300 bg-slate-50 rounded h-[640px] flex items-center justify-center text-[12.5px] text-slate-500">
          Expanded to full screen. Press Esc or Collapse to return.
        </div>
      )}

      {/* Single workbench instance: wrapper classes swap between inline and
          fixed-position fullscreen so an in-flight query / result survives. */}
      <div
        className={
          expanded
            ? "fixed inset-0 z-50 bg-white flex flex-col"
            : "space-y-5"
        }
      >
        <div
          className={
            expanded ? "px-4 py-3 border-b border-slate-200 bg-white" : ""
          }
        >
          {samplesAndRun}
        </div>
        <div className={expanded ? "flex-1 min-h-0 px-4 pb-4" : ""}>
          <EmbeddedWorkbench
            ref={workbenchRef}
            key={selectedIdx}
            initialSql={activeSample.sql}
            autoRun
            editorHeight={260}
            fitParent={expanded}
            onRunningChange={setRunning}
            onCanRunChange={setCanRun}
          />
        </div>
      </div>
    </div>
  );
}

function SemanticSearchTab({ product }: { product: Product }) {
  return (
    <div className="space-y-3">
      <p className="text-[12.5px] text-slate-600 leading-relaxed max-w-3xl">
        Search this dataset by meaning, not keywords. Backed by a Databricks
        Vector Search index over the report text and metadata — same index
        your agents can hit via the MCP server.
      </p>
      <VectorSearchTryIt product={product} />
    </div>
  );
}

function RelatedTab({ product }: { product: Product }) {
  return (
    <div className="space-y-5">
      <RelatedProducts product={product} />
      <div className="border border-blue-100 bg-blue-50/40 rounded-md p-4 text-[13px] text-slate-700 leading-relaxed">
        <div className="font-semibold text-slate-900 mb-1">
          Want to combine this with related products?
        </div>
        <p>
          Use the <Link href="/bundle-builder" className="text-[color:var(--brand-topbar)] hover:underline">Data Bundle Builder</Link>{" "}
          to pick columns from this product and its joinable siblings, set a
          row filter, choose a refresh cadence, and get a quote.
        </p>
      </div>
    </div>
  );
}
