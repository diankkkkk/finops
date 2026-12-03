import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { FundProvider } from '@/context/FundContext'
import LayoutWrapper from '@/components/layout/LayoutWrapper'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import Overview from '@/pages/Overview'
import FactorRisk from '@/pages/FactorRisk'
import Attribution from '@/pages/Attribution'
import Positions from '@/pages/Positions'
import Trades from '@/pages/Trades'
import StressTests from '@/pages/StressTests'
import RiskAlerts from '@/pages/RiskAlerts'
import NewsSentiment from '@/pages/NewsSentiment'
import Limits from '@/pages/Limits'
import Backtesting from '@/pages/Backtesting'
import CIOView from '@/pages/CIOView'
import WhatIf from '@/pages/WhatIf'
import Liquidity from '@/pages/Liquidity'
import IRRBB from '@/pages/IRRBB'
import Regulatory from '@/pages/Regulatory'
import OpRisk from '@/pages/OpRisk'
import Capital from '@/pages/Capital'
import CCAR from '@/pages/CCAR'
import CRO from '@/pages/CRO'
import DemoButton from '@/components/demo/DemoButton'

export default function App() {
  return (
    <BrowserRouter>
      <FundProvider>
        <LayoutWrapper>
          <ErrorBoundary>
            <Routes>
              <Route path="/" element={<Overview />} />
              <Route path="/factor-risk" element={<FactorRisk />} />
              <Route path="/attribution" element={<Attribution />} />
              <Route path="/positions" element={<Positions />} />
              <Route path="/trades" element={<Trades />} />
              <Route path="/stress-tests" element={<StressTests />} />
              <Route path="/risk-alerts" element={<RiskAlerts />} />
              <Route path="/news" element={<NewsSentiment />} />
              <Route path="/limits" element={<Limits />} />
              <Route path="/backtesting" element={<Backtesting />} />
              <Route path="/cio" element={<CIOView />} />
              <Route path="/whatif" element={<WhatIf />} />
              <Route path="/liquidity" element={<Liquidity />} />
              <Route path="/irrbb" element={<IRRBB />} />
              <Route path="/regulatory" element={<Regulatory />} />
              <Route path="/op-risk" element={<OpRisk />} />
              <Route path="/capital" element={<Capital />} />
              <Route path="/ccar" element={<CCAR />} />
              <Route path="/cro" element={<CRO />} />
            </Routes>
          </ErrorBoundary>
          <DemoButton />
        </LayoutWrapper>
      </FundProvider>
    </BrowserRouter>
  )
}
