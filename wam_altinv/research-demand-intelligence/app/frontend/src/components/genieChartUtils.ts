/** Shared helpers for rendering a Genie tabular result as a chart or table.
 *  Genie returns columns + string rows; we parse numeric columns from the
 *  string cells and decide whether the result is chartable. */

export interface ChartShape {
  /** Index of the categorical/label column. */
  labelIdx: number
  /** Indices of numeric columns to plot as bar series. */
  valueIdxs: number[]
}

/** Parse a string cell into a number, tolerating $, commas, %, and scientific
 *  notation. Returns null when the cell is not numeric. */
export function parseNum(cell: string | null | undefined): number | null {
  if (cell == null) return null
  const s = String(cell).trim()
  if (s === '') return null
  const cleaned = s.replace(/[$,%\s]/g, '')
  if (!/^-?\d*\.?\d+(e-?\d+)?$/i.test(cleaned)) return null
  const n = Number(cleaned)
  return Number.isFinite(n) ? n : null
}

/** A column is numeric when most of its non-empty cells parse as numbers. */
function columnIsNumeric(rows: string[][], idx: number): boolean {
  let total = 0
  let numeric = 0
  for (const r of rows) {
    const v = r[idx]
    if (v == null || String(v).trim() === '') continue
    total++
    if (parseNum(v) != null) numeric++
  }
  return total > 0 && numeric / total >= 0.8
}

/** Decide whether a result is chartable as a bar chart: at least one
 *  text/categorical column, at least one numeric column, and a small-ish row
 *  count. Returns the chart shape, or null when not chartable. */
export function detectChart(
  columns: string[] | null | undefined,
  rows: string[][] | null | undefined,
): ChartShape | null {
  if (!columns || !rows || rows.length === 0) return null
  // A compact bar chart only reads well for a small, clean categorical breakdown.
  // Larger results (e.g. daily time series) fall back to the table.
  if (rows.length > 14) return null
  if (columns.length < 2) return null

  const numericIdxs: number[] = []
  const textIdxs: number[] = []
  columns.forEach((_, i) => {
    if (columnIsNumeric(rows, i)) numericIdxs.push(i)
    else textIdxs.push(i)
  })

  if (textIdxs.length === 0 || numericIdxs.length === 0) return null

  // The label column must be (nearly) one value per row — i.e. a real category
  // breakdown, not a repeated key from a grouped/time-series result. This keeps
  // "by segment / by region / top clients" chartable while sending daily
  // time-series (repeated asset_class) to the table.
  const minDistinct = Math.ceil(rows.length * 0.9)
  const labelIdx = textIdxs.find((i) => {
    const distinct = new Set(rows.map((r) => (r[i] ?? '').trim())).size
    return distinct >= minDistinct
  })
  if (labelIdx === undefined) return null

  // Plot up to 3 numeric series to keep the compact chart readable.
  const valueIdxs = numericIdxs.slice(0, 3)
  return { labelIdx, valueIdxs }
}

/** Build recharts-friendly row objects from the raw string rows. Keys are the
 *  column names; the label column stays a string, value columns become numbers. */
export function toChartData(
  columns: string[],
  rows: string[][],
  shape: ChartShape,
): Array<Record<string, string | number>> {
  return rows.map((r) => {
    const obj: Record<string, string | number> = {}
    const rawLabel = r[shape.labelIdx] ?? ''
    obj.__label = String(rawLabel)
    shape.valueIdxs.forEach((vi) => {
      obj[columns[vi]] = parseNum(r[vi]) ?? 0
    })
    return obj
  })
}

/** Truncate a long axis label so the compact chart stays inside the panel. */
export function shortLabel(s: string, max = 14): string {
  return s.length > max ? s.slice(0, max - 1) + '…' : s
}
