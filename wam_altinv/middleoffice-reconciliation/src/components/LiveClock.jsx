import { useState, useEffect, useRef } from 'react'

export default function LiveClock() {
  const [clockText, setClockText] = useState('—')
  const [dateText, setDateText] = useState('—')
  const seedRef = useRef(null)

  useEffect(() => {
    // Fetch initial clock seed
    const seedClock = async () => {
      try {
        const res = await fetch('/data/sim-clock')
        if (!res.ok) throw new Error('Clock seed failed')
        const clk = await res.json()

        // Parse helper
        const parse = (s) => {
          if (!s) return NaN
          const d = new Date(s.replace(' ', 'T') + 'Z')
          return d.getTime()
        }

        const accel = clk.acceleration_factor ?? 720.0
        const simSeed = parse(clk.sim_now_ts)
        const srvSeed = parse(clk.server_now_ts)
        const startMs = parse(clk.sim_start_ts)
        const endMs = parse(clk.sim_end_ts)

        if (isNaN(simSeed)) return

        // Anchor to server time to avoid drift
        const offset = isNaN(srvSeed) ? 0 : (Date.now() - srvSeed)
        seedRef.current = {
          simSeed,
          srvSeed,
          offset,
          accel,
          startMs,
          endMs,
          paused: clk.paused || false,
          seedKey: clk.sim_now_ts
        }

        // Immediate paint
        paintClock(clk.paused)
      } catch (err) {
        console.error('Clock seed error:', err)
      }
    }

    const paintClock = (paused) => {
      if (!seedRef.current) return

      const pad = (x) => (x < 10 ? '0' : '') + x
      const fmtClock = (d) => {
        return d.getUTCFullYear() + '-' + pad(d.getUTCMonth() + 1) + '-' + pad(d.getUTCDate())
          + '  ' + pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes()) + ':' + pad(d.getUTCSeconds())
      }
      const fmtDate = (d) => {
        return d.getUTCFullYear() + '-' + pad(d.getUTCMonth() + 1) + '-' + pad(d.getUTCDate())
      }

      if (paused) {
        const d0 = new Date(seedRef.current.simSeed)
        setClockText(fmtClock(d0))
        setDateText(fmtDate(d0))
        return
      }

      const serverNow = Date.now() - seedRef.current.offset
      const realElapsed = serverNow - seedRef.current.srvSeed
      let simMs = seedRef.current.simSeed + realElapsed * seedRef.current.accel

      // Loop within span (mirror server pmod)
      if (!isNaN(seedRef.current.startMs) && !isNaN(seedRef.current.endMs) && seedRef.current.endMs > seedRef.current.startMs) {
        const span = seedRef.current.endMs - seedRef.current.startMs
        simMs = seedRef.current.startMs + (((simMs - seedRef.current.startMs) % span) + span) % span
      }

      const d = new Date(simMs)
      setClockText(fmtClock(d))
      setDateText(fmtDate(d))
    }

    seedClock()

    // 1s painter interval
    const interval = setInterval(() => paintClock(seedRef.current?.paused || false), 1000)
    return () => clearInterval(interval)
  }, [])

  return (
    <div style={{ fontFamily: 'var(--mono)', fontSize: '14px', fontWeight: 600 }}>
      <div style={{ fontSize: '11px', color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: '1px', marginBottom: '4px' }}>
        SIM TIME
      </div>
      <div style={{ fontSize: '16px', color: 'var(--txt)' }}>{clockText}</div>
    </div>
  )
}
