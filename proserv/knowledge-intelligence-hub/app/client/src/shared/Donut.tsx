/**
 * A compact donut chart + clickable legend, shared across Sanitize (Operations)
 * and Discover (Analytics) so the two pages use the identical chart-filter
 * pattern. Slices and legend rows are clickable and toggle a filter on that
 * dimension; the active value dims the others.
 */
import { PAL, hairline, amberWash } from './libraryTheme';

export type Slice = { value: string; label: string; color: string; count: number };

export function Donut({
  title,
  slices,
  activeValue,
  onSlice,
  centerLabel = 'ASSETS',
}: {
  title: string;
  slices: Slice[];
  activeValue?: string;
  onSlice: (value: string) => void;
  /** Small caption under the center total (defaults to "ASSETS"). */
  centerLabel?: string;
}) {
  const total = slices.reduce((s, x) => s + x.count, 0);
  const size = 96;
  const stroke = 15;
  const r = (size - stroke) / 2;
  const C = 2 * Math.PI * r;
  let offset = 0;
  return (
    <div className="rounded-lg p-3 h-full flex flex-col" style={{ background: PAL.surface, border: hairline }}>
      <div className="text-[11px] font-semibold mb-2 truncate" style={{ color: PAL.navy }}>
        {title}
      </div>
      <div className="flex items-center gap-3 flex-1">
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="shrink-0">
          <g transform={`rotate(-90 ${size / 2} ${size / 2})`}>
            {total === 0 ? (
              <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={PAL.track} strokeWidth={stroke} />
            ) : (
              slices.map((s) => {
                const dash = (s.count / total) * C;
                const node = (
                  <circle
                    key={s.value}
                    cx={size / 2}
                    cy={size / 2}
                    r={r}
                    fill="none"
                    stroke={s.color}
                    strokeWidth={stroke}
                    strokeDasharray={`${dash} ${C - dash}`}
                    strokeDashoffset={-offset}
                    opacity={activeValue && activeValue !== s.value ? 0.25 : 1}
                    style={{ cursor: 'pointer', transition: 'opacity .15s' }}
                    onClick={() => onSlice(s.value)}
                  />
                );
                offset += dash;
                return node;
              })
            )}
          </g>
          <text
            x="50%"
            y="46%"
            textAnchor="middle"
            dominantBaseline="middle"
            className="tabular-nums"
            style={{ fontSize: 19, fontWeight: 700, fill: PAL.navy }}
          >
            {total}
          </text>
          <text
            x="50%"
            y="62%"
            textAnchor="middle"
            dominantBaseline="middle"
            style={{ fontSize: 7.5, fill: PAL.muted, letterSpacing: '.08em' }}
          >
            {centerLabel}
          </text>
        </svg>
        <ul className="flex-1 min-w-0 space-y-0.5">
          {slices.map((s) => {
            const active = activeValue === s.value;
            const dim = !!activeValue && !active;
            return (
              <li key={s.value}>
                <button
                  type="button"
                  onClick={() => onSlice(s.value)}
                  className="w-full flex items-start gap-1.5 text-left rounded px-1 py-0.5 transition-colors hover:bg-black/5"
                  style={{ opacity: dim ? 0.5 : 1, background: active ? amberWash(12) : 'transparent' }}
                  title={`${s.label} · ${s.count}`}
                >
                  <span className="size-2 rounded-full shrink-0 mt-[3px]" style={{ background: s.color }} />
                  <span
                    className="text-[11px] leading-tight flex-1 min-w-0 break-words line-clamp-2"
                    style={{ color: PAL.navy, fontWeight: active ? 600 : 400 }}
                  >
                    {s.label}
                  </span>
                  <span className="text-[11px] tabular-nums shrink-0 mt-[1px]" style={{ color: PAL.muted }}>
                    {s.count}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
