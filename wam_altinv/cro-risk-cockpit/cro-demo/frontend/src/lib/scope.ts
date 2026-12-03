// Route → scope mapping. Drives header chip behavior and whether the fund
// selector is shown. Trading-book pages are fund-scoped; banking-book and
// regulatory/op pages are consolidated bank-level.

export type Scope = 'trading' | 'banking' | 'operational' | 'compliance' | 'executive'

export interface ScopeMeta {
  scope: Scope
  label: string                   // short label for the header chip
  description: string             // longer descriptor
  showFundSelector: boolean
  chipColor: 'red' | 'amber' | 'blue' | 'purple' | 'emerald'
}

const TRADING_PATHS = new Set([
  '/', '/factor-risk', '/attribution', '/positions', '/trades',
  '/stress-tests', '/whatif',
])

const BANKING_PATHS = new Set([
  '/liquidity', '/irrbb', '/regulatory',
])

const OPERATIONAL_PATHS = new Set([
  '/op-risk',
])

const CAPITAL_PATHS = new Set([
  '/capital', '/ccar',
])

const COMPLIANCE_PATHS = new Set([
  '/limits', '/backtesting', '/risk-alerts', '/news',
])

const EXECUTIVE_PATHS = new Set([
  '/cio', '/cro',
])

export function getRouteScope(pathname: string): ScopeMeta {
  if (BANKING_PATHS.has(pathname)) {
    return { scope: 'banking',     label: 'Bank Treasury · Consolidated',  description: 'Banking Book Risk',          showFundSelector: false, chipColor: 'amber' }
  }
  if (OPERATIONAL_PATHS.has(pathname)) {
    return { scope: 'operational', label: 'Enterprise · Operational',      description: 'Operational Risk',           showFundSelector: false, chipColor: 'purple' }
  }
  if (CAPITAL_PATHS.has(pathname)) {
    return { scope: 'banking',     label: 'Bank · Capital',                description: 'Capital Adequacy & CCAR',    showFundSelector: false, chipColor: 'purple' }
  }
  if (EXECUTIVE_PATHS.has(pathname)) {
    return { scope: 'executive',   label: 'Cross-Fund · Executive',        description: 'Investment Committee',       showFundSelector: false, chipColor: 'blue' }
  }
  if (COMPLIANCE_PATHS.has(pathname)) {
    return { scope: 'compliance',  label: 'Trading Book · Compliance',     description: 'Limits · Backtest · Alerts', showFundSelector: true,  chipColor: 'red' }
  }
  // Default: trading book
  return   { scope: 'trading',     label: 'Trading Book',                  description: 'Per-Fund Risk',              showFundSelector: true,  chipColor: 'red' }
}

export function chipClasses(color: ScopeMeta['chipColor']): string {
  switch (color) {
    case 'amber':   return 'bg-amber-500/10   text-amber-300   border-amber-500/40'
    case 'blue':    return 'bg-blue-500/10    text-blue-300    border-blue-500/40'
    case 'purple':  return 'bg-purple-500/10  text-purple-300  border-purple-500/40'
    case 'emerald': return 'bg-emerald-500/10 text-emerald-300 border-emerald-500/40'
    case 'red':
    default:        return 'bg-red-500/10     text-red-300     border-red-500/40'
  }
}
