import { useState } from 'react'
import { useAppState } from '@/context/AppStateContext'
import LeftSidebar from '@/components/layout/LeftSidebar'
import Header from '@/components/layout/Header'
import ErrorBoundary from '@/components/shared/ErrorBoundary'
import ChatSidebar from '@/components/shared/ChatSidebar'
import DashboardPanel from '@/components/panels/DashboardPanel'
import CovenantsPanel from '@/components/panels/CovenantsPanel'
import CreditRiskPanel from '@/components/panels/CreditRiskPanel'
import QuantPanel from '@/components/panels/QuantPanel'
import DocumentViewerPanel from '@/components/panels/DocumentViewerPanel'
import AgentPanel from '@/components/panels/AgentPanel'
import SupervisorPanel from '@/components/panels/SupervisorPanel'
import PlatformPanel from '@/components/panels/PlatformPanel'
import PositionIntelligencePanel from '@/components/panels/PositionIntelligencePanel'
import type { ViewId } from '@/types'

const PAGE_CONTEXT: Record<ViewId, string> = {
  dashboard: 'Portfolio Analytics — KPI scorecard, risk scores, fund performance, and commentary for all portfolio companies',
  covenants: 'Covenant Modeling — covenant compliance status, headroom analysis, tested vs. required values across portfolio companies',
  'credit-risk': 'Systematic Credit Risk — ML-based credit risk predictions, early warning scores, and risk factor analysis',
  quant: 'Factor Attribution — quantitative risk analytics, performance attribution, EBITDA stress testing, and concentration analysis',
  positions: 'Pricing Feed — cross-source pricing data from Charles River, Bloomberg, GoldenSource, Addepar with data quality scoring and pricing anomaly detection',
  documents: 'Document Intelligence — quarterly package viewer for financial statements, compliance certificates, and management letters',
  agent: 'AI Agent Chat — direct conversation with the Ironshore Portfolio Supervisor agent',
  supervisor: 'Agent Orchestration — architecture view of the multi-agent supervisor system',
  platform: 'Platform & Federation — R-to-Python migration hub, Lakehouse Federation with legacy SQL Server data warehouse',
}

function ActivePanel() {
  const { activeView } = useAppState()
  switch (activeView) {
    case 'dashboard':
      return <DashboardPanel />
    case 'covenants':
      return <CovenantsPanel />
    case 'credit-risk':
      return <CreditRiskPanel />
    case 'quant':
      return <QuantPanel />
    case 'positions':
      return <PositionIntelligencePanel />
    case 'documents':
      return <DocumentViewerPanel />
    case 'agent':
      return <AgentPanel />
    case 'supervisor':
      return <SupervisorPanel />
    case 'platform':
      return <PlatformPanel />
    default:
      return <DashboardPanel />
  }
}

export default function App() {
  const { activeView } = useAppState()
  const [chatOpen, setChatOpen] = useState(false)

  return (
    <ErrorBoundary>
      <div className="flex min-h-screen h-screen overflow-hidden bg-surface-0 text-slate-100">
        <LeftSidebar />
        <div className="flex flex-1 flex-col overflow-hidden bg-surface-0">
          <Header chatOpen={chatOpen} onToggleChat={() => setChatOpen(!chatOpen)} isAgentView={activeView === 'agent'} />
          <main className="flex-1 overflow-y-auto bg-surface-0 p-6">
            <ErrorBoundary>
              <ActivePanel />
            </ErrorBoundary>
          </main>
        </div>
        <ChatSidebar isOpen={chatOpen} onClose={() => setChatOpen(false)} pageContext={PAGE_CONTEXT[activeView] || PAGE_CONTEXT.dashboard} />
      </div>
    </ErrorBoundary>
  )
}
