const fs = require('fs');
const file = './src/components/panels/CovenantsPanel.tsx';
let content = fs.readFileSync(file, 'utf8');

// 1. Change CompanyDrawer to be a fixed modal popout
const oldDrawerStart = content.indexOf('return (\n    <div className="w-full bg-black/20 animate-fade-in pb-4">');
const oldDrawerEndStr = '  )\n}\n\n/* ── Main Panel ────────────────────────────────────────────────────── */';
const oldDrawerEnd = content.indexOf(oldDrawerEndStr);
const oldDrawerContent = content.substring(oldDrawerStart, oldDrawerEnd);

const newDrawerContent = `return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/60 backdrop-blur-sm animate-fade-in p-4 sm:p-6">
      <div className="glass-card w-full max-w-7xl max-h-[90vh] overflow-hidden flex flex-col relative shadow-2xl border border-white/20">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-white/10 px-6 py-4 bg-surface-1/50">
          <div className="flex items-center gap-3">
            <h3 className="text-lg font-semibold text-white">{companyName}</h3>
            <span className="px-2 py-0.5 rounded-md bg-white/5 text-xs text-slate-400 border border-white/10">{companyId}</span>
            <span className="text-xs text-slate-500">• {quarter}</span>
          </div>
          <button onClick={onClose} className="rounded-full p-1.5 hover:bg-white/10 text-slate-400 hover:text-white transition-colors">
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Content */}
        <div className="overflow-y-auto flex-1">
          <div className="grid grid-cols-1 gap-0 lg:grid-cols-12 min-h-full">
            {/* Left Col: Covenants */}
            <div className="lg:col-span-4 border-r border-white/5 p-6 space-y-5">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Current Quarter Covenants</p>
                <a href="https://fevm-ironshore-capital.cloud.databricks.com/explore/data/ironshore_capital_catalog/gold/covenant_compliance" target="_blank" rel="noreferrer" className="flex items-center gap-1.5 text-[10px] text-slate-400 hover:text-accent-400 transition-colors">
                  <span className="font-mono">gold.covenant_compliance</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
              {companyCovs.map((c, i) => {
                const s = statusStyle(c.status)
                const normHeadroom = parseNormalizedHeadroom(c.notes)
                return (
                  <div key={i} className={\`rounded-xl border p-4 \${s.border} \${s.bg}\`}>
                    <div className="flex items-center justify-between mb-3">
                      <span className="text-sm font-medium text-white">{c.covenant_name}</span>
                      <span className={\`text-xs font-medium px-2 py-0.5 rounded-full \${s.text} \${s.bg} \${s.border} border\`}>{c.status}</span>
                    </div>
                    <div className="grid grid-cols-3 gap-4 text-xs">
                      <div>
                        <span className="text-slate-500 block mb-1">Threshold</span>
                        <p className="font-mono text-slate-300">{formatRatio(c.threshold)}</p>
                      </div>
                      <div>
                        <span className="text-slate-500 block mb-1">Actual</span>
                        <p className="font-mono text-slate-300">{formatRatio(c.actual_value)}</p>
                      </div>
                      <div>
                        <span className="text-slate-500 block mb-1">Headroom</span>
                        <p className={\`font-mono \${Number(c.headroom) < 0 ? 'text-red-400 font-medium' : 'text-slate-300'}\`}>
                          {formatRatio(c.headroom)}
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 mt-3 flex-wrap">
                      {c.headroom_qoq != null && <QoQBadge value={c.headroom_qoq} />}
                      {c.cure_right_available && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-cyan-400/10 px-2 py-0.5 text-[10px] font-medium text-cyan-400 border border-cyan-400/20">
                          <ShieldCheck className="h-3 w-3" />
                          {c.cure_right_reference || 'Cure Right'}
                        </span>
                      )}
                      {normHeadroom != null && (
                        <span className="text-xs text-cyan-400 font-medium bg-cyan-400/10 px-2 py-0.5 rounded border border-cyan-400/20" title={c.notes ?? ''}>
                          Adj: {normHeadroom.toFixed(2)}x
                        </span>
                      )}
                    </div>
                    {c.notes && (
                      <div className="mt-3 flex items-start gap-2 rounded-lg bg-white/[0.03] px-3 py-2 border border-white/5">
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-400 mt-0.5 shrink-0" />
                        <p className="text-xs text-slate-400 leading-relaxed">{c.notes}</p>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>

            {/* Middle Col: Commentary & Docs */}
            <div className="lg:col-span-3 border-r border-white/5 p-6 space-y-6">
              {/* Management Commentary */}
              {companyCommentary.length > 0 && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <MessageSquareText className="h-4 w-4 text-amber-400" />
                      <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Management Commentary</p>
                    </div>
                    <a href="https://fevm-ironshore-capital.cloud.databricks.com/pipelines/cd734866-0e99-4bdc-94be-781c4fcf5c28" target="_blank" rel="noreferrer" className="flex items-center gap-1.5 text-[10px] text-accent-400 bg-accent-400/10 px-2 py-0.5 rounded-full border border-accent-400/20 hover:bg-accent-400/20 transition-colors" title="Generated by ai_gen() pipeline">
                      <span className="font-mono">ai_gen()</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                  <div className="space-y-3">
                    {companyCommentary.map((c, i) => {
                      const ss = SENTIMENT_STYLE[c.sentiment] ?? SENTIMENT_STYLE['Neutral']
                      return (
                        <div key={i} className="rounded-xl border border-white/5 bg-white/[0.02] p-4">
                          <div className="flex items-center justify-between mb-2">
                            <span className="text-sm font-medium text-slate-200">{c.theme}</span>
                            <span className={\`inline-block rounded-full px-2 py-0.5 text-[10px] font-medium \${ss.text} \${ss.bg}\`}>
                              {c.sentiment}
                            </span>
                          </div>
                          <p className="text-xs text-slate-400 leading-relaxed">{c.summary}</p>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}

              {/* Source Documents */}
              {sourceDocs.length > 0 && (
                <div className="space-y-4 pt-2">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <FileText className="h-4 w-4 text-slate-400" />
                      <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Source Documents</p>
                    </div>
                    <a href="https://fevm-ironshore-capital.cloud.databricks.com/explore/data/volumes/ironshore_capital_catalog/document_intelligence/quarterly_packages" target="_blank" rel="noreferrer" className="flex items-center gap-1.5 text-[10px] text-slate-400 hover:text-accent-400 transition-colors" title="View documents in Unity Catalog Volume">
                      <span className="font-mono">UC Volumes</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                  <div className="space-y-2.5">
                    {sourceDocs.map((c, i) => (
                      <button
                        key={i}
                        onClick={() => { onClose(); onViewSource(c.source_document!, c.quarter); }}
                        className="w-full text-left rounded-xl border border-white/5 bg-white/[0.02] p-4 hover:border-accent-400/30 hover:bg-accent-400/[0.04] transition-colors group"
                      >
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2 min-w-0">
                            <FileText className="h-4 w-4 text-slate-400 shrink-0 group-hover:text-accent-400 transition-colors" />
                            <span className="text-sm text-slate-300 truncate group-hover:text-white transition-colors">
                              {c.source_document!.replace(/\\.pdf$/i, '')}
                            </span>
                          </div>
                          <div className="flex items-center gap-1.5 text-xs text-slate-500 group-hover:text-accent-400 shrink-0 ml-2 transition-colors">
                            <span>View Source</span>
                            <ExternalLink className="h-3.5 w-3.5" />
                          </div>
                        </div>
                        {c.extraction_confidence != null && (
                          <div className="mt-2.5 flex items-center gap-2 pl-6">
                            <div className="h-1.5 flex-1 rounded-full bg-white/5 overflow-hidden">
                              <div
                                className={\`h-full rounded-full \${Number(c.extraction_confidence) >= 0.95 ? 'bg-emerald-400' : Number(c.extraction_confidence) >= 0.85 ? 'bg-slate-400' : 'bg-amber-400'}\`}
                                style={{ width: \`\${Number(c.extraction_confidence) * 100}%\` }}
                              />
                            </div>
                            <span className="text-[10px] font-mono text-slate-500">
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
            <div className="lg:col-span-5 p-6 flex flex-col">
              <p className="text-xs font-medium uppercase tracking-wider text-slate-400 mb-4">Headroom Trend (All Quarters)</p>
              {historyByQuarter.data.length > 0 ? (
                <div className="flex-1 min-h-[350px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={historyByQuarter.data} margin={{ left: -10, right: 20, top: 5, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                      <XAxis dataKey="quarter" tick={{ fontSize: 11, fill: '#94a3b8' }} tickMargin={10} />
                      <YAxis tickFormatter={(v) => formatRatio(v)} tick={{ fontSize: 11, fill: '#94a3b8' }} tickMargin={10} />
                      <ReferenceLine y={0} stroke="rgba(239,68,68,0.5)" strokeDasharray="4 4" strokeWidth={2} label={{ value: 'Breach Limit', position: 'insideBottomRight', fontSize: 10, fill: '#ef4444', offset: 10 }} />
                      <Tooltip 
                        formatter={(v) => formatRatio(Number(v))} 
                        contentStyle={{ backgroundColor: 'rgba(15, 23, 42, 0.9)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '8px' }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11, paddingTop: '10px' }} />
                      {historyByQuarter.types.map((t, i) => (
                        <Line
                          key={t}
                          type="monotone"
                          dataKey={t}
                          stroke={COVENANT_COLORS[i % COVENANT_COLORS.length]}
                          strokeWidth={2.5}
                          dot={{ r: 4, strokeWidth: 2 }}
                          activeDot={{ r: 6, strokeWidth: 0 }}
                          connectNulls
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="flex flex-1 items-center justify-center">
                  <div className="h-8 w-8 animate-spin rounded-full border-2 border-accent-400/20 border-t-accent-400/60" />
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>`;

if (oldDrawerContent.length > 0 && oldDrawerStart !== -1) {
  content = content.replace(oldDrawerContent, newDrawerContent);
} else {
  console.log("Could not find old drawer content");
}

// 2. Main panel table update
const tbodyStart = content.indexOf('<tbody>');
const tbodyEnd = content.indexOf('</tbody>', tbodyStart);
const oldTbody = content.substring(tbodyStart, tbodyEnd + 8);

const newTbody = `<tbody>
              {rows.map((r, i) => {
                const s = statusStyle(r.status)
                const isSelected = expandedRowId === r.company_id
                const normHeadroom = parseNormalizedHeadroom(r.notes)
                return (
                  <tr
                    key={i}
                    className={\`border-b border-white/[0.03] cursor-pointer transition-colors \${
                      isSelected ? 'bg-white/[0.04]' : 'hover:bg-white/[0.02]'
                    }\`}
                    onClick={() => handleRowClick(r.company_id)}
                  >
                    <td className="px-5 py-2.5 font-medium text-white text-xs">
                      {r.company_name}
                    </td>
                    <td className="px-5 py-2.5 text-slate-300">
                      <div className="text-xs">{r.covenant_name}</div>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span className="text-[10px] text-slate-500">{r.covenant_type}</span>
                        {r.cure_right_available && (
                          <span
                            className="inline-flex items-center gap-0.5 rounded-full bg-cyan-400/10 px-1.5 py-0 text-[9px] font-medium text-cyan-400"
                            title={r.cure_right_reference ?? 'Cure right available'}
                          >
                            <ShieldCheck className="h-2.5 w-2.5" />
                            {r.cure_right_reference || 'Cure Right'}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-2.5 text-right font-mono text-xs text-slate-300">{formatRatio(r.threshold)}</td>
                    <td className="px-5 py-2.5 text-right font-mono text-xs text-slate-300">{formatRatio(r.actual_value)}</td>
                    <td className="px-5 py-2.5 text-right font-mono text-xs">
                      <span className={Number(r.headroom) < 0 ? 'text-red-400' : 'text-slate-300'}>
                        {formatRatio(r.headroom)}
                      </span>
                      {normHeadroom != null && (
                        <div className="text-[10px] text-cyan-400 font-medium mt-0.5" title={r.notes ?? ''}>
                          Adj: {normHeadroom.toFixed(2)}x
                        </div>
                      )}
                    </td>
                    <td className="px-5 py-2.5 text-center">
                      <QoQBadge value={r.headroom_qoq} />
                    </td>
                    <td className="px-5 py-2.5 text-center">
                      <span className={\`status-pill \${s.text} \${s.bg} \${s.border}\`}>{r.status}</span>
                    </td>
                    <td className="px-5 py-2.5 text-center">
                      <div className="inline-flex flex-col items-center gap-0.5">
                        <span className="inline-flex items-center gap-1 text-[10px] text-slate-400" title={r.source_document ?? \`Compliance Certificate \${r.quarter}\`}>
                          <FileText className="h-3 w-3" />
                          {r.source_document ? r.source_document.replace(/\\.pdf$/i, '').slice(0, 24) : 'Cert'}
                        </span>
                        {r.extraction_confidence != null && (
                          <span className={\`text-[9px] font-mono \${
                            Number(r.extraction_confidence) >= 0.95 ? 'text-emerald-400' :
                            Number(r.extraction_confidence) >= 0.85 ? 'text-slate-400' :
                            'text-amber-400'
                          }\`}>
                            {(Number(r.extraction_confidence) * 100).toFixed(0)}% conf
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>`;

content = content.replace(oldTbody, newTbody);

// 3. Add back the CompanyDrawer at the end
const endOfTableDiv = content.indexOf('</div>', content.indexOf('</table>')) + 6;
// There is an outer div for the glass-card
const endOfOuterDiv = content.indexOf('</div>', endOfTableDiv) + 6;

const drawerCall = `
      {/* Company Detail Drawer — opens when a row is selected */}
      {expandedRowId && nameMap[expandedRowId] && (
        <CompanyDrawer
          companyId={expandedRowId}
          companyName={nameMap[expandedRowId]}
          quarter={quarter}
          covenants={rows}
          commentary={commentary ?? []}
          onClose={() => setExpandedRowId(null)}
          onViewSource={(fileName, q) => { setExpandedRowId(null); navigateToDocument({ fileName, quarter: q }); }}
        />
      )}
`;

content = content.slice(0, endOfOuterDiv) + drawerCall + content.slice(endOfOuterDiv);

fs.writeFileSync(file, content);
