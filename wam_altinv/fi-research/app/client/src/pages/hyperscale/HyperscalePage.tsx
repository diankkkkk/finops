import { Link } from 'react-router';
import { ArrowRight } from 'lucide-react';

// Standalone full-screen presentation slide — the demo's opening/closing "scale
// without friction" frame. Lives OUTSIDE the sidebar Layout so it fills the screen.
// The SA opens here, clicks "Enter the demo →" into the app, and jumps back any
// time with the hidden hotkey (backtick `) wired up in App's Layout.
export function HyperscalePage() {
  return (
    <div className="relative flex h-screen w-full items-center justify-center overflow-hidden bg-white p-6 md:p-10">
      <img
        src="/hyperscale.png"
        alt="Databricks — scale without friction: run the governed Detect → Why → Forward → Decide loop across your entire book, continuously."
        className="max-h-full max-w-full object-contain"
      />

      {/* Enter the demo — the link into the main app the SA asked for. */}
      <Link
        to="/"
        className="group absolute bottom-8 right-8 inline-flex items-center gap-2 rounded-full bg-neutral-900 px-6 py-3 text-sm font-semibold text-white shadow-lg transition-all hover:bg-neutral-800 hover:shadow-xl"
      >
        Enter the demo
        <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
      </Link>
    </div>
  );
}
