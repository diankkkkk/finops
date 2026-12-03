/**
 * Centralized color palette for the Summit Harbor Fund Operations Hub.
 * The "acorn-*" Tailwind color key is re-themed to this plum + gold palette.
 */

// Primary gradient: violet → gold → teal, tuned for legibility on white (6 stops)
export const BRAND_GRADIENT = [
  '#7c3aed', // violet (primary brand accent)
  '#a78bfa', // light violet
  '#e0a92e', // gold accent
  '#0d9488', // teal
  '#0ea5e9', // sky
  '#db2777', // magenta
];

// Extended gradient for charts needing 8+ categories
export const EXTENDED_GRADIENT = [
  '#7c3aed', '#a78bfa', '#e0a92e', '#0d9488',
  '#0ea5e9', '#db2777', '#6d28d9', '#c026d3',
];

// Semantic colors — tuned for legibility on the light canvas
export const POSITIVE_COLOR = '#16a34a';   // green-600
export const NEGATIVE_COLOR = '#dc2626';   // red-600
export const WARNING_COLOR = '#d97706';    // amber-600
export const NEUTRAL_COLOR = '#64748b';    // slate-500

// Reconciliation status colors (light-legible)
export const STATUS_COLORS: Record<string, string> = {
  clean: '#16a34a',
  breaks_open: '#d97706',
  escalated: '#dc2626',
};

// Break-type identity colors (violet/gold/teal family, tuned for light)
export const BREAK_TYPE_COLORS: Record<string, string> = {
  pricing: '#7c3aed',
  position: '#a78bfa',
  cash: '#0d9488',
  corporate_action: '#e0a92e',
};

// Strategy identity colors
export const STRATEGY_COLORS: Record<string, string> = {
  'Global Equity': '#6d28d9',
  'Long/Short Equity': '#7c3aed',
  'Private Credit': '#5b21b6',
  'Distressed Debt': '#a78bfa',
  'Real Estate': '#0d9488',
  'Infrastructure': '#0ea5e9',
  'Multi-Strategy': '#b7791f',
  'Buyout': '#8b5cf6',
  'Growth Equity': '#c026d3',
  'Emerging Market Debt': '#e0a92e',
  'Investment Grade': '#14b8a6',
  'Event-Driven': '#db2777',
};

export function gradientColor(index: number, palette = BRAND_GRADIENT): string {
  return palette[index % palette.length];
}

// Chart series accent colors (tuned for the light canvas)
export const SERIES_BLUE = '#7c3aed';   // primary (violet) — name kept for compatibility
export const SERIES_TEAL = '#0d9488';
export const SERIES_AMBER = '#e0a92e';  // gold

// Chart axis/grid colors for the light theme
export const GRID_COLOR = '#e5e7eb';
export const AXIS_TICK_COLOR = '#64748b';
