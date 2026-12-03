import type { SidebarPage } from "./Sidebar"
import { PanelCard, PanelCardTitle, DataRow } from "./panel-components"

type OpenGenie = (scriptId: string) => void

function PlaceholderHint() {
  return (
    <p className="text-xs text-muted-foreground mt-3 leading-relaxed">
      Preview layout — metrics are illustrative. Use the chat icon on each panel to open the assistant.
    </p>
  )
}

export function TabLcrDashboard({ onOpenGenie }: { onOpenGenie?: OpenGenie }) {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <PanelCard>
          <PanelCardTitle
            icon="L"
            iconColor="blue"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("lcr_ratio_walk") : undefined}
          >
            LCR Ratio Walk
          </PanelCardTitle>
          <DataRow label="Spot LCR" value="122.4%" />
          <DataRow label="Internal buffer" value="115.0%" />
          <DataRow label="HQLA numerator (L1)" value="$18.2B" />
          <PlaceholderHint />
        </PanelCard>
        <PanelCard>
          <PanelCardTitle
            icon="IO"
            iconColor="purple"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("lcr_inflow_outflow") : undefined}
          >
            Inflow / Outflow Buckets
          </PanelCardTitle>
          <DataRow label="30d net outflows (modeled)" value="$2.95B" />
          <DataRow label="Wholesale / list" value="62% of stress" />
          <DataRow label="Operational deposits" value="Stable" />
          <PlaceholderHint />
        </PanelCard>
        <PanelCard>
          <PanelCardTitle
            icon="FX"
            iconColor="gold"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("lcr_currency_mismatch") : undefined}
          >
            Currency Mismatch & Haircuts
          </PanelCardTitle>
          <DataRow label="Largest mismatch (EUR)" value="$420M" />
          <DataRow label="Policy headroom" value="Green" />
          <DataRow label="Entity concentration" value="Watch" />
          <PlaceholderHint />
        </PanelCard>
      </div>
    </div>
  )
}

export function TabScenarioAnalysis({ onOpenGenie }: { onOpenGenie?: OpenGenie }) {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <PanelCard>
          <PanelCardTitle
            icon="S1"
            iconColor="red"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("scen_severe_outflow") : undefined}
          >
            Severe Outflow
          </PanelCardTitle>
          <DataRow label="ILST min (stress)" value="Day 5" />
          <DataRow label="Lowest liquidity index" value="5.9" />
          <DataRow label="First gap vs policy" value="Day 4" />
          <PlaceholderHint />
        </PanelCard>
        <PanelCard>
          <PanelCardTitle
            icon="S2"
            iconColor="blue"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("scen_rates_contingent") : undefined}
          >
            Rates + Contingent Liquidity
          </PanelCardTitle>
          <DataRow label="Parallel +100 bps" value="Overlay on" />
          <DataRow label="Contingent draws (peak)" value="$1.1B" />
          <DataRow label="ILST @ day 7" value="−0.4d vs base" />
          <PlaceholderHint />
        </PanelCard>
        <PanelCard>
          <PanelCardTitle
            icon="S3"
            iconColor="purple"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("scen_idiosyncratic_credit") : undefined}
          >
            Idiosyncratic Credit
          </PanelCardTitle>
          <DataRow label="Repo margin peak" value="T+2" />
          <DataRow label="Largest single call" value="$62M" />
          <DataRow label="HQLA mark impact" value="Low" />
          <PlaceholderHint />
        </PanelCard>
      </div>
    </div>
  )
}

export function TabIntradayLiquidity({ onOpenGenie }: { onOpenGenie?: OpenGenie }) {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <PanelCard>
          <PanelCardTitle
            icon="G"
            iconColor="green"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("intra_grid_net") : undefined}
          >
            Grid Net Position
          </PanelCardTitle>
          <DataRow label="Fed net" value="+$240M" />
          <DataRow label="CHIPS net" value="−$18M" />
          <DataRow label="Aggregate" value="+$210M" />
          <PlaceholderHint />
        </PanelCard>
        <PanelCard>
          <PanelCardTitle
            icon="PW"
            iconColor="gold"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("intra_payment_windows") : undefined}
          >
            Critical Payment Windows
          </PanelCardTitle>
          <DataRow label="Tightest window" value="14:00–15:30 ET" />
          <DataRow label="Min daylight cushion" value="$55M" />
          <DataRow label="Next batch risk" value="ACH returns" />
          <PlaceholderHint />
        </PanelCard>
        <PanelCard>
          <PanelCardTitle
            icon="FW"
            iconColor="red"
            onOpenGenie={onOpenGenie ? () => onOpenGenie("intra_fed_wire_cluster") : undefined}
          >
            FedWire Cluster Risk
          </PanelCardTitle>
          <DataRow label="Clients in band" value="3" />
          <DataRow label="Indicative cluster" value="$480M / 20m" />
          <DataRow label="Mitigation" value="Stagger + RM" />
          <PlaceholderHint />
        </PanelCard>
      </div>
    </div>
  )
}

/** Single lazy boundary for LCR / Scenarios / Intraday placeholder tabs */
export default function LiquidityPlaceholderTab({
  page,
  onOpenGenie,
}: {
  page: Extract<SidebarPage, "lcr" | "scenarios" | "intraday">
  onOpenGenie?: OpenGenie
}) {
  if (page === "lcr") return <TabLcrDashboard onOpenGenie={onOpenGenie} />
  if (page === "scenarios") return <TabScenarioAnalysis onOpenGenie={onOpenGenie} />
  return <TabIntradayLiquidity onOpenGenie={onOpenGenie} />
}
