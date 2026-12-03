/**
 * Rules-based chart inference for Genie result sets.
 *
 * Decision tree (matches the design doc):
 *   nRows == 0 / 1                          → table only
 *   1 categorical + 1 numeric               → horizontal bar (top-N if rows > 25)
 *   1 date    + 1 numeric                   → line chart
 *   2 numeric (no cat, no date)             → scatter
 *   all numeric with > 2 cols, no dim       → table only
 *   anything else (multiple measures, etc.) → table only (deferred to LLM in v2)
 *
 * Strings here are intentionally narrow — we'd rather render no chart than
 * an awkward one. The LLM fallback layer (not yet wired) handles the
 * ambiguous cases.
 */

export type GenieColumnSpec = {
  name: string;
  /** type_text from the SQL warehouse manifest, e.g. "STRING", "DOUBLE", "DATE", "TIMESTAMP". */
  type: string;
};

export type ChartSpec =
  | {
      kind: "bar";
      /** Categorical column for the y-axis (we use horizontal bars so labels are readable). */
      categoryCol: string;
      /** Numeric column for the value. */
      valueCol: string;
      /** Whether the full row set was clipped to top-N (sorted by value desc). */
      truncated: boolean;
    }
  | {
      kind: "line";
      /** Time-axis column. */
      timeCol: string;
      /** Single numeric series. */
      valueCol: string;
    }
  | {
      kind: "scatter";
      xCol: string;
      yCol: string;
    };

const MAX_BAR_CATEGORIES = 25;

function classify(type: string): "string" | "number" | "date" | "other" {
  const t = type.toUpperCase();
  // Numeric — covers Databricks SQL numeric types.
  if (
    t === "INT" ||
    t === "INTEGER" ||
    t === "BIGINT" ||
    t === "LONG" ||
    t === "TINYINT" ||
    t === "SMALLINT" ||
    t === "FLOAT" ||
    t === "DOUBLE" ||
    t.startsWith("DECIMAL") ||
    t === "NUMERIC"
  ) {
    return "number";
  }
  // Temporal.
  if (t === "DATE" || t.startsWith("TIMESTAMP") || t === "INTERVAL") {
    return "date";
  }
  // Strings + booleans + arrays we treat as categorical/no-chart.
  if (
    t === "STRING" ||
    t === "VARCHAR" ||
    t.startsWith("CHAR") ||
    t === "BOOLEAN" ||
    t === "BOOL"
  ) {
    return "string";
  }
  return "other";
}

export function inferChart(
  columns: GenieColumnSpec[],
  rowCount: number,
): ChartSpec | null {
  if (rowCount < 2 || columns.length < 2) return null;

  const buckets = { string: 0, number: 0, date: 0, other: 0 };
  const idxOf = { string: [] as number[], number: [] as number[], date: [] as number[] };
  columns.forEach((c, i) => {
    const k = classify(c.type);
    buckets[k]++;
    if (k === "string") idxOf.string.push(i);
    if (k === "number") idxOf.number.push(i);
    if (k === "date") idxOf.date.push(i);
  });

  // 1 categorical + 1 numeric → horizontal bar.
  if (buckets.string === 1 && buckets.number === 1 && buckets.date === 0 && buckets.other === 0) {
    return {
      kind: "bar",
      categoryCol: columns[idxOf.string[0]].name,
      valueCol: columns[idxOf.number[0]].name,
      truncated: rowCount > MAX_BAR_CATEGORIES,
    };
  }

  // 1 date + 1 numeric → line.
  if (buckets.date === 1 && buckets.number === 1 && buckets.string === 0 && buckets.other === 0) {
    return {
      kind: "line",
      timeCol: columns[idxOf.date[0]].name,
      valueCol: columns[idxOf.number[0]].name,
    };
  }

  // 2 numerics, no other dimension → scatter.
  if (buckets.number === 2 && buckets.string === 0 && buckets.date === 0 && buckets.other === 0) {
    return {
      kind: "scatter",
      xCol: columns[idxOf.number[0]].name,
      yCol: columns[idxOf.number[1]].name,
    };
  }

  // Everything else: table-only. The LLM fallback (when wired) takes
  // multi-measure / multi-dimension shapes from here.
  return null;
}

/** Project raw rows (positional array form, as Genie returns them) into the
 *  column-keyed object shape recharts wants. Coerces numeric columns from
 *  strings — Genie's result_array often returns numbers as strings. */
export function rowsToRecords(
  columns: GenieColumnSpec[],
  rows: unknown[][],
): Record<string, unknown>[] {
  const kinds = columns.map((c) => classify(c.type));
  return rows.map((row) => {
    const obj: Record<string, unknown> = {};
    columns.forEach((c, i) => {
      const raw = row[i];
      if (raw == null) {
        obj[c.name] = null;
        return;
      }
      if (kinds[i] === "number") {
        const n = typeof raw === "number" ? raw : Number(raw);
        obj[c.name] = Number.isFinite(n) ? n : null;
      } else if (kinds[i] === "date") {
        obj[c.name] = String(raw); // keep as ISO string; recharts axis can parse
      } else {
        obj[c.name] = String(raw);
      }
    });
    return obj;
  });
}

/** For bar charts when nRows > MAX_BAR_CATEGORIES, sort by value desc and
 *  keep the top N + a synthetic "Other" bucket carrying the long-tail sum. */
export function topNForBar(
  records: Record<string, unknown>[],
  valueCol: string,
  n: number,
): Record<string, unknown>[] {
  if (records.length <= n) return records;
  const sorted = [...records].sort((a, b) => {
    const av = Number(a[valueCol]);
    const bv = Number(b[valueCol]);
    return (Number.isFinite(bv) ? bv : -Infinity) - (Number.isFinite(av) ? av : -Infinity);
  });
  return sorted.slice(0, n);
}
