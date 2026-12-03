/**
 * Seed catalog → schema → table → column metadata for the SQL editor's
 * autocomplete provider. Derived from the curated PRODUCTS list and the
 * Unity Catalog Metric Views so the autocomplete stays in sync with both
 * the documented datasets and the certified metrics surfaces.
 *
 * Metric-view "columns" surface dimensions and measures with distinct type
 * labels (DIMENSION / MEASURE) so the popup makes the difference visible —
 * a measure used without the right Metric View query syntax will fail at
 * runtime, and the type hint is the cue.
 */
import { PRODUCTS } from "@/lib/products";
import { METRIC_VIEWS } from "@/lib/metric-views";

export type CatalogItems = {
  catalogs: string[];
  schemas: Record<string, string[]>;
  tables: Record<string, Record<string, string[]>>;
  columns: Record<string, Array<{ name: string; type: string }>>;
};

function buildCatalogItems(): CatalogItems {
  const catalogs = new Set<string>();
  const schemas: Record<string, Set<string>> = {};
  const tables: Record<string, Record<string, Set<string>>> = {};
  const columns: Record<string, Array<{ name: string; type: string }>> = {};

  const register = (
    catalog: string,
    schema: string,
    table: string,
    cols: Array<{ name: string; type: string }>,
  ) => {
    catalogs.add(catalog);
    (schemas[catalog] ??= new Set()).add(schema);
    ((tables[catalog] ??= {})[schema] ??= new Set()).add(table);
    columns[`${catalog}.${schema}.${table}`] = cols;
    // Also key by `schema.table` so unqualified references autocomplete when
    // the default catalog is set on the warehouse session.
    columns[`${schema}.${table}`] = cols;
  };

  for (const p of PRODUCTS) {
    const parts = p.table.split(".");
    if (parts.length !== 3) continue;
    const [catalog, schema, table] = parts;
    register(
      catalog,
      schema,
      table,
      p.columns.map((c) => ({ name: c.name, type: c.type })),
    );
  }

  for (const mv of METRIC_VIEWS) {
    const parts = mv.fullName.split(".");
    if (parts.length !== 3) continue;
    const [catalog, schema, table] = parts;
    const cols = [
      ...mv.dimensions.map((d) => ({ name: d.name, type: "DIMENSION" })),
      ...mv.measures.map((m) => ({ name: m.name, type: "MEASURE" })),
    ];
    register(catalog, schema, table, cols);
  }

  return {
    catalogs: [...catalogs],
    schemas: Object.fromEntries(
      Object.entries(schemas).map(([k, v]) => [k, [...v]]),
    ),
    tables: Object.fromEntries(
      Object.entries(tables).map(([k, v]) => [
        k,
        Object.fromEntries(Object.entries(v).map(([s, t]) => [s, [...t]])),
      ]),
    ),
    columns,
  };
}

export const CATALOG_ITEMS = buildCatalogItems();
