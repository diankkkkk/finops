"use client";

import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useState,
} from "react";
import { Loader2, AlertCircle, CheckCircle2 } from "lucide-react";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { SQLEditorPanel } from "@/components/sql-editor/sql-editor-panel";
import { QueryResultsTable } from "@/components/sql-editor/query-results-table";
import { CATALOG_ITEMS } from "@/lib/catalog-items";
import type { SqlExecutionResult } from "@/lib/databricks-sql";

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

export type EmbeddedWorkbenchHandle = {
  run: () => void;
};

/**
 * SQL editor + result table for embedding in product detail pages.
 *
 * Fixed total height with an internal vertical split — drag the handle to
 * trade editor space for result space. Total height is set by the parent;
 * editor/result heights are the initial split.
 *
 * The Run button lives OUTSIDE this component (next to the sample-query
 * picker), so the parent triggers execution via the imperative `run` handle
 * and mirrors `running` / `canRun` state from the callbacks.
 */
export const EmbeddedWorkbench = forwardRef<
  EmbeddedWorkbenchHandle,
  {
    initialSql: string;
    autoRun?: boolean;
    editorHeight?: number;
    resultHeight?: number;
    /**
     * Fill the parent (h-full) instead of using the fixed
     * editorHeight+resultHeight total. The initial split between editor and
     * result still respects the ratio of those props.
     */
    fitParent?: boolean;
    className?: string;
    onRunningChange?: (running: boolean) => void;
    onCanRunChange?: (canRun: boolean) => void;
  }
>(function EmbeddedWorkbench(
  {
    initialSql,
    autoRun = false,
    editorHeight = 280,
    resultHeight = 360,
    fitParent = false,
    className = "",
    onRunningChange,
    onCanRunChange,
  },
  ref,
) {
  const [sql, setSql] = useState(initialSql);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<DisplayResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleRun = useCallback(
    async (text?: string) => {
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
    },
    [sql],
  );

  useImperativeHandle(ref, () => ({ run: () => handleRun() }), [handleRun]);

  useEffect(() => {
    onRunningChange?.(running);
  }, [running, onRunningChange]);

  useEffect(() => {
    onCanRunChange?.(!!sql.trim());
  }, [sql, onCanRunChange]);

  const [autoRanSeed, setAutoRanSeed] = useState<string | null>(null);
  useEffect(() => {
    if (autoRun && autoRanSeed !== initialSql) {
      setAutoRanSeed(initialSql);
      handleRun(initialSql);
    }
  }, [autoRun, initialSql, autoRanSeed, handleRun]);

  const totalHeight = editorHeight + resultHeight;
  const editorPct = (editorHeight / totalHeight) * 100;
  const resultPct = 100 - editorPct;

  return (
    <div
      className={`bg-white border border-slate-200 rounded-md overflow-hidden ${
        fitParent ? "h-full" : ""
      } ${className}`}
      style={fitParent ? undefined : { height: totalHeight }}
    >
      <PanelGroup direction="vertical">
        <Panel defaultSize={editorPct} minSize={15}>
          <div className="h-full">
            <SQLEditorPanel
              value={sql}
              onChange={setSql}
              onRun={() => handleRun()}
              catalogItems={{
                catalogs: CATALOG_ITEMS.catalogs,
                schemas: CATALOG_ITEMS.schemas,
                tables: CATALOG_ITEMS.tables,
                columns: CATALOG_ITEMS.columns,
              }}
            />
          </div>
        </Panel>

        <PanelResizeHandle className="group relative h-1.5 bg-slate-200 hover:bg-blue-300 data-[resize-handle-state=drag]:bg-blue-400 transition-colors cursor-row-resize">
          <div className="absolute inset-x-0 top-1/2 -translate-y-1/2 mx-auto w-8 h-0.5 bg-slate-400 group-hover:bg-white rounded-full pointer-events-none" />
        </PanelResizeHandle>

        <Panel defaultSize={resultPct} minSize={15}>
          <div className="h-full bg-slate-50 flex flex-col">
            <div className="flex items-center gap-2 px-4 py-2 border-b border-slate-200 bg-white text-[12.5px] shrink-0">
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
                <span className="text-slate-500">Press Run to execute.</span>
              )}
            </div>
            <div className="flex-1 min-h-0 overflow-auto">
              {error ? (
                <pre className="px-4 py-3 text-[12px] text-red-700 bg-red-50 whitespace-pre-wrap font-mono">
                  {error}
                </pre>
              ) : result ? (
                <QueryResultsTable
                  columns={result.columns}
                  data={result.data}
                />
              ) : (
                <div className="px-4 py-6 text-[12.5px] text-slate-400 italic">
                  Results will appear here.
                </div>
              )}
            </div>
          </div>
        </Panel>
      </PanelGroup>
    </div>
  );
});
