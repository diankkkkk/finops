import { useState, useRef, useEffect } from 'react'
import { darkTooltipProps } from '@/lib/chartTheme'
import { useNewsSentiment, useSentimentSummary } from '@/hooks/useNewsSentiment'
import { timeAgo } from '@/lib/formatters'
import { useFund, isScotiaFund } from '@/context/FundContext'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell,
} from 'recharts'
import { TrendingUp, TrendingDown, Minus, ExternalLink, X, ChevronRight, Radio } from 'lucide-react'

const SENTIMENT_COLORS: Record<string, string> = {
  Bullish: '#15803D',
  Neutral: '#94a3b8',
  Bearish: '#B91C1C',
}

const SENTIMENT_DIM: Record<string, string> = {
  Bullish: '#86efac',
  Neutral: '#cbd5e1',
  Bearish: '#fca5a5',
}

const CATEGORY_COLORS = ['#0066B3', '#1D4ED8', '#4A90D9', '#6BA8E5', '#8EC4F0']
const CATEGORIES = ['Market', 'Earnings', 'Regulatory', 'Geopolitical']

// Custom bar shape — highlighted when selected, dimmed otherwise
function SelectableBar(props: any) {
  const { x, y, width, height, fill, selected, anySelected } = props
  const opacity = anySelected && !selected ? 0.35 : 1
  return (
    <rect
      x={x} y={y} width={width} height={height}
      fill={fill} opacity={opacity} rx={4} ry={4}
      style={{ cursor: 'pointer', transition: 'opacity 0.15s' }}
    />
  )
}

function SentimentBadge({ label, score }: { label: string; score: number }) {
  const Icon = label === 'Bullish' ? TrendingUp : label === 'Bearish' ? TrendingDown : Minus
  const bg = label === 'Bullish'
    ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30'
    : label === 'Bearish'
    ? 'bg-red-500/10 text-red-400 border border-red-500/30'
    : 'bg-white/[0.03] text-slate-500 border border-[#1E3A5F]'
  return (
    <span className={`inline-flex items-center gap-1 text-[10px] font-bold px-1.5 py-0.5 rounded ${bg}`}>
      <Icon className="w-3 h-3" />
      {label}
    </span>
  )
}

function ScorePill({ score }: { score: number }) {
  const color = score > 0.15 ? 'text-emerald-400' : score < -0.15 ? 'text-red-400' : 'text-slate-500'
  return <span className={`text-[10px] font-mono font-bold tabular-nums ${color}`}>{score >= 0 ? '+' : ''}{score.toFixed(2)}</span>
}

function EvidencePane({
  label,
  color,
  items,
  onClose,
}: {
  label: string
  color: string
  items: any[]
  onClose: () => void
}) {
  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded overflow-hidden">
      <div
        className="flex items-center justify-between px-4 py-2.5 border-b border-[#1E3A5F]"
        style={{ borderLeftWidth: 4, borderLeftColor: color }}
      >
        <div className="flex items-center gap-2">
          <span className="inline-block w-2.5 h-2.5 rounded-full" style={{ background: color }} />
          <span className="text-[11px] font-bold text-slate-200">{label} Evidence</span>
          <span className="text-[10px] text-slate-400">
            — {items.length} article{items.length !== 1 ? 's' : ''} match
          </span>
        </div>
        <button
          onClick={onClose}
          className="p-1 rounded hover:bg-[#143460] text-slate-400 hover:text-slate-300 transition-colors"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      {items.length === 0 ? (
        <div className="py-8 text-center text-[12px] text-slate-400">No articles in current data</div>
      ) : (
        <table className="w-full">
          <thead>
            <tr className="border-b border-[#1E3A5F] bg-white/[0.03]">
              {['#', 'Headline', 'Source', 'Score', 'Tickers', 'Sectors', 'Published'].map((h) => (
                <th key={h} className="px-3 py-2 text-[9px] font-bold uppercase tracking-widest text-slate-300 text-left whitespace-nowrap">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[#143460]">
            {items.map((item: any, idx: number) => (
              <tr key={item.id ?? idx} className="hover:bg-white/[0.02] transition-colors">
                <td className="px-3 py-2 text-[10px] text-slate-400 tabular-nums w-7">{idx + 1}</td>
                <td className="px-3 py-2 max-w-[320px]">
                  {item.url ? (
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-start gap-1.5 group"
                    >
                      <span className="text-[11px] font-medium text-white leading-snug group-hover:text-databricks-red group-hover:underline">
                        {item.headline}
                      </span>
                      <ExternalLink className="w-3 h-3 mt-0.5 flex-shrink-0 text-slate-300 group-hover:text-databricks-red" />
                    </a>
                  ) : (
                    <span className="text-[11px] font-medium text-white leading-snug">{item.headline}</span>
                  )}
                </td>
                <td className="px-3 py-2 text-[11px] text-slate-500 whitespace-nowrap">{item.source ?? '—'}</td>
                <td className="px-3 py-2 whitespace-nowrap">
                  <ScorePill score={Number(item.sentiment_score ?? 0)} />
                </td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap gap-1">
                    {(item.affected_tickers ?? (item.ticker ? [item.ticker] : [])).filter(Boolean).map((t: string) => (
                      <span key={t} className="text-[9px] font-semibold px-1 py-0.5 rounded bg-blue-500/10 text-databricks-red">{t}</span>
                    ))}
                  </div>
                </td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap gap-1">
                    {(item.affected_sectors ?? []).map((s: string) => (
                      <span key={s} className="text-[9px] px-1 py-0.5 rounded bg-[#143460] text-slate-500">{s}</span>
                    ))}
                  </div>
                </td>
                <td className="px-3 py-2 text-[10px] text-slate-400 whitespace-nowrap">
                  {item.published_at ? timeAgo(item.published_at) : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

export default function NewsSentiment() {
  const { selectedFund } = useFund()
  const isScotia = isScotiaFund(selectedFund)
  const [category, setCategory]             = useState('')
  const [scotiaChip, setScotiaChip]         = useState<string | null>(null)
  const [selectedSentiment, setSelected]    = useState<string | null>(null)
  const [selectedCategory, setSelCategory]  = useState<string | null>(null)
  const sentimentPaneRef                    = useRef<HTMLDivElement>(null)
  const categoryPaneRef                     = useRef<HTMLDivElement>(null)

  // When a Scotia fund is active, default to Regulatory category once
  useEffect(() => {
    if (isScotia && !category) setCategory('Regulatory')
    if (!isScotia && category === 'Regulatory' && !scotiaChip) {
      // do nothing: user may have intentionally chosen Regulatory
    }
  }, [isScotia])

  const { data: news, loading, lastUpdated, isLive } = useNewsSentiment(category || undefined, 50)
  const { data: summary }                            = useSentimentSummary()

  // Quick-filter chips for Scotia funds — keyword match against headline / tickers
  const SCOTIA_CHIPS: Record<string, (n: any) => boolean> = {
    'Canadian Banks': (n) => /\b(RY|TD|BNS|BMO|CM|NA)\.?TO\b|royal bank|td bank|scotiabank|cibc|bmo|national bank/i.test(`${n.headline} ${(n.affected_tickers ?? []).join(' ')}`),
    'OSFI / FRTB':   (n) => /osfi|frtb|car guideline|expected shortfall|fundamental review|stressed var|basel/i.test(n.headline ?? ''),
    'EM Credit':     (n) => /\b(EMB|EWZ|EWW)\b|mexico|brazil|argentina|colombia|chile|pemex|petrobras|emerging market/i.test(`${n.headline} ${(n.affected_tickers ?? []).join(' ')}`),
  }

  const sentimentChartData = (summary?.by_sentiment ?? []).map((s: any) => ({
    name:  s.sentiment_label,
    count: Number(s.count),
    avg:   Number(s.avg_score),
  }))

  const categoryChartData = (summary?.by_category ?? []).map((c: any) => ({
    name:  c.category,
    count: Number(c.count),
    avg:   Number(c.avg_score),
  }))

  // Apply Scotia chip filter (if active) before deriving evidence and rendering
  const visibleNews: any[] = scotiaChip && SCOTIA_CHIPS[scotiaChip]
    ? news.filter((n: any) => SCOTIA_CHIPS[scotiaChip](n))
    : news

  // Evidence items for each pane
  const sentimentEvidence: any[] = selectedSentiment
    ? visibleNews.filter((n: any) => n.sentiment_label === selectedSentiment)
    : []
  const categoryEvidence: any[] = selectedCategory
    ? visibleNews.filter((n: any) => (n.category ?? '—') === selectedCategory)
    : []

  useEffect(() => {
    if (selectedSentiment && sentimentPaneRef.current)
      sentimentPaneRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [selectedSentiment])

  useEffect(() => {
    if (selectedCategory && categoryPaneRef.current)
      categoryPaneRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [selectedCategory])

  const handleSentimentClick = (data: any) => {
    const label = data?.activePayload?.[0]?.payload?.name
    if (!label) return
    setSelected((prev) => (prev === label ? null : label))
  }

  const handleCategoryClick = (data: any) => {
    const label = data?.activePayload?.[0]?.payload?.name
    if (!label) return
    setSelCategory((prev) => (prev === label ? null : label))
  }

  return (
    <div className="space-y-4">
      {/* ── Summary Charts ── */}
      <div className="grid grid-cols-2 gap-4">
        {/* Sentiment Distribution — CLICKABLE */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400">
              Sentiment Distribution
            </h3>
            {selectedSentiment
              ? <span className="text-[10px] text-databricks-red font-semibold flex items-center gap-1"><ChevronRight className="w-3 h-3" />Click bar to filter evidence</span>
              : <span className="text-[10px] text-slate-400 italic">Click a bar to see evidence</span>
            }
          </div>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={sentimentChartData} onClick={handleSentimentClick} style={{ cursor: 'pointer' }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E3A5F" vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#94A3B8' }} />
              <YAxis tick={{ fontSize: 10, fill: '#94A3B8' }} allowDecimals={false} />
              <Tooltip {...darkTooltipProps} formatter={(v: any) => [v, 'Articles']} />
              <Bar
                dataKey="count"
                shape={(props: any) => {
                  const entry = sentimentChartData[props.index]
                  return (
                    <SelectableBar
                      {...props}
                      fill={SENTIMENT_COLORS[entry?.name] ?? '#94a3b8'}
                      selected={entry?.name === selectedSentiment}
                      anySelected={!!selectedSentiment}
                    />
                  )
                }}
              >
                {sentimentChartData.map((_: any, i: number) => <Cell key={i} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>

          {/* Legend pills */}
          <div className="flex gap-3 mt-2">
            {sentimentChartData.map((d: any) => (
              <button
                key={d.name}
                onClick={() => setSelected((prev) => (prev === d.name ? null : d.name))}
                className={`flex items-center gap-1.5 text-[10px] font-semibold px-2 py-1 rounded transition-all ${
                  selectedSentiment === d.name ? 'ring-2 ring-offset-1' : 'opacity-70 hover:opacity-100'
                }`}
                style={{ background: `${SENTIMENT_DIM[d.name]}40`, color: SENTIMENT_COLORS[d.name] }}
              >
                <span className="w-2 h-2 rounded-full inline-block" style={{ background: SENTIMENT_COLORS[d.name] }} />
                {d.name} ({d.count})
              </button>
            ))}
          </div>
        </div>

        {/* By Category — CLICKABLE */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400">By Category</h3>
            {selectedCategory
              ? <span className="text-[10px] text-databricks-red font-semibold flex items-center gap-1"><ChevronRight className="w-3 h-3" />Click bar to filter evidence</span>
              : <span className="text-[10px] text-slate-400 italic">Click a bar to see evidence</span>
            }
          </div>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={categoryChartData} onClick={handleCategoryClick} style={{ cursor: 'pointer' }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E3A5F" vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#94A3B8' }} />
              <YAxis tick={{ fontSize: 10, fill: '#94A3B8' }} allowDecimals={false} />
              <Tooltip {...darkTooltipProps} formatter={(v: any) => [v, 'Articles']} />
              <Bar
                dataKey="count"
                shape={(props: any) => {
                  const entry = categoryChartData[props.index]
                  return (
                    <SelectableBar
                      {...props}
                      fill={CATEGORY_COLORS[props.index % CATEGORY_COLORS.length]}
                      selected={entry?.name === selectedCategory}
                      anySelected={!!selectedCategory}
                    />
                  )
                }}
              >
                {categoryChartData.map((_: any, i: number) => <Cell key={i} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>

          {/* Legend pills */}
          <div className="flex flex-wrap gap-2 mt-2">
            {categoryChartData.map((d: any, i: number) => (
              <button
                key={d.name}
                onClick={() => setSelCategory((prev) => (prev === d.name ? null : d.name))}
                className={`flex items-center gap-1.5 text-[10px] font-semibold px-2 py-1 rounded transition-all ${
                  selectedCategory === d.name ? 'ring-2 ring-offset-1' : 'opacity-70 hover:opacity-100'
                }`}
                style={{
                  background: `${CATEGORY_COLORS[i % CATEGORY_COLORS.length]}20`,
                  color: CATEGORY_COLORS[i % CATEGORY_COLORS.length],
                }}
              >
                <span className="w-2 h-2 rounded-full inline-block" style={{ background: CATEGORY_COLORS[i % CATEGORY_COLORS.length] }} />
                {d.name} ({d.count})
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* ── Evidence Panes ── */}
      {selectedSentiment && (
        <div ref={sentimentPaneRef}>
          <EvidencePane
            label={selectedSentiment}
            color={SENTIMENT_COLORS[selectedSentiment] ?? '#94a3b8'}
            items={sentimentEvidence}
            onClose={() => setSelected(null)}
          />
        </div>
      )}

      {selectedCategory && (
        <div ref={categoryPaneRef}>
          <EvidencePane
            label={selectedCategory}
            color={CATEGORY_COLORS[CATEGORIES.indexOf(selectedCategory) % CATEGORY_COLORS.length] ?? '#0066B3'}
            items={categoryEvidence}
            onClose={() => setSelCategory(null)}
          />
        </div>
      )}

      {/* ── Filter row ── */}
      <div className="flex items-center gap-3 flex-wrap">
        <span className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Filter:</span>
        <select value={category} onChange={(e) => setCategory(e.target.value)}
          className="text-xs border border-[#1E3A5F] rounded px-2 py-1 bg-[#0B1220] text-slate-200 focus:outline-none focus:ring-1 focus:ring-databricks-red cursor-pointer">
          <option value="" className="bg-[#0B1220] text-slate-200">All Categories</option>
          {CATEGORIES.map((c) => <option key={c} value={c} className="bg-[#0B1220] text-slate-200">{c}</option>)}
        </select>

        {/* Scotia-only quick chips */}
        {isScotia && (
          <div className="flex items-center gap-1.5 pl-2 border-l border-[#1E3A5F]">
            {Object.keys(SCOTIA_CHIPS).map((chip) => (
              <button
                key={chip}
                onClick={() => setScotiaChip((prev) => (prev === chip ? null : chip))}
                className={`text-[10px] font-semibold px-2 py-0.5 rounded border transition-colors ${
                  scotiaChip === chip
                    ? 'bg-barra-blue text-white border-barra-blue'
                    : 'bg-[#0B1220] text-databricks-red border-barra-blue/40 hover:bg-barra-blue/5'
                }`}
              >
                {chip}
              </button>
            ))}
          </div>
        )}

        {/* Live source indicator */}
        <div className="flex items-center gap-1.5 ml-2">
          {isLive ? (
            <>
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              <span className="text-[10px] font-semibold text-emerald-600">Yahoo Finance · Live</span>
            </>
          ) : (
            <>
              <Radio className="w-3 h-3 text-slate-400" />
              <span className="text-[10px] text-slate-400">Yahoo Finance</span>
            </>
          )}
        </div>

        <span className="ml-auto text-[11px] text-slate-400">
          {visibleNews.length} articles{scotiaChip ? ` · ${scotiaChip}` : ''}
          {lastUpdated && (
            <span className="ml-2 text-slate-300">· refreshed {timeAgo(lastUpdated.toISOString())}</span>
          )}
        </span>
      </div>

      {/* ── News Feed ── */}
      {loading ? (
        <div className="py-8 text-center text-[12px] text-slate-400">Loading…</div>
      ) : (
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded">
          <table className="w-full">
            <thead>
              <tr className="border-b border-[#1E3A5F] bg-white/[0.03]">
                {['Sentiment', 'Headline', 'Source', 'Score', 'Tickers', 'Category', 'Age'].map((h) => (
                  <th key={h} className="px-3 py-2 text-[9px] font-bold uppercase tracking-widest text-slate-300 text-left whitespace-nowrap">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {visibleNews.map((item: any, idx: number) => {
                const dimmedBySentiment = selectedSentiment && item.sentiment_label !== selectedSentiment
                const dimmedByCategory  = selectedCategory  && (item.category ?? '—') !== selectedCategory
                const dimmed = dimmedBySentiment || dimmedByCategory
                return (
                  <tr key={item.id ?? idx}
                    className={`transition-opacity hover:bg-white/[0.02] ${dimmed ? 'opacity-30' : ''}`}>
                    <td className="px-3 py-1.5">
                      <SentimentBadge label={item.sentiment_label} score={item.sentiment_score} />
                    </td>
                    <td className="px-3 py-1.5 max-w-[320px]">
                      {item.url ? (
                        <a
                          href={item.url}
                          target="_blank"
                          rel="noreferrer"
                          className="flex items-start gap-1.5 group"
                        >
                          <span className="text-[11px] text-white leading-snug group-hover:text-databricks-red group-hover:underline">
                            {item.headline}
                          </span>
                          <ExternalLink className="w-3 h-3 mt-0.5 flex-shrink-0 text-slate-300 group-hover:text-databricks-red" />
                        </a>
                      ) : (
                        <span className="text-[11px] text-white leading-snug">{item.headline}</span>
                      )}
                    </td>
                    <td className="px-3 py-1.5 text-[11px] text-slate-500 whitespace-nowrap">{item.source ?? '—'}</td>
                    <td className="px-3 py-1.5 whitespace-nowrap">
                      <ScorePill score={Number(item.sentiment_score ?? 0)} />
                    </td>
                    <td className="px-3 py-1.5">
                      <div className="flex flex-wrap gap-1">
                        {(item.affected_tickers ?? (item.ticker ? [item.ticker] : [])).filter(Boolean).map((t: string) => (
                          <span key={t} className="text-[9px] font-semibold px-1 py-0.5 rounded bg-blue-500/10 text-databricks-red">{t}</span>
                        ))}
                      </div>
                    </td>
                    <td className="px-3 py-1.5 text-[10px] text-slate-500">{item.category ?? '—'}</td>
                    <td className="px-3 py-1.5 text-[10px] text-slate-400 whitespace-nowrap">
                      {item.published_at ? timeAgo(item.published_at) : '—'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
