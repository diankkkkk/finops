import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import path from 'node:path';

// HMR runs on a separate WebSocket. The Databricks Apps preview proxy does
// NOT forward that socket, so the browser logs "WebSocket closed without
// opened" as an unhandled rejection (caught by @vite/client and surfaced as
// preview-unhandledrejection in the proxy logs).
//
// `start.sh` always sets VITE_HMR_PORT (laptop + harness alike), so we can't
// use that as the signal. HMR is now opt-in: only enabled when DEV_ENABLE_HMR=1
// is explicitly set. Default is OFF, which is the correct behavior in every
// deployed/preview/production context and a tiny inconvenience (no live
// reload — but the page refresh button still works) for local laptop dev.
const HMR_ENABLED = process.env.DEV_ENABLE_HMR === '1';
const HMR_PORT = Number(process.env.VITE_HMR_PORT) || 0;
const HMR_CONFIG = HMR_ENABLED && HMR_PORT > 0 ? { port: HMR_PORT } : false;

// https://vite.dev/config/
export default defineConfig({
  root: __dirname,
  plugins: [react(), tailwindcss()],
  server: {
    middlewareMode: true,
    hmr: HMR_CONFIG,
  },
  build: {
    outDir: path.resolve(__dirname, './dist'),
    emptyOutDir: true,
  },
  optimizeDeps: {
    include: ['react', 'react-dom', 'react/jsx-dev-runtime', 'react/jsx-runtime', 'recharts'],
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
});
