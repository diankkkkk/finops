/**
 * Deterministic rate card for custom-bundle pricing. Real production would
 * call a backend pricing service; for the demo this is a transparent formula
 * the audience can follow.
 */
import type { Product } from "@/lib/products";

export type RefreshFrequency = "daily" | "hourly" | "monthly";

export type BundleSelection = {
  /** product.id → set of column names selected from that product. */
  perProduct: Record<string, Set<string>>;
  /** Optional row filter expression applied to the bundle. */
  filter?: string;
  /** Refresh cadence the subscriber requested. */
  frequency: RefreshFrequency;
  /** Subscriber identifier (for the share grant). */
  recipientName: string;
};

export type PriceBreakdown = {
  base: number;
  perColumn: number;
  frequencyMultiplier: number;
  filterDiscount: number;
  total: number;
  /** Pre-formatted USD string for display, e.g. "$3,200" — pricing logic
   *  is the source of truth for formatting so call sites don't drift. */
  formatted: string;
  notes: string[];
};

const BASE_PER_PRODUCT_USD = 800;     // base monthly fee per included product
const PER_COLUMN_USD = 75;            // additional fee per non-key column
const KEY_COLUMNS = new Set(["ticker", "date", "series_id", "report_id"]);

const FREQUENCY_MULT: Record<RefreshFrequency, number> = {
  monthly: 0.7,
  daily: 1.0,
  hourly: 1.6,
};

export function priceBundle(
  selection: BundleSelection,
  products: Product[],
): PriceBreakdown {
  const notes: string[] = [];
  let base = 0;
  let perColumnCost = 0;
  let columnCount = 0;

  for (const product of products) {
    const cols = selection.perProduct[product.id];
    if (!cols || cols.size === 0) continue;
    base += BASE_PER_PRODUCT_USD;
    for (const col of cols) {
      if (!KEY_COLUMNS.has(col)) {
        perColumnCost += PER_COLUMN_USD;
        columnCount += 1;
      }
    }
  }

  if (base === 0) {
    return {
      base: 0,
      perColumn: 0,
      frequencyMultiplier: 1,
      filterDiscount: 0,
      total: 0,
      formatted: "$0",
      notes: ["Select at least one product to compute a quote."],
    };
  }

  const subtotal = base + perColumnCost;
  const freqMult = FREQUENCY_MULT[selection.frequency];
  const filterDiscount = selection.filter && selection.filter.trim().length > 0 ? 0.15 : 0;

  notes.push(
    `Base $${BASE_PER_PRODUCT_USD}/mo per included product · ${Object.keys(selection.perProduct).filter((id) => (selection.perProduct[id]?.size ?? 0) > 0).length} included.`,
  );
  notes.push(`Per-column add-on $${PER_COLUMN_USD}/mo · ${columnCount} non-key columns selected.`);
  notes.push(`${selection.frequency[0].toUpperCase() + selection.frequency.slice(1)} refresh multiplier: ×${freqMult.toFixed(2)}.`);
  if (filterDiscount > 0) {
    notes.push(`Row-filter applied → 15% volume-reduction discount.`);
  }

  const beforeDiscount = subtotal * freqMult;
  const total = beforeDiscount * (1 - filterDiscount);

  const rounded = Math.round(total);
  return {
    base,
    perColumn: perColumnCost,
    frequencyMultiplier: freqMult,
    filterDiscount,
    total: rounded,
    formatted: `$${rounded.toLocaleString("en-US")}`,
    notes,
  };
}

export function buildViewSql(selection: BundleSelection, products: Product[]): string {
  const blocks: string[] = [];
  const cleanRecipient = selection.recipientName
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_|_$/g, "") || "acme_corp";

  const catalogName = `helix_custom_${cleanRecipient}`;
  const shareName = `helix_custom_${cleanRecipient}`;

  blocks.push(`-- 1. Create a per-recipient catalog for ${selection.recipientName}'s shares`);
  blocks.push(`CREATE CATALOG IF NOT EXISTS ${catalogName};`);
  blocks.push(`CREATE SCHEMA IF NOT EXISTS ${catalogName}.curated;`);
  blocks.push("");

  blocks.push(`-- 2. One materialized view per included Helix product`);
  for (const product of products) {
    const cols = selection.perProduct[product.id];
    if (!cols || cols.size === 0) continue;
    const colList = [...cols].map((c) => `    ${c}`).join(",\n");
    const tableLeaf = product.table.split(".").slice(-1)[0];
    blocks.push(`CREATE OR REPLACE VIEW ${catalogName}.curated.${tableLeaf} AS`);
    blocks.push(`SELECT`);
    blocks.push(colList);
    blocks.push(`FROM ${product.table}`);
    if (selection.filter && selection.filter.trim().length > 0) {
      blocks.push(`WHERE ${selection.filter.trim()}`);
    }
    blocks.push(`;`);
    blocks.push("");
  }

  blocks.push(`-- 3. Create the Delta Share + Recipient (one-time)`);
  blocks.push(`CREATE SHARE IF NOT EXISTS ${shareName};`);
  blocks.push(`CREATE RECIPIENT IF NOT EXISTS ${cleanRecipient}_recipient`);
  blocks.push(`  USING ID '<recipient-sharing-identifier>';`);
  blocks.push("");

  blocks.push(`-- 4. Add the bundle views to the share`);
  for (const product of products) {
    const cols = selection.perProduct[product.id];
    if (!cols || cols.size === 0) continue;
    const tableLeaf = product.table.split(".").slice(-1)[0];
    blocks.push(`ALTER SHARE ${shareName} ADD TABLE ${catalogName}.curated.${tableLeaf};`);
  }
  blocks.push(`GRANT SELECT ON SHARE ${shareName} TO RECIPIENT ${cleanRecipient}_recipient;`);

  return blocks.join("\n");
}

const ALIASES = ["a", "b", "c", "d", "e", "f", "g", "h", "i"];

/**
 * Build the SELECT statement that previews the full bundle. Uses the
 * **declared** `joins` on each Product (not name-matching) to construct
 * verified JOIN clauses. Products without a declared join to the rest of the
 * selection are noted explicitly with a comment so the SQL is honest.
 *
 * Returns null when no products are selected.
 */
export function buildPreviewSql(selection: BundleSelection, products: Product[]): string | null {
  const included = products.filter(
    (p) => (selection.perProduct[p.id]?.size ?? 0) > 0,
  );
  if (included.length === 0) return null;

  const joinable = included.slice(0, ALIASES.length);
  const aliasByProductId = new Map<string, string>();
  joinable.forEach((p, i) => aliasByProductId.set(p.id, ALIASES[i]));

  // Build SELECT — alias.column per selected column, deduping by column name
  // (join keys appear in multiple tables but project once).
  const seen = new Set<string>();
  const selectExprs: string[] = [];
  joinable.forEach((p) => {
    const alias = aliasByProductId.get(p.id)!;
    const cols = [...(selection.perProduct[p.id] ?? new Set<string>())];
    for (const c of cols) {
      if (seen.has(c)) continue;
      seen.add(c);
      selectExprs.push(`  ${alias}.${c}`);
    }
  });

  const fromClause = `FROM ${joinable[0].table} AS ${ALIASES[0]}`;

  // For each additional table, find a DECLARED join to one of the already-
  // attached tables. We walk the already-attached set in reverse-add order so
  // newer tables prefer joining to the most recent neighbor — this naturally
  // yields chains like base→A→B when B declares a join to A.
  const attached: string[] = [joinable[0].id];
  const joinClauses: string[] = [];
  for (let i = 1; i < joinable.length; i++) {
    const p = joinable[i];
    const alias = aliasByProductId.get(p.id)!;
    let joinSql: string | null = null;

    // Try p's declared joins first (p → attached).
    for (let j = attached.length - 1; j >= 0; j--) {
      const otherId = attached[j];
      const decl = p.joins?.find((d) => d.productId === otherId);
      if (decl) {
        const otherAlias = aliasByProductId.get(otherId)!;
        const onClause = decl.on
          .map((k) => `${otherAlias}.${k} = ${alias}.${k}`)
          .join(" AND ");
        joinSql = `JOIN ${p.table} AS ${alias}\n  ON ${onClause}`;
        break;
      }
    }

    // Fallback: check if any already-attached product declared a join to p.
    if (!joinSql) {
      for (let j = attached.length - 1; j >= 0; j--) {
        const otherId = attached[j];
        const otherProduct = products.find((q) => q.id === otherId);
        const decl = otherProduct?.joins?.find((d) => d.productId === p.id);
        if (decl) {
          const otherAlias = aliasByProductId.get(otherId)!;
          const onClause = decl.on
            .map((k) => `${otherAlias}.${k} = ${alias}.${k}`)
            .join(" AND ");
          joinSql = `JOIN ${p.table} AS ${alias}\n  ON ${onClause}`;
          break;
        }
      }
    }

    if (joinSql) {
      joinClauses.push(joinSql);
    } else {
      joinClauses.push(
        `-- NOTE: ${p.name} has no declared JOIN to the rest of the bundle; included as CROSS JOIN.\nCROSS JOIN ${p.table} AS ${alias}`,
      );
    }
    attached.push(p.id);
  }

  let sql = `SELECT\n${selectExprs.join(",\n")}\n${fromClause}`;
  if (joinClauses.length > 0) {
    sql += `\n${joinClauses.join("\n")}`;
  }
  if (selection.filter && selection.filter.trim().length > 0) {
    sql += `\nWHERE ${selection.filter.trim()}`;
  }
  sql += `\nLIMIT 50;`;
  return sql;
}
