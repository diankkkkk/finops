import { useEffect } from "react";
import { X, ChevronLeft, ChevronRight, Compass, MousePointerClick } from "lucide-react";

/** Level-1 guided tour: a slim bottom bar that drives the active scene and shows
 *  the talk track. Present but not a standout — opt-in from the header, dismissable
 *  at any step. The viewer still clicks the real buttons when a step prompts them.
 *
 *  Steps are scene-level (they set `active`); no auto-actions or spotlights (that
 *  would be Level 2). One to two sentences each; the whole tour is ~2-3 minutes. */
export type TourStep = { scene: string; title: string; body: string; cue?: string; target?: string };

export const STEPS: TourStep[] = [
  {
    scene: "monitor",
    title: "Why this matters now",
    body: "Meridian sends bespoke quarterly reports to hundreds of LPs, each with different templates, fee terms, and disclosures. As of this year that runs under the new ILPA Reporting Template v2.0. The question is not 'can you produce the report,' it is 'can you prove every LP's is correct and honors their side letter, at scale.'",
    cue: "One firm, one fund, one quarter. Let's follow a single LP.",
  },
  {
    scene: "monitor",
    title: "Caught before it goes out",
    body: "This is the IR analyst's desk at quarter-end, the seat you are in right now. Names are masked by Unity Catalog governance, not the UI. Two of fifty-seven accounts are flagged before anything is sent. Open Ontario Teachers' Trust: the fee charged does not match what their side letter entitles them to under the MFN clause, about 1.6M this quarter. The model shows its work.",
    cue: "Click the top queue row to see the finding.",
    target: '[data-tour="queue-row-0"]',
  },
  {
    scene: "assembly",
    title: "The report assembles itself",
    body: "Two weeks of analyst work in seconds. Four agents run in parallel: side letter, capital account, format, regulatory. The bars overlap because the work genuinely runs at once. On the left is the raw side-letter PDF; on the right, the same terms as structured data the platform reads automatically. That is what makes bespoke scale.",
    cue: "Press 'Assemble quarterly report,' then look at the before/after panels.",
    target: '[data-tour="assemble-btn"]',
  },
  {
    scene: "assembly",
    title: "An agent that knows when to stop",
    body: "Switch the account to Alpine Family Office and assemble again. When the terms are genuinely ambiguous the agent does not guess. It stops, routes to human review, and names the clause it could not resolve. For a regulated business, an agent that escalates is worth more than one that always has an answer.",
    cue: "Change the dropdown to Alpine Family Office and re-run.",
    target: '[data-tour="account-select"]',
  },
  {
    scene: "approval",
    title: "Signed, and provable",
    body: "Until now you have been the IR analyst who assembled this. Approval is a different person: switch the seat to the CFO and their row lights up. The CFO does not touch the pipeline, they review and sign. Four eyes means two named roles on the record, not one person clicking twice. The restatement diff is here too, 7.5M down to 5.95, next to two LPs in the same fund with near-identical performance but completely different reports.",
    cue: "Switch VIEWING AS from IR Analyst to CFO, and watch the CFO's approval row light up.",
    target: '[data-tour="compare"]',
  },
  {
    scene: "platform",
    title: "One governance layer",
    body: "Every number you saw traces back through here to the NAV, owned and governed by Fund Operations. One platform, one audit trail, source to signed report. The CFO's job shifts from managing pipelines to making decisions.",
    cue: "The lineage diagram terminates in the Fund Operations tables this app consumes.",
    target: '[data-tour="lineage"]',
  },
];

export default function Tour({
  step, setStep, onClose, onNavigate,
}: {
  step: number;
  setStep: (n: number) => void;
  onClose: () => void;
  onNavigate: (scene: string) => void;
}) {
  const s = STEPS[step];

  // each step drives the active scene
  useEffect(() => { onNavigate(s.scene); }, [step]);

  // keyboard: arrows advance, esc closes
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight" && step < STEPS.length - 1) setStep(step + 1);
      if (e.key === "ArrowLeft" && step > 0) setStep(step - 1);
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [step]);

  return (
    <div className="fixed bottom-0 left-64 right-0 z-30 bg-navy text-white border-t-2 border-lava shadow-2xl">
      <div className="max-w-5xl mx-auto px-6 py-4 flex items-start gap-4">
        <Compass size={18} className="text-lava mt-0.5 shrink-0" />
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold">{s.title}</span>
            <span className="mono text-[10px] text-slate-400">
              step {step + 1} of {STEPS.length}
            </span>
          </div>
          <p className="text-[12px] text-slate-200 mt-1 leading-relaxed">{s.body}</p>
          {s.cue && (
            <div className="mt-2 inline-flex items-center gap-2 bg-lava/15 border border-lava/40 rounded px-2.5 py-1">
              <MousePointerClick size={13} className="text-lava shrink-0" />
              <span className="text-[12px] font-bold text-white">{s.cue}</span>
            </div>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button onClick={() => setStep(Math.max(step - 1, 0))} disabled={step === 0}
            className="p-1.5 rounded hover:bg-white/10 disabled:opacity-30">
            <ChevronLeft size={16} />
          </button>
          <div className="flex gap-1">
            {STEPS.map((_, i) => (
              <button key={i} onClick={() => setStep(i)}
                className={`w-1.5 h-1.5 rounded-full ${i === step ? "bg-lava" : "bg-white/30"}`} />
            ))}
          </div>
          {step < STEPS.length - 1 ? (
            <button onClick={() => setStep(step + 1)}
              className="flex items-center gap-1 bg-lava text-white text-xs px-3 py-1.5 rounded">
              Next <ChevronRight size={14} />
            </button>
          ) : (
            <button onClick={onClose}
              className="bg-lava text-white text-xs px-3 py-1.5 rounded">Finish</button>
          )}
          <button onClick={onClose} className="p-1.5 rounded hover:bg-white/10 ml-1">
            <X size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}
