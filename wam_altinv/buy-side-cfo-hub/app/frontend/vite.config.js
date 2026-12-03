import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev server proxies /api to the local FastAPI backend (port 8000).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': 'http://localhost:8000' },
  },
  // Output to 'static' (NOT 'dist') — the Databricks Apps SDK upload_folder() excludes
  // dist/, which would ship the app with no built frontend.
  build: { outDir: 'static', emptyOutDir: true },
})
