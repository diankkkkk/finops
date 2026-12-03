import { useState, useEffect } from 'react';
import { useApi } from './hooks/useApi';
import * as useApiModule from './hooks/useApi';
import FundOpsDashboard from './components/FundOpsDashboard';
import BreakQueue from './components/BreakQueue';
import Attribution from './components/Attribution';
import NavPack from './components/NavPack';
import Analytics from './components/Analytics';
import NavCalculation from './components/NavCalculation';
import CatalogBrowser from './components/CatalogBrowser';
import DataLineage from './components/DataLineage';
import LPReports from './components/LPReports';
import CockpitChatBar from './components/CockpitChatBar';
import TutorialOverlay from './tutorial/TutorialOverlay';
import { AISessionProvider } from './context/AISessionContext';
import {
  LayoutDashboard, AlertTriangle, TrendingUp, FileCheck, BarChart3, HelpCircle, X,
  Ship, Brain, ChevronDown as ChevDown, Sparkles,
  MessageSquarePlus, ThumbsUp, ThumbsDown, Check, Calculator, FileText, BookOpen,
  GitBranch, Radio, Compass,
} from 'lucide-react';
import { renderMarkdown } from './utils/markdown';
import demoScript from '../../../demo_script.md?raw';

type Tab = 'dashboard' | 'breaks' | 'attribution' | 'nav-calc' | 'nav-pack' | 'analytics' | 'lp-reports' | 'catalog' | 'lineage';

// Sidebar item: either an in-app tab, or an external link-out (Databricks), or a disabled "coming soon".
type NavItem = {
  label: string;
  icon: React.ReactNode;
  tab?: Tab;
  soon?: boolean;
};
type NavGroup = { group: string; items: NavItem[] };

const NAV: NavGroup[] = [
  {
    group: 'Fund Operations',
    items: [
      { label: 'Morning View', icon: <LayoutDashboard size={17} />, tab: 'dashboard' },
      { label: 'Break Queue', icon: <AlertTriangle size={17} />, tab: 'breaks' },
      { label: 'Performance', icon: <TrendingUp size={17} />, tab: 'attribution' },
      { label: 'NAV Calculation', icon: <Calculator size={17} />, tab: 'nav-calc' },
    ],
  },
  {
    group: 'Reporting',
    items: [
      { label: 'Audit Pack', icon: <FileCheck size={17} />, tab: 'nav-pack' },
      { label: 'Analytics', icon: <BarChart3 size={17} />, tab: 'analytics' },
      { label: 'LP Reports', icon: <FileText size={17} />, tab: 'lp-reports' },
    ],
  },
  {
    group: 'Governance',
    items: [
      { label: 'Unity Catalog', icon: <BookOpen size={17} />, tab: 'catalog' },
      { label: 'Data Lineage', icon: <GitBranch size={17} />, tab: 'lineage' },
    ],
  },
];

const TAB_TITLE: Record<Tab, { title: string; context: string }> = {
  'dashboard': { title: 'Fund Operations', context: 'Morning View · All Funds' },
  'breaks': { title: 'Break Detection & Resolution', context: 'AI-powered reconciliation queue' },
  'attribution': { title: 'Performance Attribution', context: 'Return decomposition with full lineage' },
  'nav-calc': { title: 'NAV Calculation', context: 'Components, sources & methodology' },
  'nav-pack': { title: 'Audit-Ready NAV Pack', context: 'Four-eyes approval & distribution' },
  'analytics': { title: 'Fund Operations Analytics', context: 'Governed AI/BI metrics' },
  'lp-reports': { title: 'LP Reports', context: 'Investor capital accounts & quarterly letters' },
  'catalog': { title: 'Unity Catalog', context: 'Governed data estate — tables, views & schema' },
  'lineage': { title: 'Data Lineage', context: 'Source → Delta → view → displayed NAV' },
};

function WelcomeScreen({ progress, userName, message }: { progress: number; userName: string; message: string }) {
  return (
    <div className="fixed inset-0 z-[20000] flex items-center justify-center"
         style={{ background: 'linear-gradient(160deg, #ffffff 0%, #f5f3ff 100%)' }}>
      <div className="text-center max-w-md mx-auto px-6">
        <div className="w-16 h-16 rounded-xl bg-acorn-500 flex items-center justify-center mx-auto mb-6 shadow-lg">
          <Ship size={36} className="text-white" />
        </div>
        <h1 className="text-2xl font-bold text-gray-900 tracking-tight mb-1">Summit Harbor Capital</h1>
        <p className="text-sm text-gray-500 tracking-wide uppercase mb-8">Fund Operations Hub</p>
        {userName && <p className="text-sm text-gray-600 mb-4">Welcome back, <span className="text-gray-900 font-semibold">{userName}</span></p>}
        <p className="text-xs text-gray-500 mb-3">{message}</p>
        <div className="w-64 mx-auto h-1 bg-gray-200 rounded-full overflow-hidden">
          <div className="h-full bg-acorn-500 rounded-full transition-all duration-500 ease-out" style={{ width: `${progress}%` }} />
        </div>
        <p className="text-xs text-gray-400 mt-6">Real-time NAV, reconciliation &amp; attribution across 12 funds &middot; ~$85B AUM</p>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <AISessionProvider>
      <AppInner />
    </AISessionProvider>
  );
}

function AppInner() {
  const [activeTab, setActiveTab] = useState<Tab>('dashboard');
  const [isHelpOpen, setIsHelpOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const { data: userData } = useApi<{ email: string; display_name: string }>('/api/current-user');
  const [currentTime, setCurrentTime] = useState(new Date());
  const [selectedModel, setSelectedModel] = useState(useApiModule.aiModel);
  const [modelDropdownOpen, setModelDropdownOpen] = useState(false);
  const [appReady, setAppReady] = useState(false);

  const { data: dashData } = useApi<any>('/api/fund-ops/dashboard');

  const loadedCount = (dashData ? 1 : 0) + (userData ? 1 : 0);
  const progress = loadedCount === 0 ? 15 : loadedCount === 1 ? 65 : 100;
  const loadingMessage = loadedCount === 0 ? 'Connecting to Databricks Lakehouse...'
    : loadedCount === 1 ? 'Loading fund operations data...' : 'Ready';

  useEffect(() => {
    if (dashData && userData) {
      const t = setTimeout(() => setAppReady(true), 300);
      return () => clearTimeout(t);
    }
  }, [dashData, userData]);

  useEffect(() => {
    const t = setTimeout(() => setAppReady(true), 8000);
    return () => clearTimeout(t);
  }, []);

  useEffect(() => {
    const timer = setInterval(() => setCurrentTime(new Date()), 60000);
    return () => clearInterval(timer);
  }, []);

  // Cross-component navigation (e.g. Morning Brief footer actions)
  useEffect(() => {
    const handler = (e: Event) => {
      const { tab, openChat } = (e as CustomEvent).detail || {};
      if (tab) setActiveTab(tab as Tab);
      if (openChat) setChatOpen(true);
    };
    window.addEventListener('navigate-tab', handler);
    return () => window.removeEventListener('navigate-tab', handler);
  }, []);

  if (!appReady) {
    return <WelcomeScreen progress={progress} userName={userData?.display_name || ''} message={loadingMessage} />;
  }

  const modelLabels: Record<string, string> = {
    'databricks-claude-sonnet-4-6': 'Claude 4.6', 'databricks-claude-opus-4-6': 'Opus 4.6',
    'databricks-gpt-5-4': 'GPT-5.4', 'databricks-gpt-5-4-mini': 'GPT-5.4m',
    'databricks-gemini-2-5-pro': 'Gemini Pro', 'databricks-gemini-2-5-flash': 'Gemini Flash',
    'databricks-meta-llama-3-3-70b-instruct': 'Llama 3.3', 'databricks-llama-4-maverick': 'Llama 4',
    'databricks-qwen3-next-80b-a3b-instruct': 'Qwen3 80B', 'databricks-gpt-oss-120b': 'GPT-OSS',
  };
  const tt = TAB_TITLE[activeTab];

  return (
    <div className="min-h-screen" style={{ animation: 'fade-in 0.4s ease-out' }}>
      {/* Left sidebar */}
      <aside className="fixed inset-y-0 left-0 w-64 bg-ink border-r border-hairline flex flex-col z-40">
        <div className="px-5 py-5 flex items-center gap-3 border-b border-hairline">
          <div className="w-9 h-9 rounded-lg bg-acorn-600 flex items-center justify-center shadow-lg" style={{ boxShadow: '0 0 20px rgba(139,92,246,0.35)' }}>
            <Ship size={20} className="text-white" />
          </div>
          <div>
            <p className="text-sm font-bold text-gray-900 tracking-tight leading-tight">FundOps</p>
            <p className="text-[10px] text-gray-500 tracking-wide">Powered by Databricks</p>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto py-4">
          {NAV.map((grp) => (
            <div key={grp.group} className="mb-5">
              <p className="px-5 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-gray-500">{grp.group}</p>
              {grp.items.map((it) => {
                const active = it.tab && activeTab === it.tab;
                const onClick = () => { if (it.tab) setActiveTab(it.tab); };
                return (
                  <button key={it.label} onClick={onClick} disabled={it.soon}
                    title={it.soon ? 'PRD 2 — coming soon' : undefined}
                    className={`w-full flex items-center gap-3 pl-5 pr-4 py-2 text-sm transition-colors border-l-2 ${
                      active
                        ? 'border-acorn-500 bg-acorn-50 text-acorn-700 font-medium'
                        : it.soon
                        ? 'border-transparent text-gray-400 cursor-not-allowed'
                        : 'border-transparent text-gray-600 hover:text-gray-900 hover:bg-black/5'
                    }`}>
                    <span className={active ? 'text-acorn-600' : 'text-gray-400'}>{it.icon}</span>
                    <span className="flex-1 text-left">{it.label}</span>
                    {it.soon && <span className="text-[9px] text-gray-600 uppercase">soon</span>}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        {/* AI copilot trigger */}
        <div className="px-3 pt-3 border-t border-hairline" data-tour="ask-ai">
          <button onClick={() => setChatOpen(!chatOpen)}
            className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sm font-medium transition-colors ${
              chatOpen ? 'bg-acorn-50 text-acorn-700' : 'text-gray-600 hover:bg-black/5 hover:text-gray-900'
            }`}
            title={chatOpen ? 'Close assistant' : 'Open assistant'}>
            {chatOpen ? <X size={17} /> : <Sparkles size={17} />}
            <span className="flex-1 text-left">{chatOpen ? 'Close assistant' : 'Ask FundOps AI'}</span>
          </button>
        </div>

        {/* CFO user block */}
        <div className="px-5 py-4 flex items-center gap-3">
          <div className="w-8 h-8 rounded-full bg-acorn-600/40 flex items-center justify-center text-xs font-semibold text-acorn-500">
            {(userData?.display_name || 'CFO').split(' ').map((s) => s[0]).slice(0, 2).join('')}
          </div>
          <div className="min-w-0">
            <p className="text-xs font-medium text-gray-700 truncate">{userData?.display_name || 'Chief Financial Officer'}</p>
            <p className="text-[10px] text-gray-500">Office of the CFO</p>
          </div>
        </div>
      </aside>

      {/* Main column */}
      <div className="ml-64 min-h-screen flex flex-col">
        {/* Top bar */}
        <header className="sticky top-0 z-30 bg-canvas/90 backdrop-blur border-b border-hairline px-6 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div>
              <h1 className="text-base font-bold text-gray-900 leading-tight">{tt.title}</h1>
              <p className="text-xs text-gray-500">{tt.context}</p>
            </div>
            <span className="ml-2 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium bg-green-500/15 text-green-600 border border-green-500/30">
              <Radio size={11} className="animate-pulse" /> Live · Lakeflow
            </span>
          </div>
          <div className="flex items-center gap-3">
            <div className="relative">
              <button onClick={() => setModelDropdownOpen((o) => !o)}
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs text-gray-400 hover:text-gray-900 transition-colors border border-hairline"
                title="Select AI Model">
                <Brain size={14} /> {modelLabels[selectedModel] || selectedModel} <ChevDown size={12} />
              </button>
              {modelDropdownOpen && (
                <div className="absolute right-0 top-full mt-1 w-56 bg-elevated border border-hairline rounded-lg shadow-xl z-50 py-1 max-h-[70vh] overflow-y-auto">
                  {[
                    { id: 'databricks-claude-sonnet-4-6', label: 'Claude Sonnet 4.6', provider: 'Anthropic', color: 'text-orange-400' },
                    { id: 'databricks-claude-opus-4-6', label: 'Claude Opus 4.6', provider: 'Anthropic', color: 'text-orange-400' },
                    { id: 'databricks-gpt-5-4', label: 'GPT-5.4', provider: 'OpenAI', color: 'text-green-600' },
                    { id: 'databricks-gpt-5-4-mini', label: 'GPT-5.4 Mini', provider: 'OpenAI', color: 'text-green-600' },
                    { id: 'databricks-gemini-2-5-pro', label: 'Gemini 2.5 Pro', provider: 'Google', color: 'text-blue-400' },
                    { id: 'databricks-gemini-2-5-flash', label: 'Gemini 2.5 Flash', provider: 'Google', color: 'text-blue-400' },
                  ].map((m) => (
                    <button key={m.id}
                      onClick={() => { setSelectedModel(m.id); useApiModule.setAiModel(m.id); setModelDropdownOpen(false); }}
                      className={`w-full text-left px-3 py-1.5 text-xs flex items-center justify-between hover:bg-black/5 transition-colors ${selectedModel === m.id ? 'bg-acorn-50 text-acorn-700' : 'text-gray-600'}`}>
                      <span>{m.label}</span><span className={`text-[10px] ${m.color}`}>{m.provider}</span>
                    </button>
                  ))}
                  <div className="px-3 pt-1.5 pb-1 mt-1 border-t border-hairline text-[10px] uppercase tracking-wide text-gray-500">Open source</div>
                  {[
                    { id: 'databricks-meta-llama-3-3-70b-instruct', label: 'Llama 3.3 70B', provider: 'Meta', color: 'text-sky-600' },
                    { id: 'databricks-llama-4-maverick', label: 'Llama 4 Maverick', provider: 'Meta', color: 'text-sky-600' },
                    { id: 'databricks-qwen3-next-80b-a3b-instruct', label: 'Qwen3-Next 80B', provider: 'Alibaba', color: 'text-rose-600' },
                    { id: 'databricks-gpt-oss-120b', label: 'GPT-OSS 120B', provider: 'OpenAI', color: 'text-emerald-600' },
                  ].map((m) => (
                    <button key={m.id}
                      onClick={() => { setSelectedModel(m.id); useApiModule.setAiModel(m.id); setModelDropdownOpen(false); }}
                      className={`w-full text-left px-3 py-1.5 text-xs flex items-center justify-between hover:bg-black/5 transition-colors ${selectedModel === m.id ? 'bg-acorn-50 text-acorn-700' : 'text-gray-600'}`}>
                      <span>{m.label}</span><span className={`text-[10px] ${m.color}`}>{m.provider}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            <FeedbackWidget activeTab={activeTab} />
            <button onClick={() => setTourOpen(true)}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-acorn-700 border border-acorn-200 hover:bg-acorn-50 transition-colors"
              title="Take a guided tour" data-tour="take-tour">
              <Compass size={14} /> Take a tour
            </button>
            <button onClick={() => setIsHelpOpen(true)}
              className="flex items-center justify-center w-8 h-8 rounded-lg text-gray-400 hover:text-gray-900 hover:bg-black/5 transition-colors"
              title="Demo talk track">
              <HelpCircle size={16} />
            </button>
          </div>
        </header>

        <main className="flex-1 w-full px-6 py-6">
          <div style={{ display: activeTab === 'dashboard' ? 'block' : 'none' }}><FundOpsDashboard /></div>
          {activeTab === 'breaks' && <BreakQueue />}
          {activeTab === 'attribution' && <Attribution />}
          {activeTab === 'nav-calc' && <NavCalculation />}
          {activeTab === 'nav-pack' && <NavPack />}
          {activeTab === 'analytics' && <Analytics />}
          {activeTab === 'lp-reports' && <LPReports />}
          {activeTab === 'catalog' && <CatalogBrowser />}
          {activeTab === 'lineage' && <DataLineage />}
        </main>

        <footer className="border-t border-hairline py-3 px-6 flex items-center justify-between">
          <p className="text-xs text-gray-500">Summit Harbor Capital, L.P. &mdash; Confidential</p>
          <p className="text-xs text-gray-500">Powered by Databricks Data Intelligence Platform</p>
        </footer>
      </div>

      {isHelpOpen && (
        <div className="fixed inset-0 z-[10001] bg-black/50 flex items-center justify-center p-8" onClick={() => setIsHelpOpen(false)}>
          <div className="bg-surface rounded-xl shadow-2xl max-w-2xl w-full max-h-[80vh] flex flex-col" onClick={(e) => e.stopPropagation()} style={{ animation: 'modal-in 0.2s ease-out' }}>
            <div className="flex items-center justify-between px-5 py-3 border-b">
              <h2 className="text-lg font-bold text-acorn-800">Demo Talk Track</h2>
              <button onClick={() => setIsHelpOpen(false)} className="text-gray-400 hover:text-gray-600"><X size={20} /></button>
            </div>
            <div className="flex-1 overflow-y-auto px-5 py-4 prose prose-sm max-w-none prose-headings:text-gray-800 prose-p:text-gray-600 prose-li:text-gray-600 prose-strong:text-gray-800 prose-blockquote:border-acorn-500 prose-blockquote:text-acorn-700"
              dangerouslySetInnerHTML={{ __html: renderMarkdown(demoScript || '') }} />
          </div>
        </div>
      )}

      <TutorialOverlay open={tourOpen} onClose={() => setTourOpen(false)} />

      <style>{`
        @keyframes modal-in { from { opacity: 0; transform: scale(0.95); } to { opacity: 1; transform: scale(1); } }
        @keyframes fade-in { from { opacity: 0; } to { opacity: 1; } }
        @keyframes slide-in-right { from { transform: translateX(100%); opacity: 0; } to { transform: translateX(0); opacity: 1; } }
      `}</style>

      {chatOpen && dashData != null && (
        <div className="fixed inset-0 z-[9999] bg-black/50 flex items-center justify-center p-4"
             onClick={() => setChatOpen(false)}>
          <div className="w-full max-w-3xl max-h-[85vh] flex" onClick={(e) => e.stopPropagation()}
               style={{ animation: 'modal-in 0.15s ease-out' }}>
            <CockpitChatBar data={{ kpis: dashData?.kpis || {}, funds: dashData?.funds || [], risk_alerts: [] }}
                            onClose={() => setChatOpen(false)} />
          </div>
        </div>
      )}

    </div>
  );
}

// ---------------------------------------------------------------------------
// Feedback widget — persistent button + popover; writes to Lakebase via /api/feedback
// ---------------------------------------------------------------------------
function FeedbackWidget({ activeTab }: { activeTab: Tab }) {
  const [open, setOpen] = useState(false);
  const [rating, setRating] = useState<1 | -1 | null>(null);
  const [comment, setComment] = useState('');
  const [state, setState] = useState<'idle' | 'sending' | 'done' | 'error'>('idle');

  const submit = async () => {
    if (rating === null) return;
    setState('sending');
    try {
      const res = await fetch('/api/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rating, comment, page_context: activeTab }),
      });
      const d = await res.json();
      if (d.status === 'ok') {
        setState('done');
        setTimeout(() => { setOpen(false); setState('idle'); setRating(null); setComment(''); }, 1500);
      } else {
        setState('error');
      }
    } catch {
      setState('error');
    }
  };

  return (
    <div className="relative">
      <button onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs text-gray-400 hover:text-gray-900 hover:bg-black/5 transition-colors"
        title="Send feedback">
        <MessageSquarePlus size={15} /> Feedback
      </button>

      {open && (
        <div className="absolute right-0 top-full mt-1 z-[10001] w-80 bg-elevated rounded-xl shadow-2xl border border-hairline p-4"
             style={{ animation: 'modal-in 0.15s ease-out' }}>
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-gray-700">Send feedback</h3>
            <button onClick={() => setOpen(false)} className="text-gray-400 hover:text-gray-900"><X size={16} /></button>
          </div>

          {state === 'done' ? (
            <div className="flex items-center gap-2 text-sm text-green-600 py-4 justify-center">
              <Check size={18} /> Thanks — your feedback was recorded.
            </div>
          ) : (
            <>
              <p className="text-xs text-gray-400 mb-2">How is this view working for you?</p>
              <div className="flex items-center gap-2 mb-3">
                <button onClick={() => setRating(1)}
                  className={`flex items-center gap-1.5 px-3 py-2 rounded-lg border text-sm transition-colors ${rating === 1 ? 'bg-green-500/15 border-green-500/40 text-green-600' : 'border-hairline text-gray-400 hover:bg-black/5'}`}>
                  <ThumbsUp size={15} /> Helpful
                </button>
                <button onClick={() => setRating(-1)}
                  className={`flex items-center gap-1.5 px-3 py-2 rounded-lg border text-sm transition-colors ${rating === -1 ? 'bg-red-500/15 border-red-500/40 text-red-600' : 'border-hairline text-gray-400 hover:bg-black/5'}`}>
                  <ThumbsDown size={15} /> Not helpful
                </button>
              </div>
              <textarea value={comment} onChange={(e) => setComment(e.target.value)}
                placeholder="Optional comment — what would make this better?"
                rows={3}
                className="w-full text-sm bg-surface border border-hairline text-gray-900 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-acorn-500 resize-none placeholder:text-gray-500" />
              {state === 'error' && <p className="text-xs text-red-600 mt-1">Could not save — please try again.</p>}
              <button onClick={submit} disabled={rating === null || state === 'sending'}
                className="mt-3 w-full py-2 bg-acorn-600 text-white rounded-lg text-sm font-medium hover:bg-acorn-500 disabled:opacity-50">
                {state === 'sending' ? 'Sending…' : 'Submit feedback'}
              </button>
              <p className="text-[10px] text-gray-500 mt-2">Stored in Lakebase to help improve the app.</p>
            </>
          )}
        </div>
      )}
    </div>
  );
}
