import type { Config } from 'tailwindcss'

const config: Config = {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        // ── Databricks brand palette ─────────────────────────────────────
        // From Databricks brand guidelines:
        //   red  = #FF3621  (the "Databricks red" — primary accent)
        //   dark = #1B1B2F  (dark navy/charcoal — primary background)
        //   blue = #0078D4  (Databricks blue — secondary accent)
        // Plus readable text colors for use on dark surfaces.
        databricks: {
          red:    '#FF3621',
          dark:   '#1B1B2F',
          blue:   '#0078D4',
          orange: '#FFA500',
          navy:   '#0B2545',  // existing app dark — kept for compatibility
        },
        // High-contrast text colors for use on dark navy / dark databricks bgs
        ondark: {
          primary: '#FFFFFF',  // primary headings / key values
          label:   '#E2E8F0',  // section labels (was text-blue-300/60 — unreadable)
          body:    '#CBD5E1',  // secondary body text
          muted:   '#94A3B8',  // intentionally muted but still readable
        },
        sidebar: {
          bg: '#0B2545',
          text: '#8BA3BF',
          active: '#FFFFFF',
          hover: 'rgba(255,255,255,0.08)',
          border: '#143460',
        },
        brand: {
          primary: '#0066B3',
          danger: '#B91C1C',
          success: '#15803D',
          warning: '#B45309',
          muted: '#64748B',
        },
        barra: {
          bg: '#F0F4F8',
          panel: '#FFFFFF',
          border: '#CBD5E1',
          navy: '#0B2545',
          blue: '#0066B3',
          lightblue: '#E8F1FA',
          market: '#003C71',
          style: '#0066B3',
          sector: '#4A90D9',
          country: '#6BA8E5',
          currency: '#8EC4F0',
          specific: '#94A3B8',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
}

export default config
