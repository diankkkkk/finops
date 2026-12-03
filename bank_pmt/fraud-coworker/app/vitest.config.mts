import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const uiRoot = path.resolve(__dirname, "src/fraud_false_decline_demo/ui");

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": uiRoot },
    dedupe: ["react", "react-dom"],
  },
  test: {
    environment: "jsdom",
    globals: true,
    root: uiRoot,
    include: ["**/*.test.tsx", "**/*.test.ts"],
    setupFiles: [path.join(uiRoot, "test/setup.ts")],
    css: false,
    // The kit ui package ships JSX source; vitest must transform it rather than hand it to node.
    server: { deps: { inline: [/@databricks\/fins-coworker-ui/] } },
    testTimeout: 20000,
  },
});
