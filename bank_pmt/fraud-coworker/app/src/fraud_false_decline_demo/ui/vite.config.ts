import { defineConfig } from "vite";

// Merged by apx into its inline Vite config (root = this directory).
// The kit ui package (@databricks/fins-coworker-ui, vendored tarball in app/vendor/) carries its own imports of react;
// dedupe so the kit components and the app share one React instance (two copies break hooks).
export default defineConfig({
  resolve: {
    dedupe: ["react", "react-dom"],
  },
});
