/**
 * Library / research design system — shared across Submit (Intake), Sanitize
 * (Operations) and Discover (Analytics).
 *
 * A warm "digital card catalog" look, not a SaaS admin dashboard. Two rules:
 *   1. Flat surfaces only — hairline borders, never drop shadows.
 *   2. Color encodes meaning, never decoration:
 *        AMBER = the single accent (search, primary CTAs, volume/reuse series)
 *        SAGE  = secondary data series (type/category)
 *        TAUPE = tertiary (people)
 *      Bars measuring the same thing rank themselves by varying the OPACITY of
 *      one hue — they never rainbow-cycle across unrelated series.
 */
export const PAL = {
  paper: '#F7F5F0', // page background — warm, not grey
  navy: '#1A2B4C', // primary text / headings
  amber: '#C9622C', // single accent — search, CTAs, volume series
  sage: '#5B7A6D', // secondary data series (type/category)
  taupe: '#8B6F47', // tertiary (people)
  border: '#D8D5CA', // hairline borders
  muted: '#6B7280', // labels, captions
  surface: '#FFFFFF', // cards on the paper background
  track: '#EAE7DD', // progress / bar tracks
} as const;

// Serif stack for headings + big stat numbers (uses the app's loaded Fraunces).
export const SERIF = "var(--font-display, 'Fraunces', Georgia, serif)";

// A hairline border — the ONLY way surfaces are separated (no shadows).
export const hairline = `0.5px solid ${PAL.border}`;

// Opacity ramp so bars in one hue rank themselves: max value → full opacity,
// smaller values proportionally lighter (floor 0.4 so the smallest stays legible).
export const rampOpacity = (value: number, max: number) =>
  max <= 0 ? 1 : 0.4 + 0.6 * (value / max);

// A translucent amber wash for the "active / selected" state of a control.
export const amberWash = (pct = 8) => `color-mix(in srgb, ${PAL.amber} ${pct}%, transparent)`;
// The same, laid over the white surface (for filled selected cards).
export const amberSurface = (pct = 8) => `color-mix(in srgb, ${PAL.amber} ${pct}%, #FFFFFF)`;
