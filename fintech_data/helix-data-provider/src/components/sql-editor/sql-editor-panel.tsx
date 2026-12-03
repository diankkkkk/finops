"use client";

import * as React from "react";
import CodeMirror, { type ReactCodeMirrorRef } from "@uiw/react-codemirror";
import { sql, type SQLNamespace } from "@codemirror/lang-sql";
import { keymap } from "@codemirror/view";
import type { CatalogItems } from "@/lib/catalog-items";
import { DatabricksSQL } from "@/lib/databricks-sql-dialect";

/**
 * Workbench SQL editor — CodeMirror 6 with the SQL language pack.
 *
 * When `catalogItems` is supplied, we hand lang-sql a nested `SQLNamespace`
 * keyed by `catalog → schema → table → column[]` plus a top-level
 * `schema → table → column[]` view so unqualified `schema.table.column`
 * references autocomplete the same way they execute on the warehouse
 * (which has a default catalog configured at the session level).
 *
 * Parents can grab a ref to call `insertAtCursor(text)` — used by the
 * catalog tree's double-click to drop a fully-qualified name in place
 * without clobbering the analyst's existing query.
 */
export interface SQLEditorHandle {
  insertAtCursor: (text: string) => void;
  focus: () => void;
}

interface SQLEditorPanelProps {
  value: string;
  onChange: (value: string) => void;
  onRun?: () => void;
  readOnly?: boolean;
  catalogItems?: CatalogItems;
  /** Catalog name used as `defaultSchema` for lang-sql so two-part refs work. */
  defaultCatalog?: string;
}

function buildSchemaNamespace(items: CatalogItems): SQLNamespace {
  const ns: Record<string, SQLNamespace> = {};

  for (const catalog of items.catalogs) {
    const catalogNs: Record<string, SQLNamespace> = {};
    const schemas = items.schemas[catalog] ?? [];

    for (const schema of schemas) {
      const schemaNs: Record<string, SQLNamespace> = {};
      const tables = items.tables[catalog]?.[schema] ?? [];

      for (const table of tables) {
        const cols = items.columns[`${catalog}.${schema}.${table}`] ?? [];
        // lang-sql accepts string[] OR Completion[] at the leaf; Completion
        // gives us a `detail` (column type) shown in the popup, which is the
        // whole point for an analyst building a query.
        schemaNs[table] = cols.map((c) => ({
          label: c.name,
          type: "property",
          detail: c.type,
        }));
      }
      catalogNs[schema] = schemaNs;

      // Also expose `schema.table` at the top level so the much more common
      // two-part reference (since warehouse session has default catalog set)
      // gets the same autocomplete tree.
      ns[schema] = ns[schema] ?? {};
      Object.assign(ns[schema] as Record<string, SQLNamespace>, schemaNs);
    }
    ns[catalog] = catalogNs;
  }

  return ns;
}

export const SQLEditorPanel = React.forwardRef<SQLEditorHandle, SQLEditorPanelProps>(
  function SQLEditorPanel(
    { value, onChange, onRun, readOnly = false, catalogItems, defaultCatalog },
    ref,
  ) {
    const cmRef = React.useRef<ReactCodeMirrorRef>(null);

    const runKeymap = React.useMemo(
      () =>
        keymap.of([
          {
            key: "Mod-Enter",
            run: () => {
              onRun?.();
              return true;
            },
          },
        ]),
      [onRun],
    );

    const sqlExtension = React.useMemo(() => {
      if (!catalogItems) return sql({ dialect: DatabricksSQL, upperCaseKeywords: true });
      return sql({
        dialect: DatabricksSQL,
        schema: buildSchemaNamespace(catalogItems),
        defaultSchema: defaultCatalog,
        upperCaseKeywords: true,
      });
    }, [catalogItems, defaultCatalog]);

    React.useImperativeHandle(
      ref,
      () => ({
        insertAtCursor(text: string) {
          const view = cmRef.current?.view;
          if (!view) return;
          const { from, to } = view.state.selection.main;
          view.dispatch({
            changes: { from, to, insert: text },
            selection: { anchor: from + text.length },
            scrollIntoView: true,
          });
          view.focus();
        },
        focus() {
          cmRef.current?.view?.focus();
        },
      }),
      [],
    );

    return (
      <div className="h-full w-full overflow-hidden border border-slate-200 rounded-md bg-white">
        <CodeMirror
          ref={cmRef}
          value={value}
          onChange={onChange}
          height="100%"
          extensions={[sqlExtension, runKeymap]}
          readOnly={readOnly}
          basicSetup={{
            lineNumbers: true,
            highlightActiveLine: true,
            highlightActiveLineGutter: true,
            autocompletion: true,
            bracketMatching: true,
            closeBrackets: true,
            syntaxHighlighting: true,
          }}
          style={{ height: "100%", fontSize: "13px" }}
        />
      </div>
    );
  },
);
