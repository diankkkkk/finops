/**
 * Global Risk Cockpit — brand logo mark + wordmark.
 * Used in the sidebar and any other brand placement.
 */

interface Props {
  /** Show the full wordmark next to the icon (default: true) */
  wordmark?: boolean
  /** Icon size in px (default 36) */
  size?: number
}

export default function AppLogo({ wordmark = true, size = 36 }: Props) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <GlobeChartIcon size={size} />
      {wordmark && (
        <div className="leading-none">
          <p className="text-[12px] font-extrabold tracking-[0.18em] uppercase text-white">
            Global Risk
          </p>
          <p className="text-[9px] font-semibold tracking-[0.25em] uppercase text-barra-blue mt-0.5">
            Cockpit
          </p>
        </div>
      )}
    </div>
  )
}

export function GlobeChartIcon({ size = 36 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="Global Risk Cockpit logo"
    >
      {/* Background rounded square */}
      <rect width="36" height="36" rx="8" fill="#0B2545" />
      <rect width="36" height="36" rx="8" fill="url(#bgGrad)" opacity="0.6" />

      {/* Globe — outer ring */}
      <circle cx="18" cy="17" r="10.5" stroke="#1a4a7a" strokeWidth="1.1" />

      {/* Globe — latitude lines */}
      <ellipse cx="18" cy="17" rx="10.5" ry="4.2" stroke="#1a4a7a" strokeWidth="0.9" />
      <line x1="7.5" y1="17" x2="28.5" y2="17" stroke="#1a4a7a" strokeWidth="0.9" />

      {/* Globe — longitude oval */}
      <ellipse cx="18" cy="17" rx="5" ry="10.5" stroke="#1a4a7a" strokeWidth="0.8" />

      {/* Upper latitude arc (subtle) */}
      <path d="M 9 12.5 Q 18 10 27 12.5" stroke="#1a4a7a" strokeWidth="0.7" fill="none" />
      <path d="M 8.5 21.5 Q 18 24 27.5 21.5" stroke="#1a4a7a" strokeWidth="0.7" fill="none" />

      {/* Rising trend line — the "analytics" element */}
      <polyline
        points="8,23 11.5,19.5 14.5,21 18.5,16 22,14.5 27,10"
        stroke="url(#lineGrad)"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Peak dot with pulse ring */}
      <circle cx="27" cy="10" r="2.2" fill="#60A5FA" />
      <circle cx="27" cy="10" r="3.8" stroke="#60A5FA" strokeWidth="0.9" opacity="0.35" />

      <defs>
        <linearGradient id="bgGrad" x1="0" y1="0" x2="36" y2="36" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0066B3" stopOpacity="0.3" />
          <stop offset="100%" stopColor="#0B2545" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="lineGrad" x1="8" y1="23" x2="27" y2="10" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#3B82F6" />
          <stop offset="100%" stopColor="#93C5FD" />
        </linearGradient>
      </defs>
    </svg>
  )
}
