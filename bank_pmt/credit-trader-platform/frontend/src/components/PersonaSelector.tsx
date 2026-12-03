import { Persona } from "../api";

const OPTIONS: { id: Persona; label: string }[] = [
  { id: "head_of_credit", label: "Head of Credit" },
  { id: "credit_trader", label: "Credit Trader" },
  { id: "credit_sales", label: "Credit Sales" },
];

export function PersonaSelector({
  value,
  onChange,
}: {
  value: Persona;
  onChange: (p: Persona) => void;
}) {
  return (
    <div className="inline-flex rounded-full border border-terminal-border bg-terminal-card/60 p-1 gap-1">
      {OPTIONS.map((opt) => {
        const active = value === opt.id;
        return (
          <button
            key={opt.id}
            onClick={() => onChange(opt.id)}
            className={[
              "px-4 py-1.5 rounded-full text-xs font-semibold tracking-wide transition-colors duration-200",
              active
                ? "bg-accent-primary text-white"
                : "text-gray-400 hover:text-gray-100",
            ].join(" ")}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
