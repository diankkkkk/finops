const fs = require('fs');
const file = './App/client/src/components/panels/CovenantsPanel.tsx';
let content = fs.readFileSync(file, 'utf8');

content = content.replace(
  'const [selectedCompany, setSelectedCompany] = useState<string | null>(null)',
  'const [expandedRowId, setExpandedRowId] = useState<string | null>(null)'
);

content = content.replace(
  /function handleRowClick\(companyId: string\) \{\s*setSelectedCompany\(\(prev\) => \(prev === companyId \? null : companyId\)\)\s*\}/,
  'function handleRowClick(id: string) {\n    setExpandedRowId((prev) => (prev === id ? null : id))\n  }'
);

const oldDrawerCallRegex = /\{\s*selectedCompany\s*&&\s*nameMap\[selectedCompany\]\s*&&\s*\([\s\S]*?<CompanyDrawer[\s\S]*?\/>\s*\)\s*\}/;
content = content.replace(oldDrawerCallRegex, '');

const tableBodyStart = content.indexOf('<tbody>');
const tableBodyEnd = content.indexOf('</tbody>', tableBodyStart);
const oldTbody = content.substring(tableBodyStart, tableBodyEnd + 8);

const newTbody = `<tbody>
              {rows.map((r, i) => {
                const s = statusStyle(r.status)
                const rowId = \`\${r.company_id}-\${r.covenant_name}\`
                const isSelected = expandedRowId === rowId
                const normHeadroom = parseNormalizedHeadroom(r.notes)
                return (
                  <Fragment key={i}>
                    <tr
                      className={\`border-b border-white/[0.03] cursor-pointer transition-colors \${
                        isSelected ? 'bg-black/20' : 'hover:bg-white/[0.02]'
                      }\`}
                      onClick={() => handleRowClick(rowId)}
                    >
                      <td className="px-5 py-2.5 font-medium text-white text-xs">
                        <div className="flex items-center gap-2">
                          <ChevronRight className={\`h-3.5 w-3.5 text-slate-500 transition-transform \${isSelected ? 'rotate-90 text-accent-400' : ''}\`} />
                          {r.company_name}
                        </div>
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
                            Adj: \${normHeadroom.toFixed(2)}x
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
                    {isSelected && (
                      <tr>
                        <td colSpan={8} className="p-0 border-b border-white/[0.03]">
                          <CompanyDrawer
                            companyId={r.company_id}
                            companyName={r.company_name}
                            quarter={quarter}
                            covenants={rows}
                            commentary={commentary ?? []}
                            onClose={() => setExpandedRowId(null)}
                            onViewSource={(fileName, q) => navigateToDocument({ fileName, quarter: q })}
                          />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
            </tbody>`;

content = content.replace(oldTbody, newTbody);
fs.writeFileSync(file, content);
