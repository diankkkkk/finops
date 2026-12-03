/**
 * Brand customization — demo-time reskin knobs.
 *
 * The Demo Setup gear in the topbar lets the presenter swap the app's name
 * (used in the wordmark + document title) and accent color (drives the topbar
 * background + light-bg wordmark color). Persisted to localStorage so a
 * customized demo survives reload.
 *
 * Defaults match the original "Helix" Royal Blue look.
 */

export type BrandPreset = {
  id: string;
  label: string;
  /** Topbar background — applied as --brand-topbar. */
  accent: string;
  /** Wordmark text color on light backgrounds — applied as --brand-deep. */
  deep: string;
};

/** One-click color schemes. Each pairs a saturated accent with a deep tonal partner. */
export const BRAND_PRESETS: BrandPreset[] = [
  { id: "royal-blue", label: "Royal Blue", accent: "#1F3FB0", deep: "#0F1B3D" },
  { id: "crimson",    label: "Crimson",    accent: "#B91C1C", deep: "#3B0A0A" },
  { id: "emerald",    label: "Emerald",    accent: "#047857", deep: "#053024" },
  { id: "slate",      label: "Slate",      accent: "#334155", deep: "#0F172A" },
  { id: "plum",       label: "Plum",       accent: "#7E22CE", deep: "#2A0A4A" },
  { id: "amber",      label: "Amber",      accent: "#B45309", deep: "#3A2008" },
];

export type Brand = {
  name: string;
  accent: string;
  deep: string;
};

export const DEFAULT_BRAND: Brand = {
  name: "Helix",
  accent: BRAND_PRESETS[0].accent,
  deep: BRAND_PRESETS[0].deep,
};

/** Find a preset by accent color (used to highlight the active chip). */
export function presetForAccent(accent: string): BrandPreset | undefined {
  return BRAND_PRESETS.find((p) => p.accent.toLowerCase() === accent.toLowerCase());
}
