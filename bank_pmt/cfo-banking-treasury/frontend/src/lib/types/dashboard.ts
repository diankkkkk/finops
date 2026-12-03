export type Timeframe = "today" | "2d" | "7d" | "30d" | "90d"

export type AlertSeverity = "critical" | "warning" | "info"
export type InsightSeverity = "green" | "blue" | "yellow" | "red"
export type InsightStatus = "Acknowledged" | "Under Review" | "Action Required" | "Escalated"

export interface FedReserveDataPoint {
  time: string
  actual: number
  forecast: number
}

export interface FedReserveData {
  currentBalance: number
  changeFromOpen: number
  trend: FedReserveDataPoint[]
}

export interface CashBreakdown {
  label: string
  value: number
}

export interface ConsolidatedCashData {
  total: number
  changePercent: number
  breakdown: CashBreakdown[]
}

export interface RegulatoryMetric {
  label: string
  value: string
  ok: boolean
}

export interface RegulatoryData {
  metrics: RegulatoryMetric[]
  lcrSurplus: number
  totalHQLA: number
}

export interface DepositDataPoint {
  week: string
  value: number
}

export interface CoreDepositsData {
  total: number
  changePercent: number
  trend: DepositDataPoint[]
}

export interface AlertItem {
  label: string
  severity: AlertSeverity
  detail: string
  value: string
}

export interface AlertsData {
  alerts: AlertItem[]
  criticalCount: number
  warningCount: number
  infoCount: number
}

export interface InsightItem {
  id: string
  badge: string
  severity: InsightSeverity
  text: string
  portfolio: string
  assignees: string[]
  status: InsightStatus
}

export interface InsightsData {
  items: InsightItem[]
  countByStatus: {
    escalated: number
    actionRequired: number
    underReview: number
    acknowledged: number
  }
}

export interface DashboardData {
  fedReserve: FedReserveData
  consolidatedCash: ConsolidatedCashData
  regulatory: RegulatoryData
  coreDeposits: CoreDepositsData
  alerts: AlertsData
  insights: InsightsData
  lastUpdated: Date
}
