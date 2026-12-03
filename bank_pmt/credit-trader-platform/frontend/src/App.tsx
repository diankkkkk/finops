import { useEffect, useMemo, useState } from "react";
import { api, Briefing, Citation, Persona, Rfq, Tile } from "./api";
import { Header } from "./components/Header";
import { MetricsTiles } from "./components/MetricsTiles";
import { AIInsightsPanel } from "./components/AIInsightsPanel";
import { ChartsRow } from "./components/Charts";
import { RfqGrid } from "./components/RfqGrid";
import { DetailDrawer } from "./components/DetailDrawer";
import { KpiDrilldownDrawer } from "./components/KpiDrilldownDrawer";
import { AlertsPanel } from "./components/AlertsPanel";

type TraceStep = { step: number; tool: string; args: any; summary: string };

export default function App() {
  const [persona, setPersona] = useState<Persona>("head_of_credit");
  const [tiles, setTiles] = useState<Tile[]>([]);
  const [briefing, setBriefing] = useState<Briefing | null>(null);
  const [citations, setCitations] = useState<Citation[]>([]);
  const [rfqs, setRfqs] = useState<Rfq[]>([]);
  const [count, setCount] = useState<number>(0);
  const [trace, setTrace] = useState<TraceStep[]>([]);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [refreshing, setRefreshing] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Rfq | null>(null);
  const [selectedKpi, setSelectedKpi] = useState<Tile | null>(null);

  useEffect(() => {
    let cancelled = false;
    setRefreshing(true);
    setError(null);
    Promise.all([
      api.metrics(persona),
      api.briefing(persona).catch(() => null),
      api.rfqs(200, persona),
      api.citations(),
      api.trace(),
    ])
      .then(([m, b, r, c, t]) => {
        if (cancelled) return;
        setTiles(m.tiles);
        setBriefing(b);
        setRfqs(r.rfqs);
        setCount(r.count);
        setCitations(c.citations);
        setTrace(t.trace as TraceStep[]);
      })
      .catch((e) => {
        if (!cancelled) setError(String(e));
      })
      .finally(() => {
        if (cancelled) return;
        setRefreshing(false);
        setHasLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, [persona]);

  const initialLoading = !hasLoaded;
  const showRefreshBar = refreshing && hasLoaded;

  const personaLabel = useMemo(
    () =>
      persona === "head_of_credit"
        ? "Head of Credit"
        : persona === "credit_trader"
        ? "Credit Trader"
        : "Credit Sales",
    [persona]
  );

  return (
    <div className="min-h-screen flex flex-col bg-terminal-bg text-gray-100">
      <Header persona={persona} onPersonaChange={setPersona} />

      <div
        aria-hidden={!showRefreshBar}
        className={`sticky top-[72px] z-20 h-0.5 overflow-hidden transition-opacity duration-200 ${
          showRefreshBar ? "opacity-100" : "opacity-0"
        }`}
      >
        <div className="h-full w-1/4 bg-accent-cyan/80 animate-progress-indeterminate" />
      </div>

      {error && (
        <div className="mx-6 mt-4 rounded border border-accent-loss/40 bg-accent-loss/10 px-4 py-2 text-sm text-accent-loss">
          ⚠ {error}
        </div>
      )}

      <main
        className={`flex-1 px-6 py-5 transition-opacity duration-300 ease-out ${
          showRefreshBar ? "opacity-60" : "opacity-100"
        }`}
        aria-busy={refreshing}
      >
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_380px] gap-5 items-stretch">
          <div className="flex flex-col gap-5 min-w-0">
            <div className="flex items-baseline justify-between">
              <span className="flex items-baseline gap-2">
                <span className="text-[11px] uppercase tracking-widest text-gray-500">
                  today's view
                </span>
                <span className="text-[10px] text-gray-500 italic normal-case">
                  click for more details
                </span>
              </span>
              <span className="text-[11px] uppercase tracking-widest text-gray-500">
                {count.toLocaleString()} RFQs
              </span>
            </div>

            <MetricsTiles
              tiles={tiles}
              loading={initialLoading}
              onTileClick={setSelectedKpi}
            />

            <ChartsRow persona={persona} />

            <section className="flex flex-col">
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-sm font-semibold text-gray-200">
                  Active RFQs
                </h3>
                <span className="text-[11px] text-gray-500">
                  click a row for trade detail
                </span>
              </div>
              <RfqGrid
                rows={rfqs}
                loading={initialLoading}
                selectedId={selected?.id ?? null}
                onSelect={setSelected}
              />
            </section>
          </div>

          <aside className="lg:sticky lg:top-[80px] lg:self-start lg:max-h-[calc(100vh-100px)] flex flex-col gap-4 overflow-y-auto">
            <AlertsPanel persona={persona} />
            <div className="flex-1 min-h-[480px] flex">
              <AIInsightsPanel
                briefing={briefing}
                citations={citations}
                loading={initialLoading}
                persona={persona}
              />
            </div>
          </aside>
        </div>
      </main>

      <footer className="border-t border-terminal-border px-6 py-3 flex flex-wrap gap-x-6 gap-y-1 text-[11px] text-gray-500 font-mono">
        <span>
          db <span className="text-gray-300">lakebase / credit_trader</span>
        </span>
        <span>
          instance <span className="text-gray-300">credit-trader-lb</span>
        </span>
        <span>
          workspace <span className="text-gray-300">field-eng-demo</span>
        </span>
      </footer>

      <DetailDrawer
        rfq={selected}
        trace={trace}
        onClose={() => setSelected(null)}
      />
      <KpiDrilldownDrawer
        tile={selectedKpi}
        persona={persona}
        onClose={() => setSelectedKpi(null)}
      />
    </div>
  );
}
