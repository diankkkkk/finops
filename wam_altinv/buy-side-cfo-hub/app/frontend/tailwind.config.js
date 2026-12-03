/** Tailwind config — seeded from DESIGN_SYSTEM.md (extracted from the FundOps portal). */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        brand: { DEFAULT: '#7C3AED', 700: '#6D28D9', 800: '#5B21B6', 200: '#DDD6FE', 100: '#EDE9FE', 50: '#F5F3FF' },
        ink: { DEFAULT: '#111827', 800: '#1F2937', 700: '#374151', 600: '#4B5563', 500: '#6B7280', 400: '#9CA3AF', 200: '#E5E7EB' },
        surface: '#FFFFFF',
        canvas: '#F6F7F9',
        hair: '#E5E7EB',
        pos: '#16A34A',
        neg: '#DC2626',
        warn: '#D97706',
        tan: { DEFAULT: '#8B6F47', 100: '#EDE7DE' },
      },
      fontFamily: {
        sans: ['Inter', '-apple-system', 'system-ui', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Monaco', 'Consolas', 'monospace'],
      },
      borderRadius: { card: '12px', ctl: '8px' },
      boxShadow: { card: '0 1px 2px 0 rgba(16,24,40,0.06), 0 1px 3px 0 rgba(16,24,40,0.05)' },
    },
  },
  plugins: [],
}
