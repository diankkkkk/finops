import { NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { executeSql } from "@/lib/databricks-sql";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const BANK_CAPITAL_CACHE_TAG = "dashboards-bank-capital";

type Row = unknown[];

type BankSnapshot = {
  ticker: string;
  name: string;
  category: string;
  // Latest-quarter snapshot
  totalAssetsB: number;
  commonEquityB: number;
  netIncomeB: number;
  netInterestIncomeB: number;
  eps: number | null;
  roe: number;          // %
  leverage: number;     // %
};

type QuarterPoint = {
  periodEnd: string;
  totalAssetsB: number;
  commonEquityB: number;
  netIncomeB: number;
  netInterestIncomeB: number;
  eps: number | null;
  roe: number;
  leverage: number;
};

type ScenarioRow = {
  scenario: string;
  description: string | null;
  quarterEnd: string;
  variable: string;
  value: number;
};

export type BankCapitalPayload = {
  asOf: string;
  banks: BankSnapshot[];
  history: Record<string, QuarterPoint[]>; // ticker → 8q
  scenarios: ScenarioRow[];
};

const KEY_ITEMS = {
  totalAssets: { statement: "balance_sheet", line: "Total Assets" },
  commonEquity: { statement: "balance_sheet", line: "Common Stock Equity" },
  netIncome: { statement: "income", line: "Net Income" },
  netInterestIncome: { statement: "income", line: "Net Interest Income" },
  eps: { statement: "income", line: "Diluted EPS" },
};

async function fetchFinancials(): Promise<Row[]> {
  // Group line items by statement so we can write a single OR-of-INs clause.
  // Databricks SQL doesn't support tuple-IN with VALUES, so we expand
  // (statement, line_item) pairs explicitly per statement.
  const byStatement = new Map<string, string[]>();
  for (const k of Object.values(KEY_ITEMS)) {
    const arr = byStatement.get(k.statement) ?? [];
    arr.push(k.line);
    byStatement.set(k.statement, arr);
  }
  const clauses = Array.from(byStatement.entries()).map(([statement, lines]) => {
    const inList = lines.map((l) => `'${l.replace(/'/g, "''")}'`).join(",");
    return `(f.statement = '${statement}' AND f.line_item IN (${inList}))`;
  });
  const sql = `
    SELECT f.ticker, f.period_end, f.statement, f.line_item, f.value
    FROM bank_financials_quarterly f
    WHERE ${clauses.join(" OR ")}
    ORDER BY f.ticker, f.period_end ASC, f.line_item
  `;
  const result = await executeSql(sql);
  return result.rows;
}

async function fetchUniverse(): Promise<Row[]> {
  const sql = `
    SELECT ticker, name, category
    FROM bank_universe
    ORDER BY ticker
  `;
  const result = await executeSql(sql);
  return result.rows;
}

async function fetchScenarios(): Promise<Row[]> {
  const sql = `
    SELECT scenario, scenario_description, quarter_end_date, variable_name, value
    FROM macro_scenarios
    ORDER BY scenario, quarter_end_date, variable_name
  `;
  const result = await executeSql(sql);
  return result.rows;
}

function deriveQuarter(quarterly: Map<string, Record<string, number>>): QuarterPoint[] {
  const out: QuarterPoint[] = [];
  const sortedDates = Array.from(quarterly.keys()).sort();
  for (const periodEnd of sortedDates) {
    const items = quarterly.get(periodEnd) ?? {};
    const totalAssets = items["Total Assets"] ?? 0;
    const commonEquity = items["Common Stock Equity"] ?? 0;
    const netIncome = items["Net Income"] ?? 0;
    const nii = items["Net Interest Income"] ?? 0;
    const eps = items["Diluted EPS"];
    const roe = commonEquity > 0 ? (netIncome * 4 / commonEquity) * 100 : 0;
    const leverage = totalAssets > 0 ? (commonEquity / totalAssets) * 100 : 0;
    out.push({
      periodEnd,
      totalAssetsB: totalAssets / 1e9,
      commonEquityB: commonEquity / 1e9,
      netIncomeB: netIncome / 1e9,
      netInterestIncomeB: nii / 1e9,
      eps: eps === undefined ? null : eps,
      roe,
      leverage,
    });
  }
  return out;
}

function buildPayload(finRows: Row[], uniRows: Row[], scenRows: Row[]): BankCapitalPayload {
  const universe = new Map<string, { name: string; category: string }>();
  for (const r of uniRows) {
    const [ticker, name, category] = r as [string, string, string];
    universe.set(ticker, { name, category });
  }

  // Bucket financials: ticker → periodEnd → line → value.
  const byTicker = new Map<string, Map<string, Record<string, number>>>();
  for (const r of finRows) {
    const [ticker, periodEnd, statement, lineItem, value] = r as [string, string, string, string, number | null];
    if (value == null) continue;
    if (!universe.has(ticker)) continue;
    const byPeriod = byTicker.get(ticker) ?? new Map<string, Record<string, number>>();
    const items = byPeriod.get(periodEnd) ?? {};
    items[lineItem] = Number(value);
    byPeriod.set(periodEnd, items);
    byTicker.set(ticker, byPeriod);
    void statement;
  }

  const history: Record<string, QuarterPoint[]> = {};
  const banks: BankSnapshot[] = [];
  let asOf = "";

  for (const ticker of universe.keys()) {
    const byPeriod = byTicker.get(ticker);
    if (!byPeriod || byPeriod.size === 0) continue;
    const series = deriveQuarter(byPeriod).slice(-8); // last 8 quarters
    history[ticker] = series;
    const last = series[series.length - 1];
    asOf = asOf > last.periodEnd ? asOf : last.periodEnd;
    const uni = universe.get(ticker)!;
    banks.push({
      ticker,
      name: uni.name,
      category: uni.category,
      totalAssetsB: last.totalAssetsB,
      commonEquityB: last.commonEquityB,
      netIncomeB: last.netIncomeB,
      netInterestIncomeB: last.netInterestIncomeB,
      eps: last.eps,
      roe: last.roe,
      leverage: last.leverage,
    });
  }

  banks.sort((a, b) => b.totalAssetsB - a.totalAssetsB);

  const scenarios: ScenarioRow[] = scenRows.map((r) => {
    const [scenario, description, quarterEnd, variable, value] = r as [string, string | null, string, string, number];
    return { scenario, description, quarterEnd, variable, value: Number(value) };
  });

  return { asOf, banks, history, scenarios };
}

const getPayload = unstable_cache(
  async (): Promise<BankCapitalPayload> => {
    const [fin, uni, scen] = await Promise.all([
      fetchFinancials(),
      fetchUniverse(),
      fetchScenarios(),
    ]);
    return buildPayload(fin, uni, scen);
  },
  ["dashboards-bank-capital-payload"],
  { tags: [BANK_CAPITAL_CACHE_TAG], revalidate: 3600 },
);

export async function GET() {
  try {
    const payload = await getPayload();
    return NextResponse.json(payload);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
