/**
 * The lifecycle chevron. Real arrow-shaped segments that span the full width
 * of the app, clickable, and the primary way to move between modules: Submit,
 * Sanitize, Manage & Measure, Discover. The active stage is filled; completed
 * stages are tinted; upcoming stages are muted. All are live links.
 */
import { useNavigate } from 'react-router';

export type ChevronStage = 'submit' | 'sanitize' | 'discover' | 'measure' | null;

type Stage = { key: Exclude<ChevronStage, null>; label: string; to: string; hint: string };

const STAGES: Stage[] = [
  { key: 'submit', label: 'Submit', to: '/intake', hint: 'Capture' },
  { key: 'sanitize', label: 'Sanitize', to: '/operations', hint: 'Review & clear' },
  { key: 'measure', label: 'Manage & Measure', to: '/measure', hint: 'Curate & knowledge-health view' },
  { key: 'discover', label: 'Discover', to: '/analytics', hint: 'Find & reuse' },
];

export function ChevronHeader({ active }: { active: ChevronStage }) {
  const navigate = useNavigate();
  const activeIdx = STAGES.findIndex((s) => s.key === active);
  const A = 16; // arrow depth (px)

  return (
    <nav
      aria-label="Knowledge lifecycle"
      className="w-full border-b border-border/60 bg-[var(--card)]"
    >
      <div className="flex items-stretch w-full h-12 px-2">
        {STAGES.map((s, i) => {
          const isActive = i === activeIdx;
          const isPast = activeIdx >= 0 && i < activeIdx;
          const first = i === 0;
          const last = i === STAGES.length - 1;
          const clip = last
            ? `polygon(0 0, 100% 0, 100% 100%, 0 100%, ${A}px 50%)`
            : first
              ? `polygon(0 0, calc(100% - ${A}px) 0, 100% 50%, calc(100% - ${A}px) 100%, 0 100%)`
              : `polygon(0 0, calc(100% - ${A}px) 0, 100% 50%, calc(100% - ${A}px) 100%, 0 100%, ${A}px 50%)`;
          return (
            <button
              key={s.key}
              onClick={() => navigate(s.to)}
              aria-current={isActive ? 'step' : undefined}
              className="group relative flex-1 flex items-center justify-center transition-transform hover:-translate-y-px"
              style={{ marginLeft: first ? 0 : -A, zIndex: STAGES.length - i }}
              title={s.hint}
            >
              <span
                className="flex items-center justify-center gap-2 w-full h-9 text-[13px] font-medium transition-colors"
                style={{
                  paddingLeft: first ? 18 : 26,
                  paddingRight: last ? 18 : 26,
                  background: isActive
                    ? 'var(--primary)'
                    : isPast
                      ? 'color-mix(in oklch, var(--primary) 18%, var(--card))'
                      : 'color-mix(in oklch, var(--muted) 70%, var(--card))',
                  color: isActive
                    ? 'var(--primary-foreground)'
                    : isPast
                      ? 'var(--foreground)'
                      : 'var(--muted-foreground)',
                  clipPath: clip,
                }}
              >
                <span
                  className="inline-flex items-center justify-center size-4 rounded-full text-[10px] font-semibold shrink-0"
                  style={{
                    background: isActive
                      ? 'color-mix(in oklch, white 25%, transparent)'
                      : isPast
                        ? 'var(--primary)'
                        : 'color-mix(in oklch, var(--muted-foreground) 25%, transparent)',
                    color: isActive ? 'var(--primary-foreground)' : isPast ? 'white' : 'inherit',
                  }}
                >
                  {i + 1}
                </span>
                {s.label}
              </span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}
