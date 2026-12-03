import { HTMLAttributes, forwardRef } from "react";

type CardProps = HTMLAttributes<HTMLDivElement> & {
  padded?: boolean;
};

export const Card = forwardRef<HTMLDivElement, CardProps>(function Card(
  { className = "", padded = true, children, ...rest },
  ref
) {
  const base = "rounded-lg border border-terminal-border bg-terminal-card";
  const pad = padded ? "p-4" : "";
  return (
    <div ref={ref} className={`${base} ${pad} ${className}`.trim()} {...rest}>
      {children}
    </div>
  );
});
