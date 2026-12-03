// Dev-only validation page for the charts/ module (Master Plan 3.0 · V0).
// Not linked in nav; reachable at /dev/charts. Lets us confirm the recharts +
// ChartContainer pattern (theming, event markers, threshold bands) renders.
import { Card, CardContent, CardHeader, CardTitle } from '@databricks/appkit-ui/react';
import { TimeSeries, ScatterPlot, DivergingBars, Waterfall, BA_EVENTS, fmtBps, fmtNum, toMs } from '../../charts';
import { AgentRun } from '../../components/AgentRun';

// Sample BA OAS path (monthly) rising into the credit events.
const OAS_DATA = (() => {
  const start = toMs('2023-01-01');
  const month = 1000 * 60 * 60 * 24 * 30.4;
  const pts: { t: number; ba: number; sector: number }[] = [];
  for (let i = 0; i < 42; i++) {
    const t = start + i * month;
    // baseline drift + event bumps
    let ba = 150 + i * 2.2;
    if (i >= 12 && i <= 16) ba += 42 * Math.exp(-Math.pow((i - 13) / 1.5, 2)); // door-plug 2024Q1
    if (i >= 32) ba += 110 / (1 + Math.exp(-(i - 35) / 1.2)); // fallen-angel ramp
    pts.push({ t, ba: Math.round(ba), sector: 120 + i * 0.6 });
  }
  return pts;
})();

export function ChartsDemo() {
  return (
    <div className="mx-auto max-w-[1100px] space-y-6 px-8 py-8">
      <h1 className="text-2xl font-semibold text-foreground">charts/ module — dev validation</h1>
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">TimeSeries — Boeing OAS vs sector, with event markers</CardTitle>
        </CardHeader>
        <CardContent>
          <TimeSeries
            data={OAS_DATA}
            series={[
              { key: 'ba', label: 'Boeing OAS (bps)' },
              { key: 'sector', label: 'Sector median', dashed: true },
            ]}
            markers={BA_EVENTS}
            yFmt={fmtBps}
          />
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader className="pb-3"><CardTitle className="text-base">ScatterPlot — Sharpe vs turnover frontier</CardTitle></CardHeader>
          <CardContent>
            <ScatterPlot
              data={[
                { x: 8, y: 0.62 }, { x: 11, y: 0.67 }, { x: 14, y: 0.74 }, { x: 18, y: 0.71 },
                { x: 12.4, y: 1.104, label: 'Recommended', highlight: true },
                { x: 6, y: 0.55 }, { x: 9, y: 0.7 }, { x: 16, y: 0.8 },
              ]}
              xLabel="Turnover %" yLabel="Sharpe"
              xFmt={(v) => `${v}%`} yFmt={fmtNum}
              constraint={{ axis: 'x', value: 15, label: '15% cap' }}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-3"><CardTitle className="text-base">DivergingBars — active weights</CardTitle></CardHeader>
          <CardContent>
            <DivergingBars
              data={[
                { label: 'IG Financials', value: 1.2 }, { label: 'Agency MBS', value: 0.9 },
                { label: 'Boeing', value: -1.18, flagged: true }, { label: 'Energy', value: -0.6 },
              ]}
              valueFmt={(v) => `${v > 0 ? '+' : ''}${v.toFixed(2)}%`}
            />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="pb-3"><CardTitle className="text-base">Waterfall — AltSig attribution (bps)</CardTitle></CardHeader>
        <CardContent>
          <Waterfall
            data={[
              { label: 'Covenant z', value: 36 }, { label: 'Mgmt tone', value: 20 },
              { label: 'OAS momentum', value: 16 }, { label: 'Cross-source', value: 8 },
            ]}
            valueFmt={fmtBps}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3"><CardTitle className="text-base">AgentRun — spin → structured output (cache-first)</CardTitle></CardHeader>
        <CardContent>
          <AgentRun task="demo" cacheKey="hello" label="Run the agent" />
        </CardContent>
      </Card>
    </div>
  );
}
