import { createContext, useContext, useState, useCallback, useEffect, type ReactNode } from 'react'
import type { ViewId } from '@/types'
import { getViewFromPath, getViewPath } from '@/lib/routes'

export interface DocumentHint {
  quarter: string
  fileName: string
}

interface AppState {
  activeView: ViewId
  setActiveView: (v: ViewId) => void
  documentHint: DocumentHint | null
  navigateToDocument: (hint: DocumentHint) => void
  consumeDocumentHint: () => DocumentHint | null
}

const AppStateContext = createContext<AppState | null>(null)

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [activeView, setActiveViewState] = useState<ViewId>(() => getViewFromPath(window.location.pathname))
  const [documentHint, setDocumentHint] = useState<DocumentHint | null>(null)

  const setActiveView = useCallback((view: ViewId) => {
    const nextPath = getViewPath(view)
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, '', nextPath)
    }
    setActiveViewState(view)
  }, [])

  const navigateToDocument = useCallback((hint: DocumentHint) => {
    setDocumentHint(hint)
    setActiveView('documents')
  }, [])

  useEffect(() => {
    const currentView = getViewFromPath(window.location.pathname)
    const canonicalPath = getViewPath(currentView)

    setActiveViewState(currentView)

    if (window.location.pathname !== canonicalPath) {
      window.history.replaceState({}, '', canonicalPath)
    }

    const onPopState = () => {
      setActiveViewState(getViewFromPath(window.location.pathname))
    }

    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  const consumeDocumentHint = useCallback(() => {
    const hint = documentHint
    setDocumentHint(null)
    return hint
  }, [documentHint])

  return (
    <AppStateContext.Provider
      value={{ activeView, setActiveView, documentHint, navigateToDocument, consumeDocumentHint }}
    >
      {children}
    </AppStateContext.Provider>
  )
}

export function useAppState() {
  const ctx = useContext(AppStateContext)
  if (!ctx) throw new Error('useAppState must be used within AppStateProvider')
  return ctx
}
