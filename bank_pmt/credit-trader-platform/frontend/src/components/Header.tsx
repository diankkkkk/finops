import { Persona } from "../api";
import { PersonaSelector } from "./PersonaSelector";
import { DatabricksLinks } from "./DatabricksLinks";

const PERSONA_LABEL: Record<Persona, string> = {
  head_of_credit: "Head of Credit",
  credit_trader: "Credit Trader",
  credit_sales: "Credit Sales",
};

// Display-only label per persona. The non-head personas mirror
// TRADER_BY_PERSONA in server/config.py so the header matches the data
// scope; head_of_credit is desk-wide but still shows the desk head's name.
const PERSONA_TRADER: Record<Persona, string | null> = {
  head_of_credit: "David L.",
  credit_trader: "Sarah M.",
  credit_sales: "Marcus T.",
};

export function Header({
  persona,
  onPersonaChange,
}: {
  persona: Persona;
  onPersonaChange: (p: Persona) => void;
}) {
  return (
    <header className="border-b border-terminal-border bg-terminal-bg/95 backdrop-blur sticky top-0 z-30">
      <div className="px-6 py-4 flex items-center justify-between gap-6">
        <div className="flex flex-col leading-tight">
          <h1 className="font-display text-2xl font-extrabold tracking-wide text-white">
            {PERSONA_LABEL[persona]}
            {PERSONA_TRADER[persona] && (
              <span className="text-gray-400 font-normal text-xl ml-2">
                · {PERSONA_TRADER[persona]}
              </span>
            )}
          </h1>
          <span className="text-[11px] uppercase tracking-widest text-gray-500">
            Credit RFQ Intelligence Agent
          </span>
        </div>
        <div className="flex items-center gap-3">
          <DatabricksLinks />
          <PersonaSelector value={persona} onChange={onPersonaChange} />
        </div>
      </div>
    </header>
  );
}
