/** App shell: masthead, tab routing, and a one-line orientation per surface.
 *
 * Tab order is the demo's narrative, left to right — "0 to 60". It opens on the concept (Why
 * Ontology), drops into the concrete problem (Six Answers), builds the solution (Maturity Ladder),
 * shows the payoff (Genie A/B), then the artifacts and the program view. The first four tabs are the
 * spine of a 5-10 minute drive; everything right of them is depth for questions.
 *
 * The synthetic-data disclaimer moved from a loud banner into a quiet masthead note — still present
 * (NFR-05 / ADR-0004: a branded app showing loss ratios must say it's illustrative) but no longer
 * shouting on every screen, since the audience already knows the data is generated.
 */
import { useState } from "react";
import { WhoAmI, useApi } from "./api";
import Ladder from "./components/Ladder";
import Roulette from "./components/Roulette";
import Explainer from "./components/Explainer";
import Background from "./components/Background";
import AssetLinks from "./components/AssetLinks";
import { Domains, GenieAb, MetricViews, Pages, Scorecard, Trust } from "./components/Surfaces";

// Narrative order. `hint` is the one-line "what you're looking at" shown under the tab bar for
// anyone new to the ontology idea. `spine` marks the four tabs that carry a short demo.
const TABS = [
  { id: "explainer", label: "Why Ontology", spine: true, el: <Explainer />,
    hint: "The idea in plain terms: what a data ontology is, and why an AI needs one that a BI dashboard never did." },
  { id: "roulette", label: "The Problem", spine: true, el: <Roulette />,
    hint: "One question — “what's our loss ratio?” — has six defensible answers from the same data. This is what breaks AI you can't trust." },
  { id: "ladder", label: "The Fix", spine: true, el: <Ladder />,
    hint: "Add ontology one layer at a time and watch the answer climb from confidently-wrong to correct and governed." },
  { id: "ab", label: "Proof: Ask Genie", spine: true, el: <GenieAb />,
    hint: "The same question asked of a governed agent and an ungoverned one, side by side — both answers, both queries." },
  { id: "metrics", label: "Metric Views", el: <MetricViews />,
    hint: "The governed KPI layer: six loss-ratio bases as named measures, and deliberately no bare “loss_ratio”." },
  { id: "domains", label: "Domains", el: <Domains />,
    hint: "How the ontology is organized so an agent searches the right nine assets, not four hundred." },
  { id: "pages", label: "Pages", el: <Pages />,
    hint: "The governed definitions Genie One cites — the authoritative meaning of each business term." },
  { id: "trust", label: "Trust & Access", el: <Trust />,
    hint: "Certification, deprecation, and data masking — governance that survives the AI layer." },
  { id: "score", label: "Ontology Health", el: <Scorecard />,
    hint: "The program view: coverage across all 20 ontology components, and the data-validation gate." },
  { id: "background", label: "Background", el: <Background />,
    hint: "New here? Every insurance term and acronym explained, and the whole architecture bottom to top." },
];

export default function App() {
  const [tab, setTab] = useState("explainer");
  const { data: me } = useApi<WhoAmI>("/api/whoami");
  const idx = Math.max(0, TABS.findIndex((t) => t.id === tab));
  const active = TABS[idx];

  return (
    <div className="app">
      <header className="masthead">
        <div>
          <div className="wordmark">Acme Mutual · P&amp;C Genie Ontology</div>
          <div className="tagline">
            The one question: <em>“what was our loss ratio?”</em> — one governed answer.
          </div>
        </div>
        <div className="spacer" />
        <div className="sub" style={{ textAlign: "right" }}>
          <div className="synthetic-note">Illustrative synthetic data · not actuarial work product</div>
          {me?.user && <div className="synthetic-note" style={{ opacity: 0.85 }}>{me.user}</div>}
          <AssetLinks />
        </div>
      </header>

      <nav className="tabs" role="tablist" aria-label="Demo flow, left to right">
        {TABS.map((t, i) => (
          <button key={t.id} className="tab" role="tab" aria-selected={t.id === tab}
                  onClick={() => setTab(t.id)}>
            <span className="tab-step">{i + 1}</span>
            {t.label}
          </button>
        ))}
      </nav>

      {active.hint && (
        <div className="orient">
          <span className="orient-step">{idx + 1} / {TABS.length}</span>
          {active.hint}
        </div>
      )}

      <main role="tabpanel">{active.el}</main>
    </div>
  );
}
