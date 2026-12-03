import { useState, useEffect } from 'react'
import { useFund } from '@/context/FundContext'
import { fetchApi } from '@/lib/api'
import { formatCurrency } from '@/lib/formatters'

interface Trade {
  trade_id: string; fund_id: string; ticker: string; asset_name?: string
  side: string; quantity: number; price: number; notional: number
  currency: string; counterparty?: string; trader_id?: string
  executed_at?: string; settle_date?: string; status: string; venue?: string
}

interface Order {
  order_id: string; fund_id: string; ticker: string; asset_name?: string
  side: string; qty_total: number; qty_remaining: number; limit_price: number
  time_in_force: string; placed_at?: string; status: string; trader_id?: string
}

function fmtAge(iso?: string) {
  if (!iso) return '—'
  const d = new Date(iso)
  const diff = Date.now() - d.getTime()
  const mins = Math.floor(diff / 60000)
  if (mins < 60) return `${mins}m ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs}h ago`
  return `${Math.floor(hrs / 24)}d ago`
}

const SIDE_BADGE: Record<string, string> = {
  BUY:  'bg-emerald-500/10 text-emerald-300 border-emerald-500/40',
  SELL: 'bg-red-500/10 text-red-300 border-red-500/40',
}

export default function Trades() {
  const { selectedFund } = useFund()
  const [tab, setTab] = useState<'trades' | 'orders'>('trades')
  const [trades, setTrades] = useState<Trade[]>([])
  const [orders, setOrders] = useState<Order[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!selectedFund) return
    setLoading(true)
    Promise.all([
      fetchApi<{ trades: Trade[] }>(`/api/trades?fund_id=${encodeURIComponent(selectedFund)}&limit=200`),
      fetchApi<{ orders: Order[] }>(`/api/orders?fund_id=${encodeURIComponent(selectedFund)}&limit=50`),
    ])
      .then(([t, o]) => { setTrades(t.trades ?? []); setOrders(o.orders ?? []) })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [selectedFund])

  const filledNotional = trades
    .filter((t) => t.status === 'FILLED')
    .reduce((s, t) => s + (t.notional ?? 0), 0)
  const openExposure = orders
    .reduce((s, o) => s + (o.qty_remaining ?? 0) * (o.limit_price ?? 100) / 1, 0) // approx market value of open

  return (
    <div className="space-y-4">
      {/* Header strip */}
      <div className="bg-barra-navy border border-[#143460] rounded p-4">
        <div className="grid grid-cols-4 gap-6 divide-x divide-[#1E3A5F]">
          <div>
            <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Today's Trades</span>
            <p className="text-xl font-bold text-white tabular-nums mt-0.5">{trades.length}</p>
            <p className="text-[10px] text-ondark-muted">Across the fund</p>
          </div>
          <div className="pl-6">
            <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Total Filled Notional</span>
            <p className="text-xl font-bold text-white tabular-nums mt-0.5">{formatCurrency(filledNotional, true)}</p>
          </div>
          <div className="pl-6">
            <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Open Orders</span>
            <p className="text-xl font-bold text-white tabular-nums mt-0.5">{orders.length}</p>
          </div>
          <div className="pl-6">
            <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Open Order Exposure</span>
            <p className="text-xl font-bold text-white tabular-nums mt-0.5">{formatCurrency(openExposure, true)}</p>
            <p className="text-[10px] text-ondark-muted">at limit prices</p>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-[#0B1220] border border-[#1E3A5F] rounded p-0.5 w-fit">
        <button
          onClick={() => setTab('trades')}
          className={`px-4 py-1.5 text-[11px] font-semibold rounded transition-colors ${
            tab === 'trades' ? 'bg-barra-navy text-white' : 'text-slate-500 hover:text-white'
          }`}
        >
          Today's Trades ({trades.length})
        </button>
        <button
          onClick={() => setTab('orders')}
          className={`px-4 py-1.5 text-[11px] font-semibold rounded transition-colors ${
            tab === 'orders' ? 'bg-barra-navy text-white' : 'text-slate-500 hover:text-white'
          }`}
        >
          Open Orders ({orders.length})
        </button>
      </div>

      {/* Trades table */}
      {tab === 'trades' && (
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded overflow-hidden">
          {loading ? (
            <div className="px-4 py-12 text-center text-[12px] text-slate-400">Loading trades…</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-[12px]">
                <thead className="bg-white/[0.03] border-b border-[#1E3A5F]">
                  <tr>
                    {['Trade ID', 'Ticker', 'Side', 'Qty', 'Price', 'Notional', 'CCY', 'Counterparty', 'Trader', 'Venue', 'Status', 'Executed'].map((h) => (
                      <th key={h} className="px-3 py-2 text-left text-[9px] font-bold uppercase tracking-wider text-slate-500 whitespace-nowrap">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#143460]">
                  {trades.map((t) => (
                    <tr key={t.trade_id} className="hover:bg-white/[0.02]">
                      <td className="px-3 py-2 font-mono text-[10px] text-slate-500">{t.trade_id}</td>
                      <td className="px-3 py-2 font-mono font-bold text-white">{t.ticker}</td>
                      <td className="px-3 py-2">
                        <span className={`text-[10px] font-bold uppercase px-1.5 py-0.5 rounded border ${SIDE_BADGE[t.side] ?? 'bg-slate-500/10 text-slate-300 border-slate-500/40'}`}>
                          {t.side}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right font-mono tabular-nums text-slate-200">{t.quantity?.toLocaleString()}</td>
                      <td className="px-3 py-2 text-right font-mono tabular-nums text-slate-200">{t.price?.toFixed(3)}</td>
                      <td className="px-3 py-2 text-right font-mono font-semibold tabular-nums text-white">{formatCurrency(t.notional, true)}</td>
                      <td className="px-3 py-2 text-[10px] text-slate-300 font-mono">{t.currency}</td>
                      <td className="px-3 py-2 text-[11px] text-slate-200">{t.counterparty}</td>
                      <td className="px-3 py-2 text-[10px] font-mono text-slate-500">{t.trader_id}</td>
                      <td className="px-3 py-2 text-[10px] text-slate-500">{t.venue}</td>
                      <td className="px-3 py-2">
                        <span className="text-[9px] font-bold uppercase text-emerald-300 bg-emerald-500/10 border border-emerald-500/40 rounded px-1.5 py-0.5">
                          {t.status}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-[10px] text-slate-500">{fmtAge(t.executed_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Orders table */}
      {tab === 'orders' && (
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded overflow-hidden">
          {loading ? (
            <div className="px-4 py-12 text-center text-[12px] text-slate-400">Loading orders…</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-[12px]">
                <thead className="bg-white/[0.03] border-b border-[#1E3A5F]">
                  <tr>
                    {['Order ID', 'Ticker', 'Side', 'Qty Total', 'Qty Remaining', 'Fill %', 'Limit Price', 'TIF', 'Trader', 'Status', 'Placed'].map((h) => (
                      <th key={h} className="px-3 py-2 text-left text-[9px] font-bold uppercase tracking-wider text-slate-500 whitespace-nowrap">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#143460]">
                  {orders.map((o) => {
                    const fillPct = o.qty_total ? (1 - (o.qty_remaining / o.qty_total)) * 100 : 0
                    return (
                      <tr key={o.order_id} className="hover:bg-white/[0.02]">
                        <td className="px-3 py-2 font-mono text-[10px] text-slate-500">{o.order_id}</td>
                        <td className="px-3 py-2 font-mono font-bold text-white">{o.ticker}</td>
                        <td className="px-3 py-2">
                          <span className={`text-[10px] font-bold uppercase px-1.5 py-0.5 rounded border ${SIDE_BADGE[o.side] ?? 'bg-slate-500/10 text-slate-300 border-slate-500/40'}`}>
                            {o.side}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right font-mono tabular-nums text-slate-200">{o.qty_total?.toLocaleString()}</td>
                        <td className="px-3 py-2 text-right font-mono tabular-nums text-slate-200">{o.qty_remaining?.toLocaleString()}</td>
                        <td className="px-3 py-2">
                          <div className="flex items-center gap-1.5">
                            <div className="w-20 h-1.5 bg-[#143460] rounded-full overflow-hidden">
                              <div className="h-1.5 bg-barra-blue" style={{ width: `${Math.min(100, fillPct)}%` }} />
                            </div>
                            <span className="text-[10px] tabular-nums text-slate-500">{fillPct.toFixed(0)}%</span>
                          </div>
                        </td>
                        <td className="px-3 py-2 text-right font-mono tabular-nums text-slate-200">{o.limit_price?.toFixed(3)}</td>
                        <td className="px-3 py-2 text-[10px] text-slate-300 font-mono">{o.time_in_force}</td>
                        <td className="px-3 py-2 text-[10px] font-mono text-slate-500">{o.trader_id}</td>
                        <td className="px-3 py-2">
                          <span className="text-[9px] font-bold uppercase text-amber-300 bg-amber-500/10 border border-amber-500/40 rounded px-1.5 py-0.5">
                            {o.status}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-[10px] text-slate-500">{fmtAge(o.placed_at)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Lakehouse callout */}
      <div className="bg-white/[0.03] border border-[#1E3A5F] rounded p-3 text-[11px] text-slate-300">
        <span className="font-semibold text-slate-200">Lakehouse note:</span> trades and orders are stored in
        Delta tables in Unity Catalog (<code className="font-mono text-[10px] bg-[#0B1220] px-1 rounded">global_risk_cockpit.trades</code>,
        <code className="font-mono text-[10px] bg-[#0B1220] px-1 rounded ml-1">global_risk_cockpit.order_book</code>).
        Position quantities reconcile from trade history; same data plane backs the Risk Cockpit, the limit framework,
        and the Genie chat.
      </div>
    </div>
  )
}
