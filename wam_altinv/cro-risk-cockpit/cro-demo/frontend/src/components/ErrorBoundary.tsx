import { Component, type ReactNode } from 'react'

interface Props { children: ReactNode }
interface State { error: Error | null }

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: { componentStack: string }) {
    // eslint-disable-next-line no-console
    console.error('Render error caught by boundary:', error, info.componentStack)
  }

  reset = () => this.setState({ error: null })

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 p-8">
        <div className="max-w-xl bg-white border border-red-200 rounded-lg p-6 shadow-sm">
          <h2 className="text-lg font-bold text-red-700 mb-2">Something went wrong rendering this page</h2>
          <p className="text-sm text-slate-600 mb-3">
            The selected fund may be missing some fields the page expects. Try switching funds or reloading.
          </p>
          <pre className="text-[11px] bg-red-50 text-red-800 p-3 rounded overflow-x-auto whitespace-pre-wrap">
            {this.state.error.message}
          </pre>
          <div className="flex gap-2 mt-4">
            <button
              onClick={this.reset}
              className="px-3 py-1.5 text-sm rounded bg-blue-600 text-white hover:bg-blue-700"
            >
              Retry
            </button>
            <button
              onClick={() => window.location.reload()}
              className="px-3 py-1.5 text-sm rounded border border-slate-300 hover:bg-slate-50"
            >
              Reload page
            </button>
          </div>
        </div>
      </div>
    )
  }
}
