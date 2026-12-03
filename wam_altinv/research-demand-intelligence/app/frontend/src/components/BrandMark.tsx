// Neutral, brand-agnostic mark: a gradient badge (intelligence) holding a rising
// market line (markets) tipped with an AI node (AI). No company-specific glyph,
// so it works for any white-labelled deployment.
export function BrandMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <defs>
        <linearGradient id="bm-grad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#6f8cff" />
          <stop offset="1" stopColor="#b07aff" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="28" height="28" rx="8" fill="url(#bm-grad)" />
      <path d="M10 21 L14 16.5 L18 18.5 L22 10.5" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" fill="none" />
      <circle cx="22" cy="10.5" r="3.1" fill="#fff" />
      <circle cx="22" cy="10.5" r="1.4" fill="url(#bm-grad)" />
    </svg>
  )
}
