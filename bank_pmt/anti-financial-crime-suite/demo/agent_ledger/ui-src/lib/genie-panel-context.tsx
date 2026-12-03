"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import { genieConfig } from "@/lib/api";

export interface GenieConfigShape {
  configured?: boolean;
  workspace?: string;
  space_id?: string;
  user?: string | null;
  has_sp_client?: boolean;
}

export interface MessageRow {
  id: string;
  role: "user" | "genie";
  text?: string;
  status?: "loading" | "error";
  statusLabel?: string;
  errorMessage?: string;
  elapsedSec?: number;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  attachments?: any[];
  content?: string;
}

const GENIE_CHAT_STORAGE_KEY = "agent_ledger_genie_chat_v1";

function sanitizeMessagesForHydrate(messages: MessageRow[]): MessageRow[] {
  const out = [...messages];
  while (out.length > 0 && out[out.length - 1]?.status === "loading") {
    out.pop();
  }
  return out;
}

function loadGenieChatFromStorage(): {
  conversationId: string | null;
  messages: MessageRow[];
} {
  if (typeof sessionStorage === "undefined") {
    return { conversationId: null, messages: [] };
  }
  try {
    const raw = sessionStorage.getItem(GENIE_CHAT_STORAGE_KEY);
    if (!raw) return { conversationId: null, messages: [] };
    const parsed = JSON.parse(raw) as {
      conversationId?: string | null;
      messages?: MessageRow[];
    };
    const messages = Array.isArray(parsed.messages) ? parsed.messages : [];
    return {
      conversationId:
        typeof parsed.conversationId === "string" && parsed.conversationId.length > 0
          ? parsed.conversationId
          : null,
      messages: sanitizeMessagesForHydrate(messages),
    };
  } catch {
    return { conversationId: null, messages: [] };
  }
}

interface GeniePanelContextValue {
  open: boolean;
  setOpen: (open: boolean) => void;
  applicationId: string | null;
  referenceNumber: string | null;
  setApplicationContext: (applicationId: string | null, referenceNumber: string | null) => void;
  config: GenieConfigShape | null;
  configLoading: boolean;
  /** Shared Genie thread: survives navigation between routes in the same tab. */
  genieMessages: MessageRow[];
  setGenieMessages: Dispatch<SetStateAction<MessageRow[]>>;
  genieConversationId: string | null;
  setGenieConversationId: (id: string | null) => void;
  clearGenieChat: () => void;
}

const GeniePanelContext = createContext<GeniePanelContextValue | null>(null);

export function GeniePanelProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [applicationId, setApplicationId] = useState<string | null>(null);
  const [referenceNumber, setReferenceNumber] = useState<string | null>(null);
  const [config, setConfig] = useState<GenieConfigShape | null>(null);
  const [configLoading, setConfigLoading] = useState(true);

  const initialChat = useMemo(() => loadGenieChatFromStorage(), []);
  const [genieMessages, setGenieMessages] = useState<MessageRow[]>(initialChat.messages);
  const [genieConversationId, setGenieConversationId] = useState<string | null>(
    initialChat.conversationId,
  );

  useEffect(() => {
    try {
      sessionStorage.setItem(
        GENIE_CHAT_STORAGE_KEY,
        JSON.stringify({
          conversationId: genieConversationId,
          messages: genieMessages,
        }),
      );
    } catch {
      /* quota or private mode */
    }
  }, [genieConversationId, genieMessages]);

  const clearGenieChat = useCallback(() => {
    setGenieMessages([]);
    setGenieConversationId(null);
    try {
      sessionStorage.removeItem(GENIE_CHAT_STORAGE_KEY);
    } catch {
      /* */
    }
  }, []);

  useEffect(() => {
    genieConfig()
      .then((res) => setConfig((res.data ?? res) as GenieConfigShape))
      .catch(() => setConfig({ configured: false }))
      .finally(() => setConfigLoading(false));
  }, []);

  const setApplicationContext = useCallback(
    (appId: string | null, refNum: string | null) => {
      setApplicationId(appId);
      setReferenceNumber(refNum);
    },
    []
  );

  return (
    <GeniePanelContext.Provider
      value={{
        open,
        setOpen,
        applicationId,
        referenceNumber,
        setApplicationContext,
        config,
        configLoading,
        genieMessages,
        setGenieMessages,
        genieConversationId,
        setGenieConversationId,
        clearGenieChat,
      }}
    >
      {children}
    </GeniePanelContext.Provider>
  );
}

export function useGeniePanel() {
  const ctx = useContext(GeniePanelContext);
  if (!ctx) {
    throw new Error("useGeniePanel must be used within GeniePanelProvider");
  }
  return ctx;
}
