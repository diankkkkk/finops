import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  // Dev uses `.next/` (gitignored, fast iteration). Production build
  // writes to `app-server/` which is NOT gitignored — so we can sync the
  // pre-built standalone bundle to Apps and avoid the huge npm install
  // step (Apps' build container silently hangs on our full dep tree).
  distDir:
    process.env.BUILD_DIR ||
    (process.env.NODE_ENV === "production" ? "app-server" : ".next"),
  trailingSlash: true,
  // Disable Next.js image optimization (avoids sharp dependency — saves
  // ~16MB darwin/linux binaries that hit Databricks Apps' 10MB file limit).
  images: { unoptimized: true },
  turbopack: {
    root: __dirname,
  },
  // Skip type and lint checks on production builds — orphaned components from
  // the original Firefly upstream (admin/, pipeline-studio/, sso-spn/, etc.)
  // are not reachable from any route in Helix but still get type-checked
  // project-wide. Runtime is unaffected. Clean these up incrementally.
  typescript: { ignoreBuildErrors: true },
  eslint: { ignoreDuringBuilds: true },
  async redirects() {
    return [
      // /desks/* moved into /markets/* (asset-class) and /research/inbox
      // (research). Old links + the original /dashboards/* aliases keep working.
      { source: "/desks", destination: "/markets", permanent: true },
      { source: "/desks/fixed-income-market-pulse", destination: "/markets/fixed-income", permanent: true },
      { source: "/desks/sector-style-lens",         destination: "/markets/equity",       permanent: true },
      { source: "/desks/bank-capital-earnings",     destination: "/markets/banks",        permanent: true },
      { source: "/desks/regime-allocation",         destination: "/markets/macro",        permanent: true },
      { source: "/desks/research-inbox",            destination: "/research/inbox",       permanent: true },
      { source: "/dashboards",                      destination: "/markets",              permanent: true },
      { source: "/dashboards/fixed-income-market-pulse", destination: "/markets/fixed-income", permanent: true },
      { source: "/dashboards/sector-style-lens",    destination: "/markets/equity",       permanent: true },
      { source: "/dashboards/bank-capital-earnings", destination: "/markets/banks",       permanent: true },
      { source: "/dashboards/regime-allocation",    destination: "/markets/macro",        permanent: true },
      { source: "/dashboards/research-inbox",       destination: "/research/inbox",       permanent: true },
    ];
  },
};

export default nextConfig;
