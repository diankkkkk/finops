import { useState, useRef, useEffect } from 'react';
import { useAISession } from '../context/AISessionContext';
import { getAIHeaders } from '../hooks/useApi';
import { Sparkles, Send, X } from 'lucide-react';
import { renderMarkdown } from '../utils/markdown';
import CopyableContent from './CopyableContent';

interface CockpitChatBarProps {
  data: {
    kpis: Record<string, any>;
    funds: any[];
    risk_alerts: any[];
  };
  onClose?: () => void;
}

const SAMPLE_PROMPTS = [
  "Summarize the state of fund operations this morning",
  "Which funds have the largest custodian NAV disagreement and why?",
  "What's driving open reconciliation breaks right now?",
];

export default function CockpitChatBar({ data, onClose }: CockpitChatBarProps) {
  const { state, dispatch } = useAISession();
  const [chatInput, setChatInput] = useState('');
  const [chatStreaming, setChatStreaming] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const messages = state.portfolioChat;
  const hasMessages = messages.length > 0;

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = async (prompt: string) => {
    if (!prompt.trim()) return;
    setChatStreaming(true);

    const newMessages = [...messages, { role: 'user' as const, content: prompt }];
    dispatch({ type: 'SET_PORTFOLIO_CHAT', messages: newMessages });
    setChatInput('');

    try {
      const body = {
        kpis: data.kpis,
        funds: data.funds,
        risk_alerts: data.risk_alerts,
        messages: newMessages,
      };

      const res = await fetch('/api/portfolio-summary', {
        method: 'POST',
        headers: getAIHeaders(),
        body: JSON.stringify(body),
      });

      const reader = res.body?.getReader();
      if (!reader) return;

      let fullText = '';
      const decoder = new TextDecoder();

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });
        for (const line of chunk.split('\n')) {
          if (line.startsWith('data: ') && line.trim() !== 'data: [DONE]') {
            try {
              const parsed = JSON.parse(line.slice(6));
              if (parsed.content) fullText += parsed.content;
            } catch {}
          }
        }
        dispatch({
          type: 'SET_PORTFOLIO_CHAT',
          messages: [...newMessages, { role: 'assistant', content: fullText }],
        });
      }

      const finalMessages = [...newMessages, { role: 'assistant' as const, content: fullText }];
      dispatch({
        type: 'UPSERT_AI_ACTION',
        action: {
          id: 'portfolio-chat',
          type: 'portfolio',
          title: 'Portfolio Analysis',
          content: fullText,
          messages: finalMessages,
          timestamp: Date.now(),
        },
      });
    } catch (err) {
      console.error('Portfolio chat error:', err);
    } finally {
      setChatStreaming(false);
    }
  };

  return (
    <div className="bg-surface rounded-xl shadow-2xl w-full max-h-[85vh] flex flex-col overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3 border-b border-hairline flex-shrink-0">
        <h3 className="text-sm font-semibold text-gray-700 flex items-center gap-1.5">
          <Sparkles size={15} className="text-acorn-500" /> Fund Operations Assistant
        </h3>
        {onClose && (
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700" title="Close assistant">
            <X size={20} />
          </button>
        )}
      </div>

      {/* Conversation area (grows) */}
      <div className="flex-1 min-h-0 overflow-y-auto px-5 py-4 space-y-2">
        {!hasMessages && !chatStreaming && (
          <div className="text-center py-6">
            <p className="text-sm text-gray-500 mb-3">Ask about NAV, reconciliation breaks, or performance attribution across the book.</p>
            <div className="flex flex-wrap gap-2 justify-center">
              {SAMPLE_PROMPTS.map((prompt, i) => (
                <button key={i} onClick={() => handleSend(prompt)}
                  className="text-xs bg-acorn-50 text-acorn-700 border border-acorn-200 rounded-full px-3 py-1.5 hover:bg-acorn-100 transition-colors">
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((msg, i) => (
          <div key={i} className={msg.role === 'user' ? 'ml-12' : 'mr-4'}>
            <div className={`rounded-lg px-3 py-2 text-sm ${
              msg.role === 'user' ? 'bg-acorn-100 text-acorn-900' : 'bg-gray-50 text-gray-800'
            }`}>
              {msg.role === 'assistant'
                ? <CopyableContent content={msg.content}><div dangerouslySetInnerHTML={{ __html: renderMarkdown(msg.content) }} /></CopyableContent>
                : msg.content
              }
            </div>
          </div>
        ))}
        {chatStreaming && messages.length > 0 && messages[messages.length - 1].role === 'user' && (
          <div className="flex items-center gap-2 text-sm text-gray-500">
            <div className="w-4 h-4 border-2 border-acorn-200 border-t-acorn-500 rounded-full animate-spin" />
            Analyzing...
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input row (pinned) */}
      <div className="flex items-center gap-2 px-5 py-3 border-t border-hairline flex-shrink-0">
        <Sparkles size={16} className="text-acorn-500 flex-shrink-0" />
        <input
          type="text"
          value={chatInput}
          onChange={(e) => setChatInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleSend(chatInput)}
          placeholder="Ask about NAV, breaks, or attribution..."
          className="flex-1 text-sm bg-surface border border-hairline rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-acorn-400"
          disabled={chatStreaming}
          autoFocus
        />
        <button
          onClick={() => handleSend(chatInput)}
          disabled={chatStreaming || !chatInput.trim()}
          className="flex items-center gap-1.5 px-3 py-2 bg-acorn-500 text-white rounded-lg text-sm font-medium hover:bg-acorn-600 disabled:opacity-50 transition-colors"
        >
          <Send size={14} />
        </button>
      </div>
    </div>
  );
}
