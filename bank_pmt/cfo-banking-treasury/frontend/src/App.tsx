import { useState } from "react"
import { Sidebar, type SidebarPage } from "./components/dashboard/Sidebar"
import { Header } from "./components/dashboard/Header"
import { PanelSkeleton } from "./components/dashboard/Skeletons"
import { useDashboardData } from "./hooks/use-dashboard-data"
import { CommandCenter } from "./components/hub/CommandCenter"
import { TabALM } from "./components/hub/TabALM"
import { TabLiquidity } from "./components/hub/TabLiquidity"
import { TabCapital } from "./components/hub/TabCapital"
import { TabALCO } from "./components/hub/TabALCO"
import { TabArchitecture } from "./components/hub/TabArchitecture"

const pageMeta: Record<SidebarPage, { title: string; subtitle: string }> = {
  command: { title: "Treasury Command Center", subtitle: "One governed view — liquidity, ALM, capital & real-time settlement" },
  alm: { title: "Asset-Liability Management", subtitle: "Interest-rate risk, NII/NIM, repricing & hedges" },
  liquidity: { title: "Liquidity, Funding & FedNow", subtitle: "LCR / NSFR, deposit stability, stress & HQLA — plus the real-time FedNow control tower" },
  capital: { title: "Capital Management", subtitle: "CET1, RWA & nine-quarter CCAR scenario planning" },
  alco: { title: "ALCO / Risk & Governance", subtitle: "Limit utilization, decisions & the AI pre-read" },
  architecture: { title: "Platform & Architecture", subtitle: "Source → Lakeflow medallion → computed Gold → AI/Genie → app" },
}

export default function App() {
  const [activePage, setActivePage] = useState<SidebarPage>("command")
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const { data, raw, isLoading, isValidating, refresh } = useDashboardData("today")

  const { title, subtitle } = pageMeta[activePage]
  const r = raw as Record<string, unknown> | undefined

  const handleNavigate = (page: SidebarPage) => {
    setActivePage(page)
    setSidebarOpen(false)
  }

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar
        activePage={activePage}
        onNavigate={handleNavigate}
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <Header
          title={title}
          subtitle={subtitle}
          lastUpdated={data?.lastUpdated}
          isRefreshing={isValidating}
          onRefresh={() => refresh()}
          onMenuClick={() => setSidebarOpen(true)}
        />

        <main className="flex-1 px-4 md:px-8 py-4 md:py-6 overflow-y-auto">
          {activePage === "architecture" ? (
            <TabArchitecture />
          ) : isLoading || !r ? (
            <PanelSkeleton />
          ) : (
            <>
              {activePage === "command" && (
                <CommandCenter
                  command={r.command as Parameters<typeof CommandCenter>[0]["command"]}
                  alerts={r.alerts as Parameters<typeof CommandCenter>[0]["alerts"]}
                />
              )}
              {activePage === "alm" && <TabALM alm={r.alm as Parameters<typeof TabALM>[0]["alm"]} />}
              {activePage === "liquidity" && (
                <TabLiquidity
                  liquidity={r.liquidity as Parameters<typeof TabLiquidity>[0]["liquidity"]}
                  fednow={r.fednow as Parameters<typeof TabLiquidity>[0]["fednow"]}
                />
              )}
              {activePage === "capital" && <TabCapital capital={r.capital as Parameters<typeof TabCapital>[0]["capital"]} />}
              {activePage === "alco" && <TabALCO alco={r.alco as Parameters<typeof TabALCO>[0]["alco"]} full={r as Record<string, unknown>} />}
            </>
          )}
        </main>
      </div>
    </div>
  )
}
