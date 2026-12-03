import { useEffect, useRef } from 'react'
import { useLivePrices, TICKER_STRIP } from '@/hooks/useLivePrices'
import { TrendingUp, TrendingDown } from 'lucide-react'

function PriceItem({ ticker, price, change_pct }: { ticker: string; price: number | null; change_pct: number }) {
  const up = change_pct >= 0
  return (
    <span className="inline-flex items-center gap-1.5 px-4 flex-shrink-0 select-none">
      <span className="text-[11px] font-bold text-slate-300 tracking-wide">{ticker}</span>
      {price != null ? (
        <>
          <span className="text-[11px] font-mono tabular-nums text-white">
            {price < 10 ? price.toFixed(3) : price.toFixed(2)}
          </span>
          <span className={`inline-flex items-center gap-0.5 text-[10px] font-semibold tabular-nums ${up ? 'text-emerald-400' : 'text-red-400'}`}>
            {up
              ? <TrendingUp className="w-2.5 h-2.5" />
              : <TrendingDown className="w-2.5 h-2.5" />
            }
            {up ? '+' : ''}{change_pct.toFixed(2)}%
          </span>
        </>
      ) : (
        <span className="text-[11px] text-slate-500">—</span>
      )}
      <span className="text-slate-700 ml-2">·</span>
    </span>
  )
}

export default function LivePriceTicker() {
  const { prices, loading, updatedAt } = useLivePrices(TICKER_STRIP)
  const trackRef = useRef<HTMLDivElement>(null)

  // CSS marquee animation via JS so we can control speed dynamically
  useEffect(() => {
    const el = trackRef.current
    if (!el) return
    let pos = 0
    let raf: number
    const speed = 0.4  // px per frame

    const tick = () => {
      pos -= speed
      // Reset when first copy has scrolled fully off
      const halfW = el.scrollWidth / 2
      if (Math.abs(pos) >= halfW) pos = 0
      el.style.transform = `translateX(${pos}px)`
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [prices])

  const items = TICKER_STRIP.map(t => ({
    ticker: t,
    price: prices[t]?.price ?? null,
    change_pct: prices[t]?.change_pct ?? 0,
  }))

  return (
    <div className="relative bg-[#0A0F1E] border-b border-[#1E3A5F] overflow-hidden h-7 flex items-center">
      {/* LIVE badge */}
      <div className="flex-shrink-0 flex items-center gap-1.5 px-3 border-r border-[#1E3A5F] h-full bg-[#0A0F1E] z-10">
        <span className={`w-1.5 h-1.5 rounded-full ${loading ? 'bg-slate-600' : 'bg-emerald-400 animate-pulse'}`} />
        <span className="text-[9px] font-bold tracking-[0.2em] uppercase text-slate-400">Live</span>
      </div>

      {/* Scrolling track — two copies for seamless loop */}
      <div className="flex-1 overflow-hidden">
        <div ref={trackRef} className="inline-flex whitespace-nowrap will-change-transform">
          {/* Copy 1 */}
          {items.map(p => <PriceItem key={p.ticker} {...p} />)}
          {/* Copy 2 — for seamless loop */}
          {items.map(p => <PriceItem key={`${p.ticker}_2`} {...p} />)}
        </div>
      </div>

      {/* Timestamp */}
      {updatedAt && (
        <div className="flex-shrink-0 px-3 border-l border-[#1E3A5F] h-full flex items-center bg-[#0A0F1E] z-10">
          <span className="text-[9px] text-slate-600 whitespace-nowrap">
            {updatedAt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
          </span>
        </div>
      )}
    </div>
  )
}
