const fs = require('fs');
const file = './App/client/src/components/panels/CovenantsPanel.tsx';
let content = fs.readFileSync(file, 'utf8');

const drawerStart = content.indexOf('function CompanyDrawer({');
const drawerEnd = content.indexOf('/* ── Main Panel ────────────────────────────────────────────────────── */');

const newDrawer = `function CompanyDrawer({
  companyId,
  companyName,
  quarter,
  covenants,
  commentary,
  onClose,
  onViewSource,
}: {
  companyId: string
  companyName: string
  quarter: string
  covenants: CovenantRow[]
  commentary: Commentary[]
  onClose: () => void
  onViewSource: (fileName: string, quarter: string) => void
}) {
  const { data: history } = useCovenantHistory(companyId)
  const companyCovs = covenants.filter((c) => c.company_id === companyId)
  const companyCommentary = commentary.filter((c) => c.company_id === companyId)

  const COVENANT_COLORS = ['#CE0E2D', '#366A91', '#98BCD6', '#4F4C4C', '#5a9dc3']

  const SENTIMENT_STYLE: Record<string, { text: string; bg: string }> = {
    Positive: { text: 'text-emerald-400', bg: 'bg-emerald-400/10' },
    Neutral: { text: 'text-slate-400', bg: 'bg-slate-400/10' },
    Negative: { text: 'text-amber-400', bg: 'bg-amber-400/10' },
    Concerning: { text: 'text-red-400', bg: 'bg-red-400/10' },
  }

  // Build history chart data
  const historyByQuarter = (() => {
    if (!history?.length) return { data: [], types: [] as string[] }
    const types = [...new Set(history.map((h) => h.covenant_name))]
    const quarters = [...new Set(history.map((h) => h.quarter))].sort()
    const data = quarters.map((q) => {
      const row: Record<string, any> = { quarter: q }
      for (const t of types) {
        const match = history.find((h) => h.quarter === q && h.covenant_name === t)
        row[t] = match ? Number(match.headroom) : null
      }
      return row
    })
    return { data, types }
  })()

  // Collect unique source documents for this company
  const sourceDocs = [...new Map(
    companyCovs
      .filter((c) => c.source_document)
      .map((c) => [c.source_document!, c] as const)
  ).values()]

  return (
    <div className="w-full bg-black/20 animate-fade-in pb-4">
      <div className="grid grid-cols-1 gap-0 lg:grid-cols-12">
        {/* Left Col: Covenants */}
        <div className="lg:col-span-4 border-r border-white/5 p-5 space-y-4 max-h-[500px] overflow-y-auto">
          <div className="flex items-center justify-between">
            <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Current Quarter Covenants</p>
            <a href="https://fevm-ironshore-capital.cloud.databricks.com/explore/data/ironshore_capital_catalog/gold/covenant_compliance" target="_blank" rel="noreferrer" className="flex items-center gap-1.5 text-[10px] text-slate-400 hover:text-accent-400 transition-colors">
              <span className="font-mono">gold.covenant_compliance</span>
              <ExternalLink className="h-2.5 w-2.5" />
            </a>
          </div>
          {companyCovs.map((c, i) => {
            const s = statusStyle(c.status)
            const normHeadroom = parseNormalizedHeadroom(c.notes)
            return (
              <div key={i} className={\`rounded-lg border p-3 \${s.border} \${s.bg}\`}>
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-xs font-medium text-white">{c.covenant_name}</span>
                  <span className={\`text-[10px] font-medium px-1.5 py-0.5 rounded-full \${s.text} \${s.bg} \${s.border} border\`}>{c.status}</span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-[11px]">
                  <div>
                    <span className="text-slate-500">Threshold</span>
                    <p className="font-mono text-slate-300">{formatRatio(c.threshold)}</p>
                  </div>
                  <div>
                    <span className="text-slate-500">Actual</span>
                    <p className="font-mono text-slate-300">{formatRatio(c.actual_value)}</p>
                  </div>
                  <div>
                    <span className="text-slate-500">Headroom</span>
                    <p className={\`font-mono \${Number(c.headroom) < 0 ? 'text-red-400' : 'text-slate-300'}\`}>
                      {formatRatio(c.headroom)}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2 mt-2 flex-wrap">
                  {c.headroom_qoq != null && <QoQBadge value={c.headroom_qoq} />}
                  {c.cure_right_available && (
                    <span className="inline-flex items-center gap-0.5 rounded-full bg-cyan-400/10 px-1.5 py-0.5 text-[9px] font-medium text-cyan-400">
                      <ShieldCheck className="h-2.5 w-2.5" />
                      {c.cure_right_reference || 'Cure Right'}
                    </span>
                  )}
                  {normHeadroom != null && (
                    <span className="text-[10px] text-cyan-400 font-medium" title={c.notes ?? ''}>
                      Adj: {normHeadroom.toFixed(2)}x
                    </span>
                  )}
                </div>
                {c.notes && (
                  <div className="mt-2 flex items-start gap-1.5 rounded bg-white/[0.03] px-2 py-1.5">
                    <AlertTriangle className="h-3 w-3 text-amber-400 mt-0.5 shrink-0" />
                    <p className="text-[10px] text-slate-400 leading-relaxed">{c.notes}</p>
                  </div>
                )}
              </div>
            )
          })}
        </div>

        {/* Middle Col: Commentary & Docs */}
        <div className="lg:col-span-3 border-r border-white/5 p-5 space-y-4 max-h-[500px] overflow-y-auto">
          {/* Management Commentary */}
          {companyCommentary.length > 0 && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  <MessageSquareText className="h-3.5 w-3.5 text-amber-400" />
                  <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Management Commentary</p>
                </div>
                <a href="https://fevm-ironshore-capital.cloud.databricks.com/pipelines/cd734866-0e99-4bdc-94be-781c4fcf5c28" target="_blank" rel="noreferrer" className="flex items-center gap-1.5 text-[10px] text-accent-400 bg-accent-400/10 px-2 py-0.5 rounded-full border border-accent-400/20 hover:bg-accent-400/20 transition-colors" title="Generated by ai_gen() pipeline">
                  <span className="font-mono">ai_gen()</span>
                  <ExternalLink className="h-2.5 w-2.5" />
                </a>
              </div>
              <div className="space-y-2.5">
                {companyCommentary.map((c, i) => {
                  const ss = SENTIMENT_STYLE[c.sentiment] ?? SENTIMENT_STYLE['Neutral']
                  return (
                    <div key={i} className="rounded-lg border border-white/5 bg-white/[0.02] p-3">
                      <div className="flex items-center justify-between mb-1.5">
                        <span className="text-xs font-medium text-slate-300">{c.theme}</span>
                        <span className={\`inline-block rounded-full px-1.5 py-0.5 text-[9px] font-medium \${ss.text} \${ss.bg}\`}>
                          {c.sentiment}
                        </span>
                      </div>
                      <p className="text-[10px] text-slate-400 leading-relaxed">{c.summary}</p>
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* Source Documents */}
          {sourceDocs.length > 0 && (
            <div className="space-y-3 pt-2">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  <FileText className="h-3.5 w-3.5 text-slate-400" />
                  <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Source Documents</p>
                </div>
                <a href="https://fevm-ironshore-capital.cloud.databricks.com/explore/data/volumes/ironshore_capital_catalog/document_intelligence/quarterly_packages" target="_blank" rel="noreferrer" className="flex items-center gap-1.5 text-[10px] text-slate-400 hover:text-accent-400 transition-colors" title="View documents in Unity Catalog Volume">
                  <span className="font-mono">UC Volumes</span>
                  <ExternalLink className="h-2.5 w-2.5" />
                </a>
              </div>
              <div className="space-y-2">
                {sourceDocs.map((c, i) => (
                  <button
                    key={i}
                    onClick={() => onViewSource(c.source_document!, c.quarter)}
                    className="w-full text-left rounded-lg border border-white/5 bg-white/[0.02] p-3 hover:border-accent-400/30 hover:bg-accent-400/[0.04] transition-colors group"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2 min-w-0">
                        <FileText className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        <span className="text-xs text-slate-300 truncate">
                          {c.source_document!.replace(/\\.pdf$/i, '')}
                        </span>
                      </div>
                      <div className="flex items-center gap-1 text-[10px] text-slate-500 group-hover:text-accent-400 shrink-0 ml-2">
                        <span>View Source</span>
                        <ExternalLink className="h-3 w-3" />
                      </div>
                    </div>
                    {c.extraction_confidence != null && (
                      <div className="mt-1.5 flex items-center gap-1.5 pl-5">
                        <div className="h-1 flex-1 rounded-full bg-white/5 overflow-hidden">
                          <div
                            className={\`h-full rounded-full \${Number(c.extraction_confidence) >= 0.95 ? 'bg-emerald-400' : Number(c.extraction_confidence) >= 0.85 ? 'bg-slate-400' : 'bg-amber-400'}\`}
                            style={{ width: \`\${Number(c.extraction_confidence) * 100}%\` }}
                          />
                        </div>
                        <span className="text-[9px] font-mono text-slate-500">
                          {(Number(c.extraction_confidence) * 100).toFixed(0)}% conf
                        </span>
                      </div>
                    )}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Col: History chart */}
        <div className="lg:col-span-5 p-5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400 mb-3">Headroom Trend (All Quarters)</p>
          {historyByQuarter.data.length > 0 ? (
            <ResponsiveContainer width="100%" height={Math.max(280, companyCovs.length * 80)}>
              <LineChart data={historyByQuarter.data} margin={{ left: -10, right: 20, top: 5, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                <XAxis dataKey="quarter" tick={{ fontSize: 10 }} />
                <YAxis tickFormatter={(v) => formatRatio(v)} tick={{ fontSize: 10 }} />
                <ReferenceLine y={0} stroke="rgba(239,68,68,0.4)" strokeDasharray="4 4" label={{ value: 'Breach', position: 'right', fontSize: 9, fill: '#ef4444' }} />
                <Tooltip formatter={(v) => formatRatio(Number(v))} />
                <Legend wrapperStyle={{ fontSize: 10 }} />
                {historyByQuarter.types.map((t, i) => (
                  <Line
                    key={t}
                    type="monotone"
                    dataKey={t}
                    stroke={COVENANT_COLORS[i % COVENANT_COLORS.length]}
                    strokeWidth={2}
                    dot={{ r: 3 }}
                    activeDot={{ r: 5 }}
                    connectNulls
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex h-48 items-center justify-center">
              <div className="h-6 w-6 animate-spin rounded-full border-2 border-accent-400/20 border-t-accent-400/60" />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
`;

content = content.substring(0, drawerStart) + newDrawer + content.substring(drawerEnd);
fs.writeFileSync(file, content);
