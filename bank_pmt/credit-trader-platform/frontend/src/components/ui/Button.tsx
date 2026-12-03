import { ButtonHTMLAttributes, forwardRef } from "react";

type Variant = "primary" | "secondary" | "ghost";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: "sm" | "md";
};

const variantClass: Record<Variant, string> = {
  primary:
    "bg-accent-primary text-white hover:glow-blue border border-transparent",
  secondary:
    "border border-accent-primary/30 text-accent-primary hover:border-accent-primary/60 bg-transparent",
  ghost: "text-gray-300 hover:text-gray-100 bg-transparent border border-transparent",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", size = "md", className = "", children, ...rest },
  ref
) {
  const base =
    "inline-flex items-center justify-center rounded-lg font-medium transition-all duration-200 focus:outline-none disabled:opacity-30 disabled:pointer-events-none";
  const sz = size === "sm" ? "px-3 py-1.5 text-xs" : "px-4 py-2 text-sm";
  return (
    <button
      ref={ref}
      className={`${base} ${sz} ${variantClass[variant]} ${className}`.trim()}
      {...rest}
    >
      {children}
    </button>
  );
});
