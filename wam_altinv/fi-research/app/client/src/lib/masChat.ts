import { useRef, useState } from 'react';

export interface ChatMsg {
  role: 'user' | 'assistant';
  content: string;
}

const TRACE_LABELS: Record<string, string> = {
  'response.created': 'Routing through supervisor agent…',
  'response.in_progress': 'Supervisor working…',
  'response.output_item.added': 'Picking up the next step…',
  'response.function_call_arguments.delta': 'Preparing tool call…',
  'response.function_call_arguments.done': 'Running tool…',
  'response.output_text.delta': 'Drafting response…',
  'response.completed': 'Wrapping up…',
};

function parseEvent(evt: string) {
  let delta = '';
  let trace: string | null = null;
  let completed: string | null = null;
  for (const line of evt.split('\n').filter((l) => l.startsWith('data:'))) {
    const data = line.slice(5).trim();
    if (!data || data === '[DONE]') continue;
    try {
      const obj = JSON.parse(data) as {
        type?: string; delta?: unknown;
        response?: { output?: Array<{ type?: string; name?: string; content?: unknown; text?: unknown }> };
      };
      if (obj.type === 'response.output_text.delta' && typeof obj.delta === 'string') delta += obj.delta;
      if (obj.type && TRACE_LABELS[obj.type]) trace = TRACE_LABELS[obj.type];
      if (obj.type === 'response.completed' && obj.response?.output) {
        const fr = obj.response.output.find((o) => o.type === 'final_response' || o.name === 'final_response');
        const c = fr?.content ?? fr?.text;
        if (typeof c === 'string') completed = c;
        else if (Array.isArray(c)) completed = c.map((p) => (p && typeof p === 'object' && typeof (p as { text?: unknown }).text === 'string' ? (p as { text: string }).text : '')).join('');
      }
    } catch { /* keepalive */ }
  }
  return { delta, trace, completed };
}

export function useMasChat() {
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [trace, setTrace] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  function reset() {
    abortRef.current?.abort();
    setMessages([]);
    setTrace(null);
    setIsStreaming(false);
  }

  function setLastAssistant(text: string) {
    setMessages((m) => {
      const copy = [...m];
      for (let i = copy.length - 1; i >= 0; i--) {
        if (copy[i].role === 'assistant') { copy[i] = { ...copy[i], content: text }; break; }
      }
      return copy;
    });
  }

  async function send(content: string) {
    const text = content.trim();
    if (!text || isStreaming) return;
    setMessages((m) => [...m, { role: 'user', content: text }, { role: 'assistant', content: '' }]);
    setIsStreaming(true);
    setTrace('Routing through supervisor agent…');
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const res = await fetch('/api/mas-chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: [{ role: 'user', content: text }] }),
        signal: controller.signal,
      });
      if (!res.ok || !res.body) {
        setLastAssistant(`Error: ${res.status}`);
        return;
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let all = '';
      let completed: string | null = null;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buffer.indexOf('\n\n')) !== -1) {
          const evt = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 2);
          const p = parseEvent(evt);
          if (p.delta) all += p.delta;
          if (p.completed) completed = p.completed;
          if (p.trace) setTrace(p.trace);
          if (p.delta) setLastAssistant(all);
        }
      }
      setLastAssistant((completed ?? all) || 'No response.');
    } catch (err) {
      if ((err as Error).name !== 'AbortError') setLastAssistant('Sorry — the supervisor agent ran into an error.');
    } finally {
      setIsStreaming(false);
      setTrace(null);
      abortRef.current = null;
    }
  }

  return { messages, send, isStreaming, trace, reset };
}
