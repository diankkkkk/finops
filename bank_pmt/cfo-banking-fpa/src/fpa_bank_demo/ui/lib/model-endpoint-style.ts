export type ModelMeta = {
  model: string;
  label: string;
  short: string;
  chipClass: string;
  iconClass: string;
};

export const ENDPOINT_TO_MODEL: Record<string, ModelMeta> = {
  "fpa-bank-nco-forecast": {
    model: "nco_forecast",
    label: "NCO model",
    short: "NCO",
    chipClass:
      "border-violet-500/40 bg-violet-500/10 text-violet-800 hover:bg-violet-500/20 dark:text-violet-200",
    iconClass: "text-violet-700 dark:text-violet-300",
  },
  "fpa-bank-nim-forecast": {
    model: "nim_forecast",
    label: "NIM model",
    short: "NIM",
    chipClass:
      "border-teal-500/40 bg-teal-500/10 text-teal-800 hover:bg-teal-500/20 dark:text-teal-200",
    iconClass: "text-teal-700 dark:text-teal-300",
  },
  "fpa-bank-acquisition-forecast": {
    model: "acquisition_forecast",
    label: "Acquisition model",
    short: "Acquisition",
    chipClass:
      "border-sky-500/40 bg-sky-500/10 text-sky-800 hover:bg-sky-500/20 dark:text-sky-200",
    iconClass: "text-sky-700 dark:text-sky-300",
  },
  "fpa-bank-spend-forecast": {
    model: "spend_forecast",
    label: "Spend model",
    short: "Spend",
    chipClass:
      "border-amber-500/40 bg-amber-500/10 text-amber-800 hover:bg-amber-500/20 dark:text-amber-200",
    iconClass: "text-amber-700 dark:text-amber-300",
  },
  "fpa-bank-rewards-forecast": {
    model: "rewards_forecast",
    label: "Rewards model",
    short: "Rewards",
    chipClass:
      "border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-800 hover:bg-fuchsia-500/20 dark:text-fuchsia-200",
    iconClass: "text-fuchsia-700 dark:text-fuchsia-300",
  },
};

export function parseModelEndpoint(variance_why: string | null | undefined): string | null {
  if (!variance_why) return null;
  const m = variance_why.match(/via\s+(fpa-bank-[a-z-]+)/i);
  return m ? m[1] : null;
}
