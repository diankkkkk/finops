"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Compass, Home } from "lucide-react";

/**
 * Helix 404. Replaces the upstream Firefly Analytics scaffold's purple/pink
 * gradient page — that was leftover branding and visually clashed with the
 * rest of the app. This one uses the brand-topbar accent + slate palette so
 * it reads as part of Helix.
 */
export default function NotFound() {
  const router = useRouter();

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50">
      <div className="max-w-lg mx-auto px-8 text-center">
        <div className="mb-6 flex justify-center">
          <div className="h-16 w-16 rounded-full inline-flex items-center justify-center bg-[color:var(--brand-topbar)]/10 text-[color:var(--brand-topbar)]">
            <Compass className="h-8 w-8" />
          </div>
        </div>

        <div className="mb-2">
          <span className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
            404
          </span>
        </div>
        <h1 className="text-2xl font-semibold text-slate-900 mb-2">
          We can&apos;t find that page
        </h1>
        <p className="text-[13.5px] text-slate-600 leading-relaxed mb-8">
          The URL doesn&apos;t match anything in the Helix catalog. It may have
          moved, or the dataset / model you were looking for isn&apos;t part of
          your subscription.
        </p>

        <div className="flex flex-col sm:flex-row gap-2 justify-center items-stretch sm:items-center">
          <Link
            href="/"
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-md text-[12.5px] font-medium text-white bg-[color:var(--brand-topbar)] hover:opacity-90 transition-opacity"
          >
            <Home className="h-3.5 w-3.5" />
            Go to Home
          </Link>
          <button
            type="button"
            onClick={() => router.back()}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-md text-[12.5px] font-medium text-slate-700 bg-white border border-slate-300 hover:bg-slate-50 transition-colors"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Go Back
          </button>
        </div>

        <div className="mt-10 text-[11px] text-slate-400">
          If you arrived here from a saved link, it may be worth re-running the
          search at{" "}
          <Link
            href="/products"
            className="text-[color:var(--brand-topbar)] hover:underline"
          >
            /products
          </Link>
          .
        </div>
      </div>
    </div>
  );
}
