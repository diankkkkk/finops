"use client";

import { cn } from "@/lib/utils";
import { useBrand } from "@/components/helix/brand-context";

/**
 * App wordmark: small geometric mark (two intersecting helical curves) paired
 * with the current app name. Reads from BrandContext so the Demo Setup gear
 * can reskin both the name and the accent color live.
 *
 * `tone` controls the color treatment:
 *   - "light": dark text + brand-deep mark (on white backgrounds)
 *   - "dark":  white text + white mark      (on the brand topbar)
 */
type Tone = "light" | "dark";

export function Wordmark({
  tone = "light",
  size = 24,
  className,
}: {
  tone?: Tone;
  size?: number;
  className?: string;
}) {
  const { brand } = useBrand();
  const isDark = tone === "dark";
  // First letter of the brand name (or letter pair if the brand is short).
  // Keeps the mark legible for any data-provider name: S&P → S,
  // Bloomberg → B, Helix → H.
  const initial = brand.name.trim().charAt(0).toUpperCase() || "·";
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <span
        aria-hidden
        className={cn(
          "inline-flex items-center justify-center rounded-full font-semibold leading-none shrink-0",
          isDark
            ? "bg-white/15 text-white ring-1 ring-white/30"
            : "bg-[color:var(--brand-deep)] text-white",
        )}
        style={{
          width: size,
          height: size,
          fontSize: Math.max(11, Math.round(size * 0.5)),
        }}
      >
        {initial}
      </span>
      <span
        className={cn(
          "text-[18px] font-semibold tracking-tight leading-none",
          isDark ? "text-white" : "text-[color:var(--brand-deep)]",
        )}
      >
        {brand.name}
      </span>
    </div>
  );
}
