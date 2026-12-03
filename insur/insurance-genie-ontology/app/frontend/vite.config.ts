import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: { outDir: "dist", sourcemap: false },
  // Local dev proxies the API to the FastAPI process so the frontend can be driven
  // against live workspace data without deploying.
  server: { proxy: { "/api": "http://127.0.0.1:8777" } },
});
