// client/src/components/BrandLogo.tsx
/**
 * Meridian Partners summit mark, rendered as inline SVG so it inherits the
 * current text color (--logo-brand: deep alpine navy in light, near-white in
 * dark) and needs no asset file. Two overlapping peaks also read as an "M".
 * `BrandMark` is the standalone symbol used in the collapsed sidebar rail;
 * `BrandLogo` pairs it with the "MERIDIAN PARTNERS" wordmark + "Wealth Advisor"
 * sub-label for the expanded rail.
 */
import { FIRM_NAME_UPPER, APP_NAME } from '../config/branding';

export function BrandMark({ className = '' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 48 56"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth={2.4}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      role="img"
    >
      {/* Back peak */}
      <path d="M5 44 L18 19 L27 36" />
      {/* Front peak (overlaps to read as an M) */}
      <path d="M21 44 L34 19 L43 44" />
    </svg>
  );
}

export function BrandLogo() {
  return (
    <div className="flex items-center gap-3">
      <BrandMark className="w-7 h-8 flex-shrink-0 text-[color:var(--logo-brand)]" />
      <div className="leading-none">
        <div className="text-[color:var(--logo-brand)] font-semibold text-[15px] tracking-[0.10em] leading-none">
          {FIRM_NAME_UPPER}
        </div>
        <div className="text-sidebar-foreground/60 text-[10px] tracking-[0.18em] uppercase mt-[5px]">
          {APP_NAME}
        </div>
      </div>
    </div>
  );
}
