import { HTMLAttributes } from "react";

export type BadgeVariant =
  | "success"
  | "loss"
  | "warning"
  | "info"
  | "buy"
  | "sell"
  | "default";

const variantClass: Record<BadgeVariant, string> = {
  success: "bg-accent-profit/15 text-accent-profit border-accent-profit/25",
  loss: "bg-accent-loss/15 text-accent-loss border-accent-loss/25",
  warning: "bg-accent-warning/15 text-accent-warning border-accent-warning/25",
  info: "bg-accent-cyan/15 text-accent-cyan border-accent-cyan/25",
  buy: "bg-accent-buy/15 text-accent-buy border-accent-buy/25",
  sell: "bg-accent-sell/15 text-accent-sell border-accent-sell/25",
  default: "bg-gray-500/15 text-gray-300 border-gray-500/20",
};

type BadgeProps = HTMLAttributes<HTMLSpanElement> & {
  variant?: BadgeVariant;
};

export function Badge({
  variant = "default",
  className = "",
  children,
  ...rest
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold uppercase tracking-wider border ${variantClass[variant]} ${className}`.trim()}
      {...rest}
    >
      {children}
    </span>
  );
}
