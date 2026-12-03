"use client";

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { Play, Loader2, AlertCircle, CheckCircle2 } from "lucide-react";
import { ModulePage } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { DesktopOnly } from "@/components/helix/desktop-only";
import { SQLEditorPanel, type SQLEditorHandle } from "@/components/sql-editor/sql-editor-panel";
import { QueryResultsTable } from "@/components/sql-editor/query-results-table";
import { CATALOG_ITEMS } from "@/lib/catalog-items";
import { CatalogTreeView, type SelectedItem } from "@/components/unity-catalog/catalog-tree-view";
import type { SqlExecutionResult } from "@/lib/databricks-sql";

// Display + catalog-tree filter only. Driven by env so a fresh deployment to
// any catalog/schema works without code edits (the warehouse session resolves
// unqualified names via DATABRICKS_DEFAULT_CATALOG/SCHEMA).
const DEFAULT_CATALOG = process.env.NEXT_PUBLIC_DATABRICKS_DEFAULT_CATALOG ?? "financial_services";
const DEFAULT_SCHEMA = process.env.NEXT_PUBLIC_DATABRICKS_DEFAULT_SCHEMA ?? "helix_data_provider";

const STARTER_SQL = `-- SQL Workbench — connected to: Serverless Starter Warehouse
-- All demo tables live in a single schema (the session default), so table
-- names resolve unqualified — e.g. \`equity_universe_enriched\`, \`fred_series\`,
-- \`bank_financials_quarterly\` all work directly.

SELECT sector, COUNT(*) AS companies
FROM equity_universe
GROUP BY sector
ORDER BY companies DESC;
`;

/** One-click starter queries surfaced as chips above the editor. Each
 *  loads the SQL and immediately runs so the user sees results without
 *  a second click. Schemas omitted for equity_markets — they resolve
 *  via the session default.
 *
 *  Where metric views are useful, the SQL pulls them in via a CTE that
 *  unwraps MEASURE() once and joins the result like any other table.
 *  That's the realistic power-user pattern — metric views are not usually
 *  queried directly from a workbench; they're consumed by Genie spaces +
 *  AI/BI dashboards. But when an analyst needs to combine a certified
 *  metric with raw reference data, CTE + JOIN is how.
 *
 *  `table` is the fully-qualified UC name the chip touches; we use it to
 *  auto-expand the catalog tree on click so the user can see where the
 *  sample is pointing.
 */
type SampleQuery = {
  label: string;
  sql: string;
  table: string;
};

const SAMPLE_QUERIES: SampleQuery[] = [
  {
    label: "Equities",
    // Joins the equity universe to the certified sector_ytd_total_return
    // metric view. Each row's `sector_ytd_pct` is pulled from the publisher's
    // governed formula — not recomputed ad-hoc here.
    sql: "-- Joins the equity universe to the certified Sector YTD metric view.\n-- The metric view's MEASURE() unwraps inside the CTE; the outer query\n-- treats the result like any joinable table.\nWITH sector_perf AS (\n  SELECT sector,\n         ROUND(MEASURE(ytd_total_return_pct), 2) AS sector_ytd_pct\n  FROM sector_ytd_total_return\n  GROUP BY sector\n)\nSELECT e.ticker,\n       e.name,\n       e.sector,\n       ROUND(e.mkt_cap_usd_b, 1) AS mkt_cap_b,\n       e.factor_quality,\n       e.esg_letter,\n       s.sector_ytd_pct\nFROM equity_universe_enriched e\n  LEFT JOIN sector_perf s USING (sector)\nORDER BY e.mkt_cap_usd_b DESC\nLIMIT 10;",
    table: "equity_universe_enriched",
  },
  {
    label: "Bonds",
    sql: "SELECT * FROM bond_etf_universe LIMIT 5;",
    table: "bond_etf_universe",
  },
  {
    label: "Banks",
    // Joins the bank universe to bank_net_income_qoq for the latest reported
    // quarter — bank reference data + governed net income in one query.
    sql: "-- Joins bank reference data to the certified Net Income QoQ metric view.\n-- Latest quarter is pulled from the metric view; bank category + name\n-- come from the raw universe table.\nWITH latest_ni AS (\n  SELECT ticker,\n         MEASURE(net_income_usd) AS net_income\n  FROM bank_net_income_qoq\n  WHERE period_end = (\n    SELECT MAX(period_end) FROM bank_net_income_qoq\n  )\n  GROUP BY ticker\n)\nSELECT b.ticker,\n       b.name,\n       b.category,\n       ROUND(n.net_income / 1e9, 2) AS latest_qtr_ni_b\nFROM bank_universe b\n  LEFT JOIN latest_ni n USING (ticker)\nORDER BY n.net_income DESC NULLS LAST\nLIMIT 10;",
    table: "bank_universe",
  },
  {
    label: "Research",
    sql: "SELECT report_id, title, author, published_at, category\nFROM analyst_reports\nORDER BY published_at DESC\nLIMIT 5;",
    table: "analyst_reports",
  },
  {
    label: "Macro signals",
    sql: "SELECT date, series_id, series_name, value\nFROM fred_series\nWHERE series_id IN ('DGS10', 'DGS2', 'BAMLC0A0CM', 'BAMLH0A0HYM2', 'FEDFUNDS')\nORDER BY date DESC, series_id\nLIMIT 5;",
    table: "fred_series",
  },
];

type ResultColumn = {
  name: string;
  type_name: string;
  type_text: string;
  position: number;
};

type DisplayResult = {
  columns: ResultColumn[];
  data: unknown[][];
  rowCount: number;
  elapsedMs: number;
};

function toDisplayResult(r: SqlExecutionResult): DisplayResult {
  return {
    columns: r.schema.map((c, i) => ({
      name: c.name,
      type_name: c.type,
      type_text: c.type,
      position: i,
    })),
    data: r.rows,
    rowCount: r.rowCount,
    elapsedMs: r.elapsedMs,
  };
}

function WorkbenchInner() {
  const params = useSearchParams();
  const [sql, setSql] = useState(STARTER_SQL);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<DisplayResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [autoRanSeed, setAutoRanSeed] = useState<string | null>(null);
  // Catalog tree focus — when set, the tree auto-expands to the
  // schema and highlights the table. Driven by sample-chip clicks so
  // the user can see where the query is pulling from.
  const [focusedTable, setFocusedTable] = useState<string | null>(null);
  const { expandedNodes, selectedItemKey } = useMemo(() => {
    if (!focusedTable) return { expandedNodes: undefined, selectedItemKey: null };
    const parts = focusedTable.split(".");
    if (parts.length !== 3) return { expandedNodes: undefined, selectedItemKey: null };
    const [cat, sch] = parts;
    return {
      expandedNodes: new Set([`catalog:${cat}`, `schema:${cat}.${sch}`]),
      selectedItemKey: `table:${focusedTable}`,
    };
  }, [focusedTable]);

  const handleRun = useCallback(async (text?: string) => {
    const stmt = (text ?? sql).trim();
    if (!stmt) return;
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const res = await fetch("/api/sql/execute/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sql: stmt }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(typeof data?.error === "string" ? data.error : `Request failed (${res.status})`);
        return;
      }
      setResult(toDisplayResult(data as SqlExecutionResult));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRunning(false);
    }
  }, [sql]);

  // Auto-load + auto-run a query passed via ?sql=<encoded>
  useEffect(() => {
    const seeded = params.get("sql");
    if (seeded && seeded !== autoRanSeed) {
      setSql(seeded);
      setAutoRanSeed(seeded);
      handleRun(seeded);
    }
  }, [params, autoRanSeed, handleRun]);

  // Browsing the catalog should NEVER overwrite the analyst's query. Single
  // click highlights the tree row; only double click (handled below) inserts
  // a reference into the editor at the cursor position.
  const editorRef = useRef<SQLEditorHandle>(null);

  const handleCatalogActivate = useCallback((item: SelectedItem) => {
    // Use the catalog session's default-catalog assumption: omit the catalog
    // prefix from the inserted name. The warehouse has DEFAULT_CATALOG set, so
    // `schema.table` resolves the same as the fully-qualified form, and reads
    // less noisily inside a query. The autocomplete (lang-sql `defaultSchema`)
    // is already configured to expect this shape.
    let text: string;
    if (item.type === "column") {
      text = item.column;
    } else if (item.type === "table") {
      text = `${item.schema}.${item.table}`;
    } else if (item.type === "schema") {
      text = item.schema;
    } else {
      text = item.catalog;
    }
    editorRef.current?.insertAtCursor(text);
  }, []);

  return (
      <ModulePage
        breadcrumb={[
          { label: "SQL Workbench" },
        ]}
        title="SQL Workbench"
        blurb="Run ad-hoc SQL against the connected warehouse. All demo tables live in one schema (the session default), so names like `equity_universe_enriched` resolve unqualified. Press ⌘+Enter to run."
        toolbar={<WhyDatabricks sectionId="workbench" />}
      >
        <div className="h-full min-h-0 bg-white border border-slate-200 rounded-md overflow-hidden">
          <PanelGroup direction="horizontal">
            <Panel defaultSize={22} minSize={15} maxSize={40}>
              <div className="h-full flex flex-col bg-slate-50 border-r border-slate-200">
                <div className="px-3 py-2 border-b border-slate-200 bg-white">
                  <div className="text-[10.5px] uppercase tracking-wide text-slate-400 font-medium">
                    Catalog · Schema
                  </div>
                  <div className="text-[12.5px] font-medium text-slate-800 font-mono truncate">
                    {DEFAULT_CATALOG}.{DEFAULT_SCHEMA}
                  </div>
                </div>
                <div className="flex-1 min-h-0">
                  <CatalogTreeView
                    onItemActivate={handleCatalogActivate}
                    viewMode="editor"
                    showColumns
                    filterCatalog={DEFAULT_CATALOG}
                    filterSchema={DEFAULT_SCHEMA}
                    hideRootCatalog
                    controlledExpandedNodes={expandedNodes}
                    controlledSelectedItemKey={selectedItemKey}
                  />
                </div>
                <div className="px-3 py-1.5 border-t border-slate-200 bg-white text-[10.5px] text-slate-400 italic">
                  Double-click to insert at cursor
                </div>
              </div>
            </Panel>

            <PanelResizeHandle className="w-1 bg-slate-200 hover:bg-slate-300 transition-colors" />

            <Panel defaultSize={78} minSize={40}>
              <PanelGroup direction="vertical">
                <Panel defaultSize={45} minSize={20}>
                  <div className="h-full flex flex-col">
                    {/* Sample query chips — click to load + run a starter
                        query. Schemas omitted; equity_markets is the
                        session default. */}
                    <div className="flex items-center gap-1.5 px-3 py-2 border-b border-slate-200 bg-slate-50">
                      <span className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mr-1 shrink-0">
                        Try a sample
                      </span>
                      <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                        {SAMPLE_QUERIES.map((q) => (
                          <button
                            key={q.label}
                            type="button"
                            onClick={() => {
                              setSql(q.sql);
                              setFocusedTable(q.table);
                              handleRun(q.sql);
                            }}
                            className="inline-flex items-center px-2.5 py-0.5 rounded-full border border-slate-200 bg-white text-[11px] text-slate-700 hover:border-[color:var(--brand-topbar)] hover:bg-blue-50 hover:text-[color:var(--brand-topbar)] transition-colors"
                            title={`Run ${q.label} sample · catalog tree jumps to ${q.table}`}
                          >
                            {q.label}
                          </button>
                        ))}
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRun()}
                        disabled={running || !sql.trim()}
                        className="ml-auto shrink-0 inline-flex items-center gap-1.5 px-3 py-1 rounded text-[12px] font-medium text-white bg-[color:var(--brand-topbar)] hover:opacity-90 disabled:opacity-60"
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
                    </div>
                    <div className="flex-1 min-h-0">
                      <SQLEditorPanel
                        ref={editorRef}
                        value={sql}
                        onChange={setSql}
                        onRun={() => handleRun()}
                        catalogItems={CATALOG_ITEMS}
                        defaultCatalog={DEFAULT_CATALOG}
                      />
                    </div>
                  </div>
                </Panel>

                <PanelResizeHandle className="h-1 bg-slate-200 hover:bg-slate-300 transition-colors" />

                <Panel defaultSize={55} minSize={20}>
                  <div className="h-full flex flex-col bg-slate-50">
                    <div className="flex items-center gap-2 px-4 py-2 border-b border-slate-200 bg-white text-[12.5px]">
                      {running ? (
                        <>
                          <Loader2 className="h-3.5 w-3.5 text-blue-600 animate-spin" />
                          <span className="text-slate-600">Running query…</span>
                        </>
                      ) : error ? (
                        <>
                          <AlertCircle className="h-3.5 w-3.5 text-red-600" />
                          <span className="text-red-700 font-mono text-[12px] truncate">{error}</span>
                        </>
                      ) : result ? (
                        <>
                          <CheckCircle2 className="h-3.5 w-3.5 text-green-600" />
                          <span className="text-slate-600">
                            Query completed in{" "}
                            <span className="font-semibold text-slate-900">
                              {(result.elapsedMs / 1000).toFixed(2)}s
                            </span>
                            {" · "}
                            <span className="font-semibold text-slate-900">
                              {result.rowCount.toLocaleString()}
                            </span>{" "}
                            {result.rowCount === 1 ? "row" : "rows"}
                          </span>
                        </>
                      ) : (
                        <span className="text-slate-500">Ready to run query.</span>
                      )}
                    </div>
                    <div className="flex-1 min-h-0">
                      {error ? (
                        <pre className="px-4 py-3 text-[12px] text-red-700 bg-red-50 whitespace-pre-wrap font-mono">
                          {error}
                        </pre>
                      ) : result ? (
                        <QueryResultsTable
                          columns={result.columns}
                          data={result.data}
                          rowCount={result.rowCount}
                          executionTime={result.elapsedMs}
                        />
                      ) : (
                        <div className="px-4 py-6 text-[12.5px] text-slate-400 italic">
                          Press Run (or ⌘ + Enter) to execute the statement.
                        </div>
                      )}
                    </div>
                  </div>
                </Panel>
              </PanelGroup>
            </Panel>
          </PanelGroup>
        </div>
      </ModulePage>
  );
}

export default function WorkbenchPage() {
  return (
    <Suspense fallback={null}>
      <DesktopOnly
        title="The SQL Workbench is desktop-only"
        message="The catalog browser, SQL editor, and results grid need a larger screen. Open the Workbench on a desktop browser."
      >
        <WorkbenchInner />
      </DesktopOnly>
    </Suspense>
  );
}
