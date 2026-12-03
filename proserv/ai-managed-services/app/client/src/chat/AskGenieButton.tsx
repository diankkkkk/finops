/**
 * Genie icon button (no background; Databricks-lava icon) placed next to section headers. Hover → "Ask about this"
 * tooltip; click → starts a NEW Ask Genie chat and sends `question` (built
 * by the caller from the section's live values — no canned conclusions).
 */
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@databricks/appkit-ui/react';
import { useId } from 'react';
import { dockController } from './dockController';

/** Databricks Genie mark — one large four-point spark with two small
 *  companion sparks, filled with Databricks lava (#FF3621 → #FF8A3D) so it
 *  reads on both light and dark backgrounds. */
export function GenieIcon({ className = 'size-4' }: { className?: string }) {
  const id = useId().replace(/:/g, '');
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden>
      <defs>
        <linearGradient id={`g${id}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#FF3621" />
          <stop offset="1" stopColor="#FF8A3D" />
        </linearGradient>
      </defs>
      <g fill={`url(#g${id})`}>
        <path d="M10 2.5c.4 3.9 2.1 5.6 6 6-3.9.4-5.6 2.1-6 6-.4-3.9-2.1-5.6-6-6 3.9-.4 5.6-2.1 6-6Z" />
        <path d="M17.5 12.5c.25 2.1 1.15 3 3.25 3.25-2.1.25-3 1.15-3.25 3.25-.25-2.1-1.15-3-3.25-3.25 2.1-.25 3-1.15 3.25-3.25Z" />
        <path d="M6.5 16.5c.17 1.4.78 2 2.17 2.17-1.4.17-2 .78-2.17 2.17-.17-1.4-.78-2-2.17-2.17 1.4-.17 2-.78 2.17-2.17Z" />
      </g>
    </svg>
  );
}

export function AskGenieButton({
  question,
  context,
  label = 'Ask about this',
  size = 'md',
  className = '',
}: {
  question: string;
  /** Hidden agent context (ids, persona, space, tool hint) — not shown. */
  context?: string;
  label?: string;
  size?: 'sm' | 'md';
  className?: string;
}) {
  const box = size === 'sm' ? 'size-6' : 'size-8';
  const icon = size === 'sm' ? 'size-[18px]' : 'size-[22px]';
  return (
    <TooltipProvider delayDuration={150}>
      <Tooltip>
        <TooltipTrigger asChild>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              dockController.newAndSend(question, context);
            }}
            aria-label={label}
            className={`inline-flex ${box} shrink-0 items-center justify-center rounded-full bg-transparent hover:bg-[#FF3621]/10 hover:scale-110 active:scale-100 transition-all align-middle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FF3621]/50 ${className}`}
          >
            <GenieIcon className={icon} />
          </button>
        </TooltipTrigger>
        <TooltipContent side="top">{label}</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
