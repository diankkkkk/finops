import { useState } from 'react';
import { useApi } from '../hooks/useApi';
import { fetchConfig, WorkspaceConfig } from '../hooks/useConfig';
import { useEffect } from 'react';
import { Table2, Eye, Database, ExternalLink, X } from 'lucide-react';
import LoadingSpinner from './LoadingSpinner';

interface CatalogObj { name: string; kind: string; description: string; row_count: number; column_count: number }
interface Catalog { catalog_schema: string; tables: CatalogObj[]; views: CatalogObj[]; table_count: number; view_count: number }
interface TableDetail {
  name: string; kind: string; description: string;
  columns: { name: string; type: string }[];
  preview: Record<string, string | null>[];
}

export default function CatalogBrowser() {
  const { data, loading } = useApi<Catalog>('/api/catalog/tables');
  const [selected, setSelected] = useState<string | null>(null);
  const [config, setConfig] = useState<WorkspaceConfig | null>(null);
  useEffect(() => { fetchConfig().then(setConfig).catch(() => {}); }, []);

  if (loading && !data) return <LoadingSpinner />;
  if (!data) return <div className="card p-8 text-gray-400">No catalog data.</div>;

  const openInDatabricks = () => {
    if (!config?.workspaceUrl) return;
    window.open(`${config.workspaceUrl.replace(/\/$/, '')}/explore/data/${config.catalog}/${config.schema}`, '_blank', 'noopener');
  };

  const Section = ({ title, items, icon }: { title: string; items: CatalogObj[]; icon: React.ReactNode }) => (
    <div>
      <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-2 flex items-center gap-1.5">{icon} {title} ({items.length})</h3>
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
        {items.map((t) => (
          <button key={t.name} onClick={() => setSelected(t.name)}
            className="card p-4 text-left hover:border-acorn-500 transition-colors">
            <div className="flex items-center justify-between">
              <span className="font-mono text-sm font-medium text-gray-900">{t.name}</span>
              <span className={`text-[10px] px-1.5 py-0.5 rounded uppercase ${t.kind === 'view' ? 'bg-acorn-500/20 text-acorn-500' : 'bg-gold-500/15 text-gold-500'}`}>{t.kind}</span>
            </div>
            <p className="text-xs text-gray-400 mt-1.5 leading-snug">{t.description}</p>
            <div className="flex items-center gap-3 mt-2 text-[11px] text-gray-500">
              <span>{t.row_count.toLocaleString()} rows</span>
              {t.column_count > 0 && <span>· {t.column_count} cols</span>}
            </div>
          </button>
        ))}
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm text-gray-400">
          <Database size={15} className="text-acorn-500" />
          <span className="font-mono text-gray-700">{data.catalog_schema}</span>
          <span className="text-gray-500">· {data.table_count} tables · {data.view_count} views · Unity Catalog governed</span>
        </div>
        {config && (
          <button onClick={openInDatabricks}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-hairline text-gray-600 rounded-lg text-xs hover:text-gray-700">
            <ExternalLink size={13} /> Open in Databricks
          </button>
        )}
      </div>

      <Section title="Tables" items={data.tables} icon={<Table2 size={13} />} />
      <Section title="Views" items={data.views} icon={<Eye size={13} />} />

      {selected && <TableDetail name={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}

function TableDetail({ name, onClose }: { name: string; onClose: () => void }) {
  const { data } = useApi<TableDetail>(`/api/catalog/table/${name}`);
  return (
    <div className="fixed inset-0 z-[10001] flex justify-end">
      <div className="absolute inset-0 bg-black/40" onClick={onClose} />
      <div className="relative w-full max-w-3xl bg-surface shadow-2xl overflow-y-auto" style={{ animation: 'slide-in-right 0.2s ease-out' }}>
        <div className="sticky top-0 bg-surface border-b border-hairline px-6 py-4 flex items-start justify-between z-10">
          <div>
            <h2 className="text-lg font-bold text-gray-900 font-mono">{name}</h2>
            <p className="text-sm text-gray-400">{data?.description || ''}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X size={20} /></button>
        </div>
        {!data ? <div className="p-6"><LoadingSpinner /></div> : (
          <div className="p-6 space-y-5">
            <div>
              <h3 className="text-xs font-semibold uppercase text-gray-400 mb-2">Columns ({data.columns.length})</h3>
              <div className="card overflow-hidden">
                <table className="w-full">
                  <thead><tr><th className="table-header">Column</th><th className="table-header">Type</th></tr></thead>
                  <tbody>
                    {data.columns.map((c, i) => (
                      <tr key={i}><td className="table-cell font-mono text-gray-700">{c.name}</td><td className="table-cell text-gray-400 font-mono text-xs">{c.type}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div>
              <h3 className="text-xs font-semibold uppercase text-gray-400 mb-2">Preview (first {data.preview.length} rows)</h3>
              <div className="card overflow-x-auto">
                <table className="w-full">
                  <thead><tr>{data.columns.slice(0, 8).map((c) => <th key={c.name} className="table-header whitespace-nowrap">{c.name}</th>)}</tr></thead>
                  <tbody>
                    {data.preview.map((row, i) => (
                      <tr key={i}>
                        {data.columns.slice(0, 8).map((c) => (
                          <td key={c.name} className="table-cell whitespace-nowrap text-gray-700">{row[c.name] ?? '—'}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
