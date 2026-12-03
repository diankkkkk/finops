interface Props {
  data: number[]
  width?: number
  height?: number
  /** Stroke color. Defaults to a quiet accent. */
  color?: string
  className?: string
}

/**
 * Tiny inline SVG sparkline. Pure presentational — scales the series to fit and
 * draws a smooth polyline with a faint area fill. No animation of its own; it
 * re-renders as the underlying series mutates (driven by the pulse engine).
 */
export function Sparkline({ data, width = 64, height = 20, color = '#8aa0ff', className }: Props) {
  if (data.length < 2) {
    return <svg width={width} height={height} className={className} aria-hidden="true" />
  }
  const min = Math.min(...data)
  const max = Math.max(...data)
  const span = max - min || 1
  const stepX = width / (data.length - 1)
  const pad = 2
  const usable = height - pad * 2

  const pts = data.map((v, i) => {
    const x = i * stepX
    const y = pad + usable - ((v - min) / span) * usable
    return [x, y] as const
  })

  const line = pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
  const area = `${line} L${width},${height} L0,${height} Z`
  const gid = `spark-${Math.round(color.charCodeAt(1) || 1)}-${Math.round(min)}-${Math.round(max)}`

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      className={`sparkline ${className || ''}`}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.28" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill={`url(#${gid})`} stroke="none" />
      <path d={line} fill="none" stroke={color} strokeWidth="1.3" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  )
}
