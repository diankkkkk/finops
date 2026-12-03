/**
 * API layer: fetches from Flask backend and maps response to React DashboardData shape.
 * Backend datasets, synthetic data (mock), and Genie remain on Flask.
 */

import type { DashboardData, InsightItem, InsightSeverity, InsightStatus } from "./types/dashboard"
import type { Timeframe } from "./types/dashboard"

const API_BASE = ""

export interface FlaskDashboardResponse {
  timestamp?: string
  as_of_iso?: string
  alerts?: { items: Array<{ severity: string; message: string }>; counts?: Record<string, number> }
  executive_metrics?: {
    fed?: {
      current_balance_b?: number
      change_text?: string
      chart_labels?: string[]
      chart_actual?: number[]
      chart_forecast?: number[]
    }
    cash?: {
      total_b?: number
      change_text?: string
      fed_b?: number
      operating_b?: number
      correspondent_b?: number
      sweep_b?: number
    }
    regulatory?: {
      lcr_pct?: number
      nsfr_pct?: number
      ilst_days?: string
      lcr_surplus_b?: number
      total_hqla_b?: number
    }
    deposits?: {
      total_b?: number
      change_text?: string
      chart_labels?: string[]
      chart_values?: number[]
    }
    alerts_tile?: {
      critical?: number
      warning?: number
      info?: number
      rows?: Array<{ label: string; value: string; class?: string }>
    }
  }
  balance_sheet?: Record<string, unknown>
  loans?: Record<string, unknown>
  funding?: Record<string, unknown>
}

function parseChangeNumber(changeText: string): number {
  const m = changeText.match(/[+-]?[\d.]+/)
  return m ? parseFloat(m[0]) : 0
}

function buildInsightsFromAlerts(flask: FlaskDashboardResponse): InsightItem[] {
  const items = flask.alerts?.items ?? []
  const bySeverity = (s: string): InsightSeverity =>
    s === "critical" ? "red" : s === "warning" ? "yellow" : s === "action" ? "green" : "blue"
  const byStatus = (s: string): InsightStatus =>
    s === "critical" ? "Action Required" : s === "warning" ? "Under Review" : "Acknowledged"
  return items.slice(0, 10).map((a, i) => ({
    id: String(i + 1),
    badge: a.severity.toUpperCase(),
    severity: bySeverity(a.severity),
    text: a.message,
    portfolio: "Treasury",
    assignees: ["Treasury Ops"],
    status: byStatus(a.severity),
  }))
}

export function adaptFlaskToDashboard(flask: FlaskDashboardResponse): DashboardData {
  const fed = flask.executive_metrics?.fed ?? {}
  const cash = flask.executive_metrics?.cash ?? {}
  const reg = flask.executive_metrics?.regulatory ?? {}
  const dep = flask.executive_metrics?.deposits ?? {}
  const labels = fed.chart_labels ?? ["8AM", "10AM", "12PM", "2PM", "4PM", "EOD"]
  const actual = fed.chart_actual ?? [2.2, 2.35, 2.45, 2.4, 2.48, 2.52]
  const forecast = fed.chart_forecast ?? [2.2, 2.3, 2.38, 2.42, 2.5, 2.52]
  const insightItems = buildInsightsFromAlerts(flask)
  const escalated = insightItems.filter((i) => i.status === "Escalated").length
  const actionRequired = insightItems.filter((i) => i.status === "Action Required").length
  const underReview = insightItems.filter((i) => i.status === "Under Review").length
  const acknowledged = insightItems.filter((i) => i.status === "Acknowledged").length
  const alertsTile = flask.executive_metrics?.alerts_tile as
    | { rows?: Array<{ label: string; value: string; class?: string }>; critical?: number; warning?: number; info?: number }
    | undefined
  const alertRows = alertsTile?.rows ?? []
  const alertItems = alertRows.map((r) => ({
    label: r.label,
    severity: (r.class === "red" ? "critical" : r.class === "warning" ? "warning" : "info") as "critical" | "warning" | "info",
    detail: "",
    value: r.value,
  }))
  if (alertItems.length === 0 && flask.alerts?.items?.length) {
    flask.alerts.items.forEach((a) => {
      alertItems.push({
        label: a.message.slice(0, 60),
        severity: (a.severity === "critical" ? "critical" : a.severity === "warning" ? "warning" : "info") as "critical" | "warning" | "info",
        detail: a.message,
        value: "",
      })
    })
  }
  return {
    fedReserve: {
      currentBalance: fed.current_balance_b ?? 2.45,
      changeFromOpen: Math.abs(parseChangeNumber(fed.change_text ?? "250")),
      trend: labels.map((time, i) => ({ time, actual: actual[i] ?? 0, forecast: forecast[i] ?? 0 })),
    },
    consolidatedCash: {
      total: cash.total_b ?? 8.72,
      changePercent: parseChangeNumber(cash.change_text ?? "1.2"),
      breakdown: [
        { label: "Fed Account", value: cash.fed_b ?? 2.45 },
        { label: "Operating", value: cash.operating_b ?? 1.85 },
        { label: "Correspondent", value: cash.correspondent_b ?? 2.12 },
        { label: "Sweep", value: cash.sweep_b ?? 2.3 },
      ],
    },
    regulatory: {
      metrics: [
        { label: "LCR", value: `${reg.lcr_pct ?? 127}%`, ok: (reg.lcr_pct ?? 127) >= 100 },
        { label: "NSFR", value: `${reg.nsfr_pct ?? 115}%`, ok: (reg.nsfr_pct ?? 115) >= 100 },
        { label: "ILST", value: reg.ilst_days ?? "30d", ok: true },
      ],
      lcrSurplus: reg.lcr_surplus_b ?? 1.2,
      totalHQLA: reg.total_hqla_b ?? 4.8,
    },
    coreDeposits: {
      total: dep.total_b ?? 42.5,
      changePercent: parseChangeNumber(dep.change_text ?? "-0.8"),
      trend: (dep.chart_labels ?? ["W-4", "W-3", "W-2", "W-1", "Now"]).map((week, i) => ({
        week,
        value: (dep.chart_values ?? [43.2, 43, 42.8, 42.6, 42.5])[i] ?? 42.5,
      })),
    },
    alerts: {
      alerts: alertItems.length ? alertItems : [{ label: "No alerts", severity: "info" as const, detail: "", value: "" }],
      criticalCount: alertsTile?.critical ?? 0,
      warningCount: alertsTile?.warning ?? 0,
      infoCount: alertsTile?.info ?? 0,
    },
    insights: {
      items: insightItems,
      countByStatus: { escalated, actionRequired, underReview, acknowledged },
    },
    lastUpdated: flask.as_of_iso ? new Date(flask.as_of_iso) : new Date(),
  }
}

export async function fetchDashboardData(timeframe: Timeframe): Promise<DashboardData> {
  const res = await fetch(`${API_BASE}/api/dashboard?timeframe=${timeframe}`)
  if (!res.ok) throw new Error("Failed to fetch dashboard")
  const json: FlaskDashboardResponse = await res.json()
  return adaptFlaskToDashboard(json)
}

export async function askGenie(question: string, conversationId: string | null): Promise<{
  reply_text?: string
  sql?: string
  columns?: string[]
  rows?: Record<string, unknown>[]
  conversation_id?: string
  suggested_questions?: string[]
  ontology?: {
    table: string; fqn: string; url: string; label: string; layer: string
    grain: string; description: string; measures: string[]; dimensions?: string[]
    lineage?: { table: string; label: string; layer: string; url: string }[]
    lineage_source?: string
  }[]
  error?: string
}> {
  const res = await fetch(`${API_BASE}/api/genie/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, conversation_id: conversationId || undefined }),
  })
  const json = await res.json()
  if (!res.ok) throw new Error(json.error || "Genie request failed")
  return json
}
