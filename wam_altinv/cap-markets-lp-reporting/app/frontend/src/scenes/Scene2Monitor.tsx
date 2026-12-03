import { useEffect, useState } from "react";
import { AlertTriangle, Eye, EyeOff, Info, Loader2, ChevronRight } from "lucide-react";
import { get, money, num, pct } from "../api";

/** SCENE 2 -- IR analyst workstation. The queue is the demo's entry point: the
 *  problem is caught BEFORE the report goes out, not after an LP calls. */
export default function Scene2Monitor({ hero, persona }: { hero: string; persona: string }) {
  const [kpis, setKpis] = useState<any>({});
  const [queue, setQueue] = useState<any[]>([]);
  const [findings, setFindings] = useState<any>({ findings: [], model: {} });
  const [sel, setSel] = useState<string>(hero);
  const [acct, setAcct] = useState<any>({ account: {}, performance: [] });
  const [loading, setLoading] = useState(false);
  const [masked, setMasked] = useState(true);

  useEffect(() => { get<any>("/api/kpis").then(setKpis); get<any>("/api/findings").then(setFindings); }, []);
  useEffect(() => { get<any>(`/api/queue?mask_pii=${masked}`).then((d) => setQueue(d.rows)); }, [masked]);
  useEffect(() => {
    if (!sel) return;
    setLoading(true);
    get<any>(`/api/account/${sel}`).then((d) => setAcct(d)).finally(() => setLoading(false));
  }, [sel]);

  const exceptions = queue.filter((r) => r.queue_status !== "clean");
  const finding = findings.findings?.find((f: any) => f.account_id === sel);
  const a = acct.account ?? {};

  return (
    <div className="space-y-6">
      {/* KPI row -- the sibling app's four-card pattern */}
      <div className="grid grid-cols-4 gap-4">
        <Kpi label="LP ACCOUNTS" value={kpis.lp_accounts ?? "—"} sub="12 funds · 10 investors" />
        <Kpi label="OPEN EXCEPTIONS" value={kpis.open_exceptions ?? "—"} sub="needs review" alert />
        <Kpi label="FEE AT RISK" value={money(kpis.fee_at_risk_usd)} sub="this quarter" alert />
        <Kpi label="REPORTS FINAL" value={kpis.reports_final ?? "—"} sub="approved & delivered" />
      </div>

      <div className="grid grid-cols-5 gap-6">
        {/* queue */}
        <div className="col-span-2 card">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <div>
              <div className="text-sm font-semibold text-navy">Exception queue</div>
              <div className="text-[11px] text-slate-500">{exceptions.length} of {queue.length} accounts flagged</div>
            </div>
            <button onClick={() => setMasked(!masked)}
              className="flex items-center gap-1.5 text-[11px] text-slate-600 hover:text-navy">
              {masked ? <EyeOff size={13} /> : <Eye size={13} />}
              {masked ? "PII masked" : "PII visible"}
            </button>
          </div>
          <div className="max-h-[460px] overflow-y-auto">
            {queue.map((r, i) => {
              const active = sel === r.account_id;
              return (
              <button key={r.account_id} data-tour={i === 0 ? "queue-row-0" : undefined}
                onClick={() => setSel(r.account_id)}
                aria-current={active}
                className={`w-full text-left px-4 py-2.5 border-b border-slate-100 border-l-4 transition-colors
                  ${active
                    ? "bg-lava/10 border-l-lava"
                    : "border-l-transparent hover:bg-slate-50 hover:border-l-slate-200"}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1 min-w-0">
                    {active && <ChevronRight size={13} className="text-lava shrink-0" />}
                    <span className={`text-[13px] truncate ${active ? "font-bold text-navy" : "font-medium text-slate-800"}`}>
                      {r.investor_name}
                    </span>
                    {active && loading && <Loader2 size={12} className="text-lava shrink-0 animate-spin" />}
                  </span>
                  <Status s={r.queue_status} />
                </div>
                <div className="mono text-[10px] text-slate-500 mt-0.5">
                  {r.account_id} · {r.fund_name?.slice(0, 26)}
                  {Number(r.fee_variance_usd) > 0 && (
                    <span className="text-lava font-semibold"> · {money(r.fee_variance_usd)}</span>
                  )}
                </div>
              </button>
              );
            })}
          </div>
        </div>

        {/* detail */}
        <div className="col-span-3 space-y-4">
          {finding && (
            <div className="card border-l-4 border-l-lava p-4">
              <div className="flex items-start gap-3">
                <AlertTriangle size={18} className="text-lava mt-0.5 shrink-0" />
                <div className="min-w-0">
                  <div className="text-sm font-semibold text-navy">
                    {finding.signal.replace(/_/g, " ")}
                    <span className={`pill ml-2 ${finding.severity === "high" ? "bg-red-100 text-red-700" : "bg-amber-100 text-amber-700"}`}>
                      {finding.severity}
                    </span>
                  </div>
                  <p className="text-[12px] text-slate-600 mt-1 leading-relaxed">{finding.explanation}</p>
                  {/* "show me your model" -- the PRD's explainability requirement */}
                  <div className="mono text-[10px] text-slate-400 mt-2">
                    {finding.model_name} v{finding.model_version} · threshold {num(finding.threshold)} ·
                    breach {num(finding.breach_magnitude)}
                  </div>
                </div>
              </div>
            </div>
          )}

          <div className="card p-4">
            <div className="text-sm font-semibold text-navy mb-3 flex items-center">
              Capital account · ILPA §3
              <span className="mono text-[10px] text-slate-400 ml-2">{sel}</span>
              {loading && <Loader2 size={13} className="text-lava ml-2 animate-spin" />}
            </div>
            <div className={`grid grid-cols-2 gap-x-8 gap-y-1.5 text-[12px] transition-opacity ${loading ? "opacity-40" : ""}`}>
              <Row k="Beginning NAV" v={money(a.beginning_nav_usd)} />
              <Row k="Commitment" v={money(a.commitment_usd)} />
              <Row k="Contributions (QTD)" v={money(a.contributions_usd)} />
              <Row k="Unfunded" v={money(a.ending_unfunded_usd)} />
              <Row k="Distributions (QTD)" v={money(a.distributions_usd)} />
              <Row k="Ownership" v={pct(a.ownership_pct, 4)} />
              <Row k="Management fee charged" v={money(a.mgmt_fee_usd, 2)} alert={Number(a.fee_variance_usd) > 0} />
              <Row k="Fee entitled (side letter)" v={money(a.mgmt_fee_entitled_usd, 2)} />
              <Row k="Expenses (internal)" v={money(a.partnership_expenses_internal_usd, 2)} />
              <Row k="Expenses (external)" v={money(a.partnership_expenses_external_usd, 2)} />
              <Row k="Carried interest accrued" v={money(a.carried_interest_accrued_usd)} />
              <Row k="Ending NAV" v={money(a.ending_nav_usd)} />
            </div>
            {Number(a.fee_variance_usd) > 0 && (
              <div className="mt-3 bg-red-50 border border-red-200 rounded px-3 py-2 text-[11px] text-red-800">
                Fee variance <strong>{money(a.fee_variance_usd, 2)}</strong> — charged rate exceeds the
                MFN-matched rate the side letter entitles this LP to (clause 3.2).
              </div>
            )}
          </div>

          <div className="card p-4">
            <div className="text-sm font-semibold text-navy mb-2 flex items-center">
              Performance · ILPA §9
              {loading && <Loader2 size={13} className="text-lava ml-2 animate-spin" />}
            </div>
            <table className={`w-full text-[12px] transition-opacity ${loading ? "opacity-40" : ""}`}>
              <thead className="text-slate-500 border-b border-slate-200">
                <tr><th className="text-left py-1 font-medium">Basis</th>
                  <th className="text-right font-medium">Contributed</th>
                  <th className="text-right font-medium">Distributed</th>
                  <th className="text-right font-medium">NAV</th>
                  <th className="text-right font-medium">Net IRR</th>
                  <th className="text-right font-medium">DPI</th>
                  <th className="text-right font-medium">TVPI</th></tr>
              </thead>
              <tbody>
                {acct.performance?.map((p: any) => (
                  <tr key={p.basis} className="border-b border-slate-100">
                    <td className="py-1.5 mono">{p.basis}</td>
                    <td className="text-right">{money(p.contributed_usd)}</td>
                    <td className="text-right">{money(p.distributed_usd)}</td>
                    <td className="text-right">{money(p.nav_usd)}</td>
                    <td className="text-right font-medium">{pct(p.net_irr_pct)}</td>
                    <td className="text-right">{num(p.dpi)}</td>
                    <td className="text-right">{num(p.tvpi)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex items-start gap-1.5 mt-2 text-[10px] text-slate-500">
              <Info size={11} className="mt-0.5 shrink-0" />
              IRR and the multiples are cumulative since-inception measures, so they are shown on the
              ITD row only. QTD and YTD carry the period's cash-flow movements.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

const Kpi = ({ label, value, sub, alert }: any) => (
  <div className="kpi">
    <div className="mono text-[9px] tracking-widest text-slate-400">{label}</div>
    <div className={`text-2xl font-bold mt-1 ${alert ? "text-lava" : "text-navy"}`}>{value}</div>
    <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>
  </div>
);
const Row = ({ k, v, alert }: any) => (
  <div className="flex justify-between border-b border-slate-100 py-0.5">
    <span className="text-slate-500">{k}</span>
    <span className={`mono ${alert ? "text-lava font-semibold" : "text-slate-800"}`}>{v}</span>
  </div>
);
const Status = ({ s }: { s: string }) =>
  s === "clean" ? <span className="pill bg-slate-100 text-slate-500">clean</span>
  : s === "exception_fee_variance" ? <span className="pill bg-red-100 text-red-700">exception</span>
  : <span className="pill bg-amber-100 text-amber-700">review</span>;
