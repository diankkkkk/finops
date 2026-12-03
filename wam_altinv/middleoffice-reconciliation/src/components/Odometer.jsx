import { useEffect, useRef, useState } from 'react'

/**
 * Animated number: eases from its previous value to `value` over `duration` ms
 * whenever `value` changes, then formats with `format`. Used for the KPI BANs so
 * they "roll up" as the sim clock advances instead of snapping. Respects
 * prefers-reduced-motion (jumps straight to the value).
 */
export default function Odometer({ value, format = (n) => Math.round(n).toLocaleString(), duration = 650 }) {
  const [display, setDisplay] = useState(value ?? 0)
  const fromRef = useRef(value ?? 0)
  const rafRef = useRef(null)

  useEffect(() => {
    const target = Number(value ?? 0)
    const from = Number(fromRef.current ?? 0)
    if (target === from) { setDisplay(target); return }

    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (reduce) { fromRef.current = target; setDisplay(target); return }

    const t0 = performance.now()
    const tick = (now) => {
      const p = Math.min(1, (now - t0) / duration)
      const eased = 1 - Math.pow(1 - p, 3)          // easeOutCubic
      setDisplay(from + (target - from) * eased)
      if (p < 1) rafRef.current = requestAnimationFrame(tick)
      else fromRef.current = target
    }
    rafRef.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(rafRef.current)
  }, [value, duration])

  return <span className="odo">{format(display)}</span>
}
