export function formatAssumptionValue(value: number, unit: string): string {
  const u = unit.toUpperCase();
  if (u === "USD" || u.includes("NII")) {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 0,
    }).format(value);
  }
  if (unit.includes("%") || u.includes("YOY")) {
    return `${value.toLocaleString("en-US", { maximumFractionDigits: 2 })} ${unit}`;
  }
  return `${value.toLocaleString("en-US", { maximumFractionDigits: 3 })} ${unit}`;
}

export function formatPerformanceValue(value: number, unit: string): string {
  if (unit === "USD") {
    if (Math.abs(value) >= 1e9) {
      return `${(value / 1e9).toFixed(2)}B`;
    }
    if (Math.abs(value) >= 1e6) {
      return `${(value / 1e6).toFixed(1)}M`;
    }
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 0,
    }).format(value);
  }
  return `${value.toLocaleString("en-US", { maximumFractionDigits: 2 })} ${unit}`;
}

/** Forecast outputs panel — supports $ P&amp;L lines and % metrics (e.g. NIM). */
export function formatForecastKpi(kpiName: string, value: number, plan: number): string {
  const n = kpiName.toLowerCase();
  if (n.includes("nim") || (n.includes("%") && !n.includes("$"))) {
    return `${value.toFixed(2)}% vs ${plan.toFixed(2)}%`;
  }
  if (n.includes("active accounts")) {
    return `${Math.round(value).toLocaleString()} vs ${Math.round(plan).toLocaleString()} accts`;
  }
  return `${formatUsdCompact(value)} vs ${formatUsdCompact(plan)}`;
}

/** Actual / forecast / plan line for forecast output list. */
export function formatForecastTriple(kpiName: string, actual: number, forecast: number, plan: number): string {
  const n = kpiName.toLowerCase();
  if (n.includes("nim") || (n.includes("%") && !n.includes("$"))) {
    return `Act ${actual.toFixed(2)}% · Fcst ${forecast.toFixed(2)}% · Plan ${plan.toFixed(2)}%`;
  }
  if (n.includes("active accounts")) {
    return `Act ${Math.round(actual).toLocaleString()} · Fcst ${Math.round(forecast).toLocaleString()} · Plan ${Math.round(plan).toLocaleString()}`;
  }
  return `Act ${formatUsdCompact(actual)} · Fcst ${formatUsdCompact(forecast)} · Plan ${formatUsdCompact(plan)}`;
}

export function formatUsdCompact(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1e9) return `$${(value / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `$${(value / 1e6).toFixed(1)}M`;
  if (abs >= 1e3) return `$${(value / 1e3).toFixed(0)}K`;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(value);
}
