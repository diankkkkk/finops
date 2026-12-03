"use client";

/**
 * Unity Catalog browser tree — catalogs → schemas → tables → (columns).
 *
 * Lazy-loads each level via TanStack Query against the `/api/unity-catalog/*`
 * routes. Selection is purely a callback (`onItemSelect`) — the parent decides
 * what to do with a clicked node (e.g. inject a FROM clause into the SQL
 * editor).
 *
 * Ported from upstream firefly catalog-tree-view, restyled to Helix brand:
 * slate palette + var(--brand-topbar) accents, no shadcn ScrollArea/Spinner.
 */

import * as React from "react";
import { ChevronRight, Database, Folder, Table as TableIcon, Columns, Loader2 } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

export type CatalogViewMode = "editor" | "display";

// Truncation is handled by CSS `truncate` on the wrapping <span>, which
// adapts to the actual container width. We previously double-clipped
// with a JS character cap that made names like `equity_universe_enriched`
// (24 chars) render as `equity_universe_en…` even when the panel had
// room for the full string. Now the JS layer is a passthrough; the
// `title` attribute on each row carries the full name for hover.
function displayText(text: string, _viewMode: CatalogViewMode): string {
  return text;
}

function displayTableText(text: string, _viewMode: CatalogViewMode): string {
  return text;
}

export interface Catalog {
  name: string;
  comment?: string;
}

export interface Schema {
  name: string;
  catalog_name: string;
  comment?: string;
}

export interface Table {
  name: string;
  catalog_name: string;
  schema_name: string;
  table_type?: string;
  data_source_format?: string;
  comment?: string;
}

export interface Column {
  name: string;
  type_text: string;
  type_name?: string;
  nullable?: boolean;
  position?: number;
  comment?: string;
}

export type SelectedItem =
  | { type: "catalog"; catalog: string }
  | { type: "schema"; catalog: string; schema: string }
  | { type: "table"; catalog: string; schema: string; table: string }
  | { type: "column"; catalog: string; schema: string; table: string; column: string };

interface CatalogTreeViewProps {
  showColumns?: boolean;
  /** Fired on single click — purely a selection hint; the parent should NOT
   *  mutate the editor in response. */
  onItemSelect?: (item: SelectedItem) => void;
  /** Fired on double click — parent typically inserts the qualified name at
   *  the cursor. Non-destructive replacement for the old click-overwrite. */
  onItemActivate?: (item: SelectedItem) => void;
  className?: string;
  viewMode?: CatalogViewMode;
  controlledSelectedItemKey?: string | null;
  controlledExpandedNodes?: Set<string>;
  /** When provided, only the catalog whose name matches this is rendered. */
  filterCatalog?: string;
  /** Skip the catalog wrapper node and render its schemas at the top level.
   *  Useful when the surrounding chrome already names the catalog (so showing
   *  it again is redundant). Requires `filterCatalog`. */
  hideRootCatalog?: boolean;
  /** When provided, only this schema is shown (the others in `filterCatalog`
   *  are hidden) and it is auto-expanded. Useful on a SHARED catalog where the
   *  demo lives in a single schema and the rest are noise. */
  filterSchema?: string;
}

const rowBase =
  "flex items-center gap-1.5 w-full min-w-0 px-2 py-1 text-[12.5px] rounded-sm transition-colors text-slate-700 hover:bg-slate-100";
const rowSelected = "bg-[color:var(--brand-topbar)]/10 text-[color:var(--brand-topbar)]";

export function CatalogTreeView({
  showColumns = false,
  onItemSelect,
  onItemActivate,
  className,
  viewMode = "editor",
  controlledSelectedItemKey,
  controlledExpandedNodes,
  filterCatalog,
  hideRootCatalog = false,
  filterSchema,
}: CatalogTreeViewProps) {
  const [internalSelectedItemKey, setInternalSelectedItemKey] = React.useState<string | null>(null);
  const selectedItemKey =
    controlledSelectedItemKey !== undefined ? controlledSelectedItemKey : internalSelectedItemKey;

  // In rootless mode we go straight to schemas, so don't bother listing
  // catalogs at all — `filterCatalog` is the only one we'd render.
  const rootlessMode = hideRootCatalog && !!filterCatalog;
  const { data: catalogsData, isLoading, error } = useQuery({
    queryKey: ["uc-catalogs"],
    queryFn: async () => {
      const res = await fetch("/api/unity-catalog/catalogs");
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body?.error || `Failed to fetch catalogs (${res.status})`);
      }
      const data = await res.json();
      return (data.catalogs ?? []) as Catalog[];
    },
    enabled: !rootlessMode,
    refetchOnWindowFocus: true,
    staleTime: 0,
  });

  const handleCatalogClick = (catalog: string) => {
    if (controlledSelectedItemKey === undefined) {
      setInternalSelectedItemKey(`catalog:${catalog}`);
    }
    onItemSelect?.({ type: "catalog", catalog });
  };
  const handleSchemaClick = (catalog: string, schema: string) => {
    if (controlledSelectedItemKey === undefined) {
      setInternalSelectedItemKey(`schema:${catalog}.${schema}`);
    }
    onItemSelect?.({ type: "schema", catalog, schema });
  };
  const handleTableClick = (catalog: string, schema: string, table: string) => {
    if (controlledSelectedItemKey === undefined) {
      setInternalSelectedItemKey(`table:${catalog}.${schema}.${table}`);
    }
    onItemSelect?.({ type: "table", catalog, schema, table });
  };
  const handleColumnClick = (
    catalog: string,
    schema: string,
    table: string,
    column: string,
  ) => {
    if (controlledSelectedItemKey === undefined) {
      setInternalSelectedItemKey(`column:${catalog}.${schema}.${table}.${column}`);
    }
    onItemSelect?.({ type: "column", catalog, schema, table, column });
  };

  const fireActivate = (item: SelectedItem) => onItemActivate?.(item);

  // Rootless mode: skip catalog enumeration entirely; render schemas of
  // `filterCatalog` at the top level. Most useful when the surrounding UI
  // already names the catalog.
  if (rootlessMode && filterCatalog) {
    return (
      <TooltipProvider delayDuration={300}>
        <div className={cn("h-full overflow-auto", className)}>
          <div className="px-2 py-2 space-y-0.5">
            <SchemaList
              catalogName={filterCatalog}
              filterSchema={filterSchema}
              showColumns={showColumns}
              viewMode={viewMode}
              onSchemaClick={handleSchemaClick}
              onTableClick={handleTableClick}
              onColumnClick={handleColumnClick}
              onActivate={fireActivate}
              selectedItemKey={selectedItemKey}
              controlledExpandedNodes={controlledExpandedNodes}
            />
          </div>
        </div>
      </TooltipProvider>
    );
  }

  if (isLoading) {
    return (
      <div className={cn("flex items-center gap-2 px-3 py-4 text-[12px] text-slate-500", className)}>
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        Loading catalogs…
      </div>
    );
  }

  if (error) {
    return (
      <div className={cn("px-3 py-4 text-[12px] text-red-700", className)}>
        {error instanceof Error ? error.message : String(error)}
      </div>
    );
  }

  const catalogs = filterCatalog
    ? (catalogsData ?? []).filter((c) => c.name === filterCatalog)
    : catalogsData ?? [];

  if (catalogs.length === 0) {
    return (
      <div className={cn("px-3 py-4 text-[12px] text-slate-400 italic", className)}>
        {filterCatalog
          ? `Catalog "${filterCatalog}" is not visible to the current principal.`
          : "No catalogs visible."}
      </div>
    );
  }

  return (
    <TooltipProvider delayDuration={300}>
      <div className={cn("h-full overflow-auto", className)}>
        <div className="px-2 py-2 space-y-0.5">
          {catalogs.map((catalog) => (
            <CatalogNode
              key={catalog.name}
              catalog={catalog}
              showColumns={showColumns}
              viewMode={viewMode}
              onCatalogClick={handleCatalogClick}
              onSchemaClick={handleSchemaClick}
              onTableClick={handleTableClick}
              onColumnClick={handleColumnClick}
              onActivate={fireActivate}
              selectedItemKey={selectedItemKey}
              controlledExpandedNodes={controlledExpandedNodes}
              defaultOpen={catalogs.length === 1}
            />
          ))}
        </div>
      </div>
    </TooltipProvider>
  );
}

interface CatalogNodeProps {
  catalog: Catalog;
  showColumns: boolean;
  viewMode: CatalogViewMode;
  onCatalogClick: (catalog: string) => void;
  onSchemaClick: (catalog: string, schema: string) => void;
  onTableClick: (catalog: string, schema: string, table: string) => void;
  onColumnClick: (catalog: string, schema: string, table: string, column: string) => void;
  onActivate: (item: SelectedItem) => void;
  selectedItemKey: string | null;
  controlledExpandedNodes?: Set<string>;
  defaultOpen?: boolean;
}

function CatalogNode({
  catalog,
  showColumns,
  viewMode,
  onCatalogClick,
  onSchemaClick,
  onTableClick,
  onColumnClick,
  onActivate,
  selectedItemKey,
  controlledExpandedNodes,
  defaultOpen = false,
}: CatalogNodeProps) {
  const nodeKey = `catalog:${catalog.name}`;
  const [isOpen, setIsOpen] = React.useState(
    controlledExpandedNodes?.has(nodeKey) ?? defaultOpen,
  );
  const isSelected = selectedItemKey === nodeKey;

  React.useEffect(() => {
    if (controlledExpandedNodes?.has(nodeKey)) setIsOpen(true);
  }, [controlledExpandedNodes, nodeKey]);

  return (
    <Collapsible open={isOpen} onOpenChange={setIsOpen} className="group/cat">
      <Tooltip>
        <TooltipTrigger asChild>
          <CollapsibleTrigger asChild>
            <button
              type="button"
              onClick={(e) => {
                if (!(e.target as HTMLElement).closest("[data-chevron]")) {
                  onCatalogClick(catalog.name);
                }
              }}
              onDoubleClick={(e) => {
                if ((e.target as HTMLElement).closest("[data-chevron]")) return;
                onActivate({ type: "catalog", catalog: catalog.name });
              }}
              className={cn(rowBase, "font-medium", isSelected && rowSelected)}
            >
              <ChevronRight
                data-chevron
                className={cn(
                  "h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform",
                  isOpen && "rotate-90",
                )}
              />
              <Database className="h-3.5 w-3.5 shrink-0 text-[color:var(--brand-topbar)]" />
              <span className="truncate">{displayText(catalog.name, viewMode)}</span>
            </button>
          </CollapsibleTrigger>
        </TooltipTrigger>
        <TooltipContent side="right">
          <p className="font-mono text-[11px]">{catalog.name}</p>
        </TooltipContent>
      </Tooltip>
      <CollapsibleContent className="pl-4">
        {isOpen && (
          <SchemaList
            catalogName={catalog.name}
            showColumns={showColumns}
            viewMode={viewMode}
            onSchemaClick={onSchemaClick}
            onTableClick={onTableClick}
            onColumnClick={onColumnClick}
            onActivate={onActivate}
            selectedItemKey={selectedItemKey}
            controlledExpandedNodes={controlledExpandedNodes}
          />
        )}
      </CollapsibleContent>
    </Collapsible>
  );
}

interface SchemaListProps {
  catalogName: string;
  /** When set, render only this schema (auto-expanded) and hide the rest. */
  filterSchema?: string;
  showColumns: boolean;
  viewMode: CatalogViewMode;
  onSchemaClick: (catalog: string, schema: string) => void;
  onTableClick: (catalog: string, schema: string, table: string) => void;
  onColumnClick: (catalog: string, schema: string, table: string, column: string) => void;
  onActivate: (item: SelectedItem) => void;
  selectedItemKey: string | null;
  controlledExpandedNodes?: Set<string>;
}

function SchemaList({
  catalogName,
  filterSchema,
  showColumns,
  viewMode,
  onSchemaClick,
  onTableClick,
  onColumnClick,
  onActivate,
  selectedItemKey,
  controlledExpandedNodes,
}: SchemaListProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["uc-schemas", catalogName],
    queryFn: async () => {
      const res = await fetch(`/api/unity-catalog/schemas?catalog_name=${encodeURIComponent(catalogName)}`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body?.error || `Failed to fetch schemas (${res.status})`);
      }
      const json = await res.json();
      // Hide UC's per-catalog `information_schema` — analysts don't browse it
      // and it would just clutter the tree under every catalog.
      const all = (json.schemas ?? []) as Schema[];
      return all.filter((s) => s.name !== "information_schema");
    },
    refetchOnWindowFocus: true,
    staleTime: 0,
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 px-2 py-1 text-[11.5px] text-slate-400">
        <Loader2 className="h-3 w-3 animate-spin" />
        Loading schemas…
      </div>
    );
  }
  if (error) {
    return (
      <div className="px-2 py-1 text-[11.5px] text-red-700">
        {error instanceof Error ? error.message : String(error)}
      </div>
    );
  }

  // On a shared catalog, scope to just the demo schema and auto-expand it.
  const schemas = (data ?? []).filter((s) => !filterSchema || s.name === filterSchema);

  return (
    <div className="space-y-0.5">
      {schemas.map((schema) => (
        <SchemaNode
          key={`${schema.catalog_name}.${schema.name}`}
          schema={schema}
          defaultOpen={!!filterSchema && schema.name === filterSchema}
          showColumns={showColumns}
          viewMode={viewMode}
          onSchemaClick={onSchemaClick}
          onTableClick={onTableClick}
          onColumnClick={onColumnClick}
          onActivate={onActivate}
          selectedItemKey={selectedItemKey}
          controlledExpandedNodes={controlledExpandedNodes}
        />
      ))}
    </div>
  );
}

interface SchemaNodeProps {
  schema: Schema;
  /** Start expanded (used when this is the sole filtered schema). */
  defaultOpen?: boolean;
  showColumns: boolean;
  viewMode: CatalogViewMode;
  onSchemaClick: (catalog: string, schema: string) => void;
  onTableClick: (catalog: string, schema: string, table: string) => void;
  onColumnClick: (catalog: string, schema: string, table: string, column: string) => void;
  onActivate: (item: SelectedItem) => void;
  selectedItemKey: string | null;
  controlledExpandedNodes?: Set<string>;
}

function SchemaNode({
  schema,
  defaultOpen = false,
  showColumns,
  viewMode,
  onSchemaClick,
  onTableClick,
  onColumnClick,
  onActivate,
  selectedItemKey,
  controlledExpandedNodes,
}: SchemaNodeProps) {
  const nodeKey = `schema:${schema.catalog_name}.${schema.name}`;
  const [isOpen, setIsOpen] = React.useState(defaultOpen || (controlledExpandedNodes?.has(nodeKey) ?? false));
  const isSelected = selectedItemKey === nodeKey;

  React.useEffect(() => {
    if (controlledExpandedNodes?.has(nodeKey)) setIsOpen(true);
  }, [controlledExpandedNodes, nodeKey]);

  return (
    <Collapsible open={isOpen} onOpenChange={setIsOpen} className="group/sch">
      <Tooltip>
        <TooltipTrigger asChild>
          <CollapsibleTrigger asChild>
            <button
              type="button"
              onClick={(e) => {
                if (!(e.target as HTMLElement).closest("[data-chevron]")) {
                  onSchemaClick(schema.catalog_name, schema.name);
                }
              }}
              onDoubleClick={(e) => {
                if ((e.target as HTMLElement).closest("[data-chevron]")) return;
                onActivate({
                  type: "schema",
                  catalog: schema.catalog_name,
                  schema: schema.name,
                });
              }}
              className={cn(rowBase, isSelected && rowSelected)}
            >
              <ChevronRight
                data-chevron
                className={cn(
                  "h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform",
                  isOpen && "rotate-90",
                )}
              />
              <Folder className="h-3.5 w-3.5 shrink-0 text-amber-600" />
              <span className="truncate">{displayText(schema.name, viewMode)}</span>
            </button>
          </CollapsibleTrigger>
        </TooltipTrigger>
        <TooltipContent side="right" className="max-w-xs">
          <p className="font-mono text-[11px]">{schema.catalog_name}.{schema.name}</p>
          {schema.comment ? (
            <p className="mt-1 text-[11px] text-slate-300 whitespace-pre-wrap">{schema.comment}</p>
          ) : null}
        </TooltipContent>
      </Tooltip>
      <CollapsibleContent className="pl-4">
        {isOpen && (
          <TableList
            catalogName={schema.catalog_name}
            schemaName={schema.name}
            showColumns={showColumns}
            viewMode={viewMode}
            onTableClick={onTableClick}
            onColumnClick={onColumnClick}
            onActivate={onActivate}
            selectedItemKey={selectedItemKey}
          />
        )}
      </CollapsibleContent>
    </Collapsible>
  );
}

interface TableListProps {
  catalogName: string;
  schemaName: string;
  showColumns: boolean;
  viewMode: CatalogViewMode;
  onTableClick: (catalog: string, schema: string, table: string) => void;
  onColumnClick: (catalog: string, schema: string, table: string, column: string) => void;
  onActivate: (item: SelectedItem) => void;
  selectedItemKey: string | null;
}

function TableList({
  catalogName,
  schemaName,
  showColumns,
  viewMode,
  onTableClick,
  onColumnClick,
  onActivate,
  selectedItemKey,
}: TableListProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["uc-tables", catalogName, schemaName],
    queryFn: async () => {
      const res = await fetch(
        `/api/unity-catalog/tables?catalog_name=${encodeURIComponent(catalogName)}&schema_name=${encodeURIComponent(schemaName)}`,
      );
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body?.error || `Failed to fetch tables (${res.status})`);
      }
      const json = await res.json();
      return (json.tables ?? []) as Table[];
    },
    refetchOnWindowFocus: true,
    staleTime: 0,
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 px-2 py-1 text-[11.5px] text-slate-400">
        <Loader2 className="h-3 w-3 animate-spin" />
        Loading tables…
      </div>
    );
  }
  if (error) {
    return (
      <div className="px-2 py-1 text-[11.5px] text-red-700">
        {error instanceof Error ? error.message : String(error)}
      </div>
    );
  }

  return (
    <div className="space-y-0.5">
      {(data ?? []).map((table) => (
        <TableNode
          key={`${table.catalog_name}.${table.schema_name}.${table.name}`}
          table={table}
          showColumns={showColumns}
          viewMode={viewMode}
          onTableClick={onTableClick}
          onColumnClick={onColumnClick}
          onActivate={onActivate}
          selectedItemKey={selectedItemKey}
        />
      ))}
    </div>
  );
}

interface TableNodeProps {
  table: Table;
  showColumns: boolean;
  viewMode: CatalogViewMode;
  onTableClick: (catalog: string, schema: string, table: string) => void;
  onColumnClick: (catalog: string, schema: string, table: string, column: string) => void;
  onActivate: (item: SelectedItem) => void;
  selectedItemKey: string | null;
}

function TableNode({
  table,
  showColumns,
  viewMode,
  onTableClick,
  onColumnClick,
  onActivate,
  selectedItemKey,
}: TableNodeProps) {
  const [isOpen, setIsOpen] = React.useState(false);
  const itemKey = `table:${table.catalog_name}.${table.schema_name}.${table.name}`;
  const isSelected = selectedItemKey === itemKey;
  const fullName = `${table.catalog_name}.${table.schema_name}.${table.name}`;

  const isView = table.table_type?.toUpperCase().includes("VIEW");
  const tableMeta = (
    <TooltipContent side="right" className="max-w-xs">
      <p className="font-mono text-[11px]">{fullName}</p>
      <p className="mt-1 text-[10.5px] uppercase tracking-wide text-slate-300">
        {table.table_type ?? "TABLE"}
        {table.data_source_format ? ` · ${table.data_source_format}` : ""}
      </p>
      {table.comment ? (
        <p className="mt-1 text-[11px] text-slate-300 whitespace-pre-wrap">{table.comment}</p>
      ) : null}
    </TooltipContent>
  );

  const activateTable = () =>
    onActivate({
      type: "table",
      catalog: table.catalog_name,
      schema: table.schema_name,
      table: table.name,
    });

  if (!showColumns) {
    return (
      <Tooltip>
        <TooltipTrigger asChild>
          <button
            type="button"
            onClick={() => onTableClick(table.catalog_name, table.schema_name, table.name)}
            onDoubleClick={activateTable}
            className={cn(rowBase, isSelected && rowSelected)}
          >
            <TableIcon className={cn("h-3.5 w-3.5 shrink-0", isView ? "text-violet-600" : "text-emerald-600")} />
            <span className="truncate">{displayTableText(table.name, viewMode)}</span>
          </button>
        </TooltipTrigger>
        {tableMeta}
      </Tooltip>
    );
  }

  return (
    <Collapsible open={isOpen} onOpenChange={setIsOpen} className="group/tbl">
      <Tooltip>
        <TooltipTrigger asChild>
          <CollapsibleTrigger asChild>
            <button
              type="button"
              onClick={(e) => {
                if (!(e.target as HTMLElement).closest("[data-chevron]")) {
                  onTableClick(table.catalog_name, table.schema_name, table.name);
                }
              }}
              onDoubleClick={(e) => {
                if ((e.target as HTMLElement).closest("[data-chevron]")) return;
                activateTable();
              }}
              className={cn(rowBase, isSelected && rowSelected)}
            >
              <ChevronRight
                data-chevron
                className={cn(
                  "h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform",
                  isOpen && "rotate-90",
                )}
              />
              <TableIcon className={cn("h-3.5 w-3.5 shrink-0", isView ? "text-violet-600" : "text-emerald-600")} />
              <span className="truncate">{displayTableText(table.name, viewMode)}</span>
              {isView ? (
                <span className="ml-auto shrink-0 text-[9.5px] uppercase tracking-wide text-violet-600/80 font-medium">
                  view
                </span>
              ) : null}
            </button>
          </CollapsibleTrigger>
        </TooltipTrigger>
        {tableMeta}
      </Tooltip>
      <CollapsibleContent className="pl-4">
        {isOpen && (
          <ColumnList
            fullName={fullName}
            catalogName={table.catalog_name}
            schemaName={table.schema_name}
            tableName={table.name}
            onColumnClick={onColumnClick}
            onActivate={onActivate}
            selectedItemKey={selectedItemKey}
          />
        )}
      </CollapsibleContent>
    </Collapsible>
  );
}

interface ColumnListProps {
  fullName: string;
  catalogName: string;
  schemaName: string;
  tableName: string;
  onColumnClick: (catalog: string, schema: string, table: string, column: string) => void;
  onActivate: (item: SelectedItem) => void;
  selectedItemKey: string | null;
}

function ColumnList({
  fullName,
  catalogName,
  schemaName,
  tableName,
  onColumnClick,
  onActivate,
  selectedItemKey,
}: ColumnListProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["uc-table-details", fullName],
    queryFn: async () => {
      const res = await fetch(`/api/unity-catalog/table-details?full_name=${encodeURIComponent(fullName)}`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body?.error || `Failed to fetch table details (${res.status})`);
      }
      return res.json() as Promise<{ columns?: Column[] }>;
    },
    refetchOnWindowFocus: true,
    staleTime: 0,
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 px-2 py-1 text-[11.5px] text-slate-400">
        <Loader2 className="h-3 w-3 animate-spin" />
        Loading columns…
      </div>
    );
  }
  if (error) {
    return (
      <div className="px-2 py-1 text-[11.5px] text-red-700">
        {error instanceof Error ? error.message : String(error)}
      </div>
    );
  }

  const columns = data?.columns ?? [];
  if (columns.length === 0) {
    return <div className="px-2 py-1 text-[11px] text-slate-400 italic">No column metadata.</div>;
  }

  return (
    <div className="space-y-0">
      {columns.map((column) => {
        const notNull = column.nullable === false;
        const itemKey = `column:${catalogName}.${schemaName}.${tableName}.${column.name}`;
        const isSelected = selectedItemKey === itemKey;
        return (
          <Tooltip key={column.name}>
            <TooltipTrigger asChild>
              <button
                type="button"
                onClick={() => onColumnClick(catalogName, schemaName, tableName, column.name)}
                onDoubleClick={() =>
                  onActivate({
                    type: "column",
                    catalog: catalogName,
                    schema: schemaName,
                    table: tableName,
                    column: column.name,
                  })
                }
                className={cn(
                  "flex items-baseline gap-1.5 w-full text-left px-2 py-0.5 text-[11.5px] text-slate-600 min-w-0 hover:bg-slate-100 rounded-sm",
                  isSelected && "bg-[color:var(--brand-topbar)]/10 text-[color:var(--brand-topbar)]",
                )}
              >
                <Columns className="h-3 w-3 shrink-0 self-center text-slate-400" />
                <span className="truncate">{column.name}</span>
                {notNull ? (
                  <span className="shrink-0 text-[9px] uppercase tracking-wide text-amber-600/80 font-medium">
                    NN
                  </span>
                ) : null}
                <span
                  className="ml-auto shrink-0 font-mono text-[10.5px] text-[color:var(--brand-topbar)]/80 truncate max-w-[40%]"
                  title={column.type_text}
                >
                  {column.type_text}
                </span>
              </button>
            </TooltipTrigger>
            <TooltipContent side="right" className="max-w-xs">
              <p className="font-mono text-[11px]">
                <span className="font-semibold">{column.name}</span>
                <span className="text-slate-300"> : </span>
                <span>{column.type_text}</span>
              </p>
              <p className="mt-1 text-[10.5px] uppercase tracking-wide text-slate-300">
                {column.nullable === false ? "NOT NULL" : "Nullable"} · double-click to insert
              </p>
              {column.comment ? (
                <p className="mt-1 text-[11px] text-slate-300 whitespace-pre-wrap">
                  {column.comment}
                </p>
              ) : null}
            </TooltipContent>
          </Tooltip>
        );
      })}
    </div>
  );
}
