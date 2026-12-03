import { useEffect, useRef } from 'react'

interface Node {
  x: number
  y: number
  vx: number
  vy: number
  r: number
}

/**
 * Slow, elegant particle/network field rendered on a canvas. Nodes drift,
 * thin links fade in as they near each other, and a soft pulse travels along
 * the strongest links — reads as a living data fabric without being flashy.
 */
export function AmbientField({ dense = true }: { dense?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const canvas: HTMLCanvasElement = el
    const context = canvas.getContext('2d')
    if (!context) return
    const ctx: CanvasRenderingContext2D = context

    let width = 0
    let height = 0
    let dpr = Math.min(window.devicePixelRatio || 1, 2)
    let nodes: Node[] = []
    let raf = 0
    let t = 0

    function resize() {
      const parent = canvas.parentElement
      width = parent?.clientWidth || window.innerWidth
      height = parent?.clientHeight || window.innerHeight
      dpr = Math.min(window.devicePixelRatio || 1, 2)
      canvas.width = width * dpr
      canvas.height = height * dpr
      canvas.style.width = width + 'px'
      canvas.style.height = height + 'px'
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      const target = Math.round(((width * height) / 26000) * (dense ? 1 : 0.55))
      const count = Math.max(28, Math.min(target, dense ? 120 : 70))
      nodes = Array.from({ length: count }, () => ({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.18,
        vy: (Math.random() - 0.5) * 0.18,
        r: Math.random() * 1.4 + 0.6,
      }))
    }

    const LINK = 138

    function frame() {
      t += 0.0042
      ctx.clearRect(0, 0, width, height)

      // Slow drifting gradient wash for depth.
      const cx = width * (0.5 + 0.22 * Math.sin(t * 0.6))
      const cy = height * (0.42 + 0.18 * Math.cos(t * 0.45))
      const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(width, height) * 0.8)
      g.addColorStop(0, 'rgba(70,120,255,0.10)')
      g.addColorStop(0.45, 'rgba(120,80,255,0.05)')
      g.addColorStop(1, 'rgba(8,11,18,0)')
      ctx.fillStyle = g
      ctx.fillRect(0, 0, width, height)

      for (const n of nodes) {
        n.x += n.vx
        n.y += n.vy
        if (n.x < -20) n.x = width + 20
        if (n.x > width + 20) n.x = -20
        if (n.y < -20) n.y = height + 20
        if (n.y > height + 20) n.y = -20
      }

      // Links
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const a = nodes[i]
          const b = nodes[j]
          const dx = a.x - b.x
          const dy = a.y - b.y
          const d = Math.hypot(dx, dy)
          if (d < LINK) {
            const alpha = (1 - d / LINK) * 0.5
            ctx.strokeStyle = `rgba(118,160,255,${alpha.toFixed(3)})`
            ctx.lineWidth = 0.7
            ctx.beginPath()
            ctx.moveTo(a.x, a.y)
            ctx.lineTo(b.x, b.y)
            ctx.stroke()

            // Travelling pulse on the closest links.
            if (d < LINK * 0.55) {
              const p = (Math.sin(t * 3 + (i + j) * 0.7) + 1) / 2
              const px = a.x + (b.x - a.x) * p
              const py = a.y + (b.y - a.y) * p
              ctx.fillStyle = `rgba(150,200,255,${(alpha * 1.1).toFixed(3)})`
              ctx.beginPath()
              ctx.arc(px, py, 1.1, 0, Math.PI * 2)
              ctx.fill()
            }
          }
        }
      }

      // Nodes
      for (const n of nodes) {
        ctx.fillStyle = 'rgba(180,205,255,0.85)'
        ctx.beginPath()
        ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2)
        ctx.fill()
      }

      raf = requestAnimationFrame(frame)
    }

    resize()
    frame()
    window.addEventListener('resize', resize)
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('resize', resize)
    }
  }, [dense])

  return <canvas ref={ref} className="ambient-canvas" aria-hidden="true" />
}
