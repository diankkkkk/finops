/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        // "acorn" is the brand color key — violet, darkened for legibility on white.
        acorn: {
          50: '#f5f3ff',   // lightest violet tint (subtle fills / active nav bg)
          100: '#ede9fe',
          200: '#ddd6fe',
          300: '#c4b5fd',
          400: '#a78bfa',
          500: '#7c3aed',  // primary accent on white (legible)
          600: '#6d28d9',
          700: '#5b21b6',  // violet text on white
          800: '#4c1d95',
          900: '#3b0f78',
          950: '#2e1065',  // deepest violet
        },
        // Gold accent (executive)
        gold: {
          400: '#f7d774',
          500: '#e0a92e',  // legible gold on white
          600: '#b7791f',
        },
        // Light executive surfaces
        ink: '#ffffff',        // sidebar / header (white)
        canvas: '#f6f7f9',     // page background (light gray)
        surface: '#ffffff',    // cards
        elevated: '#f9fafb',   // elevated cards / hovers / dropdowns
        hairline: '#e5e7eb',   // borders on light
        // Natural neutral "gray" scale — light theme. The ~250 existing
        // text-gray-*/bg-gray-* call sites read correctly on the light canvas.
        // (Semantic red/amber/green are untouched.)
        gray: {
          50: '#f8fafc',
          100: '#f1f5f9',
          200: '#e5e7eb',  // borders
          300: '#d1d5db',  // dividers
          400: '#9ca3af',  // subtle/muted text
          500: '#6b7280',  // secondary text
          600: '#4b5563',  // body text (secondary)
          700: '#374151',  // body text
          800: '#1f2937',  // strong text
          900: '#111827',  // primary/heading text
          950: '#030712',
        },
      },
    },
  },
  plugins: [],
};
