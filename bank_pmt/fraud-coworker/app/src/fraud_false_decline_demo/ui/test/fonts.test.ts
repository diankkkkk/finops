// Self-hosted fonts (certify 2, first load). The kit's console.css opens with an @import from fonts.googleapis.com, which
// blocks first paint and goes cross-origin. The Fraud shell imports the kit's two partials instead of the barrel, and ships
// DM Sans and DM Mono from @fontsource (OFL-1.1) with the weights the screens use.
import { readFileSync, existsSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

const UI = resolve(__dirname, "..");
const APP = resolve(UI, "../../..");
const read = (p: string) => readFileSync(p, "utf8");
const KIT_STYLES = resolve(APP, "node_modules/@databricks/fins-coworker-ui/src/styles");

describe("self-hosted fonts", () => {
  it("nothing the shell loads imports a remote font stylesheet", () => {
    const main = read(resolve(UI, "main.tsx"));
    const html = read(resolve(UI, "index.html"));
    const globals = read(resolve(UI, "styles/globals.css"));
    expect(main).not.toMatch(/fins-coworker-ui\/styles\/console\.css/);
    for (const f of ["console-tokens.css", "console-components.css"]) {
      expect(read(resolve(KIT_STYLES, f))).not.toMatch(/fonts\.googleapis\.com|@import/);
    }
    for (const src of [main, html, globals]) expect(src).not.toMatch(/fonts\.googleapis\.com|fonts\.gstatic\.com/);
  });

  it("loads the kit's partials in the barrel's order, so the kit's styles still arrive", () => {
    const main = read(resolve(UI, "main.tsx"));
    const tokens = main.indexOf("fins-coworker-ui/styles/console-tokens.css");
    const components = main.indexOf("fins-coworker-ui/styles/console-components.css");
    const globals = main.indexOf("@/styles/globals.css");
    expect(tokens).toBeGreaterThan(-1);
    expect(components).toBeGreaterThan(tokens);
    expect(globals).toBeGreaterThan(components);
  });

  it("imports DM Sans and DM Mono from @fontsource at the weights the screens use", () => {
    const main = read(resolve(UI, "main.tsx"));
    for (const w of [400, 500, 600, 700]) expect(main).toContain(`@fontsource/dm-sans/${w}.css`);
    for (const w of [400, 500]) expect(main).toContain(`@fontsource/dm-mono/${w}.css`);
    // Weights outside the shipped set: the kit's 800 rules fall back to 700, as the Google request did.
    expect(main).not.toMatch(/dm-sans\/800\.css/);
  });

  it("the shipped faces use font-display: swap", () => {
    for (const f of ["@fontsource/dm-sans/400.css", "@fontsource/dm-mono/400.css"]) {
      const css = read(resolve(APP, "node_modules", f));
      expect(css).toMatch(/font-display:\s*swap/);
    }
    expect(existsSync(resolve(APP, "node_modules/@fontsource/dm-sans/files/dm-sans-latin-400-normal.woff2"))).toBe(true);
  });

  it("preloads the main text weight as a same-origin woff2 with crossorigin", () => {
    const html = read(resolve(UI, "index.html"));
    const link = html.match(/<link[^>]*rel="preload"[^>]*>/)?.[0] ?? "";
    expect(link).toMatch(/as="font"/);
    expect(link).toMatch(/type="font\/woff2"/);
    expect(link).toMatch(/crossorigin/);
    expect(link).toMatch(/dm-sans-latin-400-normal\.woff2/);
  });
});
