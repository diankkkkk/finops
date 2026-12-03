import React, { createContext, useContext, useReducer } from 'react';

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface GeneratedRec {
  kpi: string;
  title: string;
  initiative: string;
  rationale: string;
  impact: string;
  complexity: string;
  timeline: string;
}

export interface AIAction {
  id: string;
  type: 'summary' | 'recommendations' | 'chat' | 'portfolio' | 'kpi' | 'risk' | 'fund';
  fundId?: string;
  fundName?: string;
  title: string;
  content: string;
  messages?: ChatMessage[];
  timestamp: number;
}

interface AISessionState {
  portfolioChat: ChatMessage[];
  kpiChats: Record<string, ChatMessage[]>;
  fundChats: Record<string, ChatMessage[]>;
  fundSummaries: Record<string, string>;
  fundRecs: Record<string, GeneratedRec[]>;
  riskChats: Record<string, ChatMessage[]>;
  aiActions: AIAction[];
}

type Action =
  | { type: 'SET_PORTFOLIO_CHAT'; messages: ChatMessage[] }
  | { type: 'SET_KPI_CHAT'; kpiLabel: string; messages: ChatMessage[] }
  | { type: 'SET_FUND_CHAT'; fundId: string; messages: ChatMessage[] }
  | { type: 'SET_FUND_SUMMARY'; fundId: string; content: string }
  | { type: 'SET_FUND_RECS'; fundId: string; recs: GeneratedRec[] }
  | { type: 'SET_RISK_CHAT'; riskKey: string; messages: ChatMessage[] }
  | { type: 'ADD_AI_ACTION'; action: AIAction }
  | { type: 'UPSERT_AI_ACTION'; action: AIAction }
  | { type: 'CLEAR_ACTIONS' };

const initialState: AISessionState = {
  portfolioChat: [],
  kpiChats: {},
  fundChats: {},
  fundSummaries: {},
  fundRecs: {},
  riskChats: {},
  aiActions: [],
};

function reducer(state: AISessionState, action: Action): AISessionState {
  switch (action.type) {
    case 'SET_PORTFOLIO_CHAT':
      return { ...state, portfolioChat: action.messages };
    case 'SET_KPI_CHAT':
      return { ...state, kpiChats: { ...state.kpiChats, [action.kpiLabel]: action.messages } };
    case 'SET_FUND_CHAT':
      return { ...state, fundChats: { ...state.fundChats, [action.fundId]: action.messages } };
    case 'SET_FUND_SUMMARY':
      return { ...state, fundSummaries: { ...state.fundSummaries, [action.fundId]: action.content } };
    case 'SET_FUND_RECS':
      return { ...state, fundRecs: { ...state.fundRecs, [action.fundId]: action.recs } };
    case 'SET_RISK_CHAT':
      return { ...state, riskChats: { ...state.riskChats, [action.riskKey]: action.messages } };
    case 'ADD_AI_ACTION':
      return { ...state, aiActions: [action.action, ...state.aiActions] };
    case 'UPSERT_AI_ACTION': {
      const existing = state.aiActions.findIndex((a) => a.id === action.action.id);
      if (existing >= 0) {
        const updated = [...state.aiActions];
        updated[existing] = action.action;
        return { ...state, aiActions: updated };
      }
      return { ...state, aiActions: [action.action, ...state.aiActions] };
    }
    case 'CLEAR_ACTIONS':
      return { ...state, aiActions: [] };
    default:
      return state;
  }
}

const AISessionContext = createContext<{
  state: AISessionState;
  dispatch: React.Dispatch<Action>;
}>({ state: initialState, dispatch: () => {} });

export function AISessionProvider({ children }: { children: React.ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initialState);
  return (
    <AISessionContext.Provider value={{ state, dispatch }}>
      {children}
    </AISessionContext.Provider>
  );
}

export function useAISession() {
  return useContext(AISessionContext);
}
