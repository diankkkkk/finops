// Shared recharts theming for the dark Bloomberg-terminal palette.
// Spread `darkTooltipProps` onto any <Tooltip> to get a dark-themed popup
// without per-chart inline styles.

export const darkTooltipProps = {
  contentStyle: {
    background: '#0B1220',
    border: '1px solid #1E3A5F',
    borderRadius: 4,
    color: '#E2E8F0',
    fontSize: 11,
    boxShadow: '0 4px 24px rgba(0,0,0,0.6)',
  },
  labelStyle: { color: '#94A3B8', fontSize: 10, fontWeight: 700, textTransform: 'uppercase' as const, letterSpacing: '0.1em' },
  itemStyle:  { color: '#FFFFFF' },
  cursor:     { fill: 'rgba(255,255,255,0.04)' },
}

export const darkAxisTick   = { fontSize: 10, fill: '#94A3B8' }
export const darkAxisStroke = '#1E3A5F'
export const darkGridStroke = '#1E3A5F'
