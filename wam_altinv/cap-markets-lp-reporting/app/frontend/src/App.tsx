import { useEffect, useState } from "react";
import {
  LayoutDashboard, Bot, ShieldCheck, UserPlus, Cpu, ChevronDown, Compass,
} from "lucide-react";
import Scene2Monitor from "./scenes/Scene2Monitor";
import Scene3Assembly from "./scenes/Scene3Assembly";
import Scene4Approval from "./scenes/Scene4Approval";
import Scene1Onboarding from "./scenes/Scene1Onboarding";
import GlassBox from "./scenes/GlassBox";
import Tour from "./Tour";
import { get } from "./api";

type Health = { schema: string; period: string; hero_account: string; compare_account: string };

/** Nav mirrors the sibling awm-advisor app: dark sidebar, firm brand, use-case
 *  list, persona switcher pinned to the bottom, and a glass-box entry ("Tech
 *  Stack" there, "Platform" here). Scenes are listed in PRD order but were BUILT
 *  2 -> 3 -> 4 -> 1 by value. */
const NAV = [
  { id: "monitor", label: "Portfolio Monitoring", icon: LayoutDashboard, scene: "Scene 2" },
  { id: "assembly", label: "Agent Orchestration", icon: Bot, scene: "Scene 3" },
  { id: "approval", label: "Approval & Delivery", icon: ShieldCheck, scene: "Scene 4" },
  { id: "onboarding", label: "LP Onboarding", icon: UserPlus, scene: "Scene 1" },
  { id: "platform", label: "Platform", icon: Cpu, scene: "Glass box" },
];

const PERSONAS = [
  { id: "ir", label: "IR Analyst", name: "R. Okafor", role: "Fund Controller" },
  { id: "cfo", label: "CFO", name: "M. Halvorsen", role: "CFO" },
];

export default function App() {
  const [active, setActive] = useState("monitor");
  const [health, setHealth] = useState<Health | null>(null);
  const [persona, setPersona] = useState(PERSONAS[0]);
  const [open, setOpen] = useState(false);
  const [tourStep, setTourStep] = useState<number | null>(null);   // null = tour off

  useEffect(() => { get<Health>("/api/health").then(setHealth).catch(() => {}); }, []);

  const hero = health?.hero_account ?? "F08-LP02";
  const compare = health?.compare_account ?? "F08-LP07";

  return (
    <div className="flex min-h-screen">
      {/* sidebar */}
      <aside className="w-64 shrink-0 bg-navy text-white flex flex-col">
        <div className="px-5 py-6">
          <div className="text-[15px] font-bold tracking-wide">MERIDIAN</div>
          <div className="text-[10px] tracking-[0.18em] text-slate-400">WEALTH PARTNERS</div>
        </div>
        <nav className="flex-1">
          {NAV.map((n) => {
            const Icon = n.icon;
            const on = active === n.id;
            return (
              <button key={n.id} onClick={() => setActive(n.id)}
                className={`w-full flex items-center gap-3 px-5 py-3 text-left text-sm transition
                  ${on ? "bg-navy-light border-l-2 border-lava text-white" : "text-slate-300 hover:bg-navy-light/50"}`}>
                <Icon size={17} className={on ? "text-lava" : "text-slate-400"} />
                <span className="flex-1">{n.label}</span>
                <span className="mono text-[9px] text-slate-500">{n.scene}</span>
              </button>
            );
          })}
        </nav>
        {/* persona switcher -- four eyes means two people, so the demo must be able
            to show the same artifact from both sides */}
        <div className="px-5 py-4 border-t border-white/10 relative">
          <div className="mono text-[9px] tracking-widest text-slate-500 mb-1">VIEWING AS</div>
          <button onClick={() => setOpen(!open)}
            className="w-full flex items-center justify-between bg-navy-light rounded px-3 py-2 text-sm">
            <span>{persona.label}</span><ChevronDown size={14} />
          </button>
          <div className="text-[10px] text-slate-400 mt-1">{persona.name} · {persona.role}</div>
          {open && (
            <div className="absolute left-5 right-5 bottom-20 bg-white text-slate-800 rounded shadow-lg overflow-hidden z-10">
              {PERSONAS.map((p) => (
                <button key={p.id} className="w-full text-left px-3 py-2 text-sm hover:bg-slate-100"
                  onClick={() => { setPersona(p); setOpen(false); }}>
                  {p.label}<span className="block text-[10px] text-slate-500">{p.name}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </aside>

      {/* main */}
      <main className="flex-1 min-w-0">
        <header className="bg-white border-b border-slate-200 px-8 py-4 flex items-baseline justify-between">
          <div>
            <h1 className="text-xl font-bold text-navy">
              {NAV.find((n) => n.id === active)?.label}
            </h1>
            <p className="text-xs text-slate-500 mt-0.5">
              Meridian Buyside Partners V · {health?.period ?? "Q1 2026"} · ILPA Reporting Template v2.0
            </p>
          </div>
          <div className="flex items-center gap-4">
            <button onClick={() => setTourStep(0)}
              className="flex items-center gap-1.5 text-[12px] text-slate-500 hover:text-lava border border-slate-200 rounded px-2.5 py-1">
              <Compass size={13} /> Guided tour
            </button>
            <div className="mono text-[10px] text-slate-400">{health?.schema}</div>
          </div>
        </header>
        <div className={`p-8 ${tourStep !== null ? "pb-40" : ""}`}>
          {active === "monitor" && <Scene2Monitor hero={hero} persona={persona.id} />}
          {active === "assembly" && <Scene3Assembly hero={hero} />}
          {active === "approval" && <Scene4Approval hero={hero} compare={compare} persona={persona.id} />}
          {active === "onboarding" && <Scene1Onboarding hero={hero} />}
          {active === "platform" && <GlassBox hero={hero} />}
        </div>
      </main>

      {tourStep !== null && (
        <Tour
          step={tourStep}
          setStep={setTourStep}
          onClose={() => setTourStep(null)}
          onNavigate={setActive}
        />
      )}
    </div>
  );
}
