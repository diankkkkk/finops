import { defineConfig } from 'vite'

// React 19: use esbuild's AUTOMATIC JSX runtime so components need no `import
// React`. The classic factory (React.createElement) requires React in scope in
// every file; the components don't import it, which crashed at runtime with
// "React is not defined" and blanked the page. Automatic runtime injects the
// jsx helpers from react/jsx-runtime itself — no per-file import, no crash.
export default defineConfig({
  esbuild: {
    jsx: 'automatic',
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    minify: 'esbuild',
  },
  server: {
    port: 5173,
    strictPort: false,
  },
})
