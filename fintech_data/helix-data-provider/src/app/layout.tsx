import type { Metadata, Viewport } from "next";
import { Roboto, Roboto_Mono } from "next/font/google";
import "./globals.css";
import { QueryProvider } from "@/providers/query-provider";
import { PersonaProvider } from "@/components/helix/persona-context";
import { BrandProvider } from "@/components/helix/brand-context";
import { HelixShell } from "@/components/helix/shell";

const roboto = Roboto({
  variable: "--font-roboto",
  weight: ["400", "500", "700"],
  subsets: ["latin"],
});

const robotoMono = Roboto_Mono({
  variable: "--font-roboto-mono",
  subsets: ["latin"],
});

// Mobile viewport. Next already defaults width=device-width/initial-scale=1;
// this adds the iOS Safari toolbar tint. (No viewport-fit=cover yet — that
// pushes content under the notch and needs safe-area insets everywhere.)
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#1F3FB0",
};

export const metadata: Metadata = {
  // Static fallback for SSR + the brief pre-hydration moment. The
  // BrandTitle client component below swaps this to the current brand's
  // name once React hydrates and BrandContext is available.
  title: "Data Platform",
  description: "Unified analytics workspace for financial data",
  openGraph: {
    title: "Data Platform",
    description: "Unified analytics workspace for financial data",
    images: [
      {
        url: "/og-image.svg",
        width: 1200,
        height: 630,
        alt: "Data Platform",
      },
    ],
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "Data Platform",
    description: "Unified analytics workspace for financial data",
    images: ["/og-image.svg"],
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning className="h-full">
      <body
        className={`${roboto.variable} ${robotoMono.variable} antialiased h-full overflow-hidden`}
      >
        <QueryProvider>
          <BrandProvider>
            <PersonaProvider>
              {/* HelixShell wraps every page at the LAYOUT level (not
                  per-page) so the topbar, left nav, and the persistent
                  Helix AI dock survive client-side navigations. Without
                  this, switching pages mid-thought would unmount the
                  dock and cancel any in-flight MAS stream. */}
              <HelixShell>{children}</HelixShell>
            </PersonaProvider>
          </BrandProvider>
        </QueryProvider>
      </body>
    </html>
  );
}
