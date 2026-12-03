import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { TanStackRouterVite } from "@tanstack/router-plugin/vite";
import path from "path";
import { fileURLToPath } from "url";

const configDir = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  plugins: [
    TanStackRouterVite({
      target: "react",
      autoCodeSplitting: true,
      routesDirectory: "./routes",
      generatedRouteTree: "./types/routeTree.gen.ts",
    }),
    react(),
    tailwindcss(),
  ],
  root: "ui-src",
  resolve: { alias: { "@": path.resolve(configDir, "ui-src") } },
  define: { __APP_NAME__: JSON.stringify("Agent Ledger") },
  build: {
    outDir: path.resolve(configDir, "agent_ledger/__dist__"),
    emptyOutDir: true,
  },
});
