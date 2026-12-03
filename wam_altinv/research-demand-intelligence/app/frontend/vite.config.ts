import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'

// jsPDF optionally dynamic-imports these for its .html() path, which we never use.
// Alias them to an empty stub so they aren't bundled (smaller build + no
// minified-code false positives in secret scanners).
const emptyModule = fileURLToPath(new URL('./src/empty-module.ts', import.meta.url))

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      html2canvas: emptyModule,
      canvg: emptyModule,
      dompurify: emptyModule,
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8077',
        changeOrigin: true,
      },
    },
  },
})
