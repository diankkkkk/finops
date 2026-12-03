/**
 * Floating "Demo Mode" launcher + persona picker.
 *
 * Wraps DemoTour and owns the active-persona / current-step state.
 * Renders nothing in production builds (stays on always — the team
 * uses this live with customers).
 */
import { useState } from 'react'
import { Play, X } from 'lucide-react'
import DemoTour from './DemoTour'
import { TRACKS, FULL_DEMO_TRACK, PersonaTrack } from './tour-data'

export default function DemoButton() {
  const [picking, setPicking]   = useState(false)
  const [track, setTrack]       = useState<PersonaTrack | null>(null)
  const [step, setStep]         = useState(0)

  const start = (t: PersonaTrack) => {
    setTrack(t)
    setStep(0)
    setPicking(false)
  }
  const next = () => {
    if (!track) return
    if (step >= track.steps.length - 1) {
      setTrack(null)        // finish
      setStep(0)
    } else {
      setStep(step + 1)
    }
  }
  const prev = () => setStep(s => Math.max(0, s - 1))
  const exit = () => { setTrack(null); setStep(0) }

  return (
    <>
      {/* Floating launch button — always visible bottom-right */}
      {!track && (
        <button
          onClick={() => setPicking(true)}
          className="fixed bottom-6 right-6 z-[8000] inline-flex items-center gap-2 px-3.5 py-2.5 bg-databricks-red text-white rounded-full shadow-lg hover:bg-databricks-red/90 transition-colors"
          title="Launch click-through demo"
        >
          <Play className="w-3.5 h-3.5" />
          <span className="text-[11px] font-bold uppercase tracking-widest">Demo Mode</span>
        </button>
      )}

      {/* Persona picker modal */}
      {picking && (
        <div className="fixed inset-0 z-[9500] flex items-center justify-center bg-black/70" onClick={() => setPicking(false)}>
          <div
            className="bg-[#0B1220] border border-[#1E3A5F] rounded-xl shadow-2xl max-w-2xl w-full mx-4 max-h-[85vh] overflow-y-auto"
            onClick={e => e.stopPropagation()}
          >
            <div className="px-5 py-4 border-b border-[#1E3A5F] flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-white">Choose a demo track</h2>
                <p className="text-[11px] text-slate-400 mt-0.5">
                  Each track walks you through a persona's journey with pain → Databricks → impact talk-tracks.
                </p>
              </div>
              <button onClick={() => setPicking(false)} className="p-1.5 rounded hover:bg-white/10 text-slate-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-4 grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {TRACKS.map(t => (
                <TrackCard key={t.id} track={t} onClick={() => start(t)} />
              ))}
              <div className="sm:col-span-2 pt-2 border-t border-[#1E3A5F] mt-1">
                <TrackCard track={FULL_DEMO_TRACK} onClick={() => start(FULL_DEMO_TRACK)} featured />
              </div>
            </div>

            <div className="px-5 py-3 border-t border-[#1E3A5F] text-[10px] text-slate-500 flex justify-between">
              <span>Use ← / → keys to navigate, Esc to exit.</span>
              <span>Tip: hide your browser bookmarks bar for a clean recording.</span>
            </div>
          </div>
        </div>
      )}

      {/* Active tour */}
      {track && (
        <DemoTour
          track={track}
          stepIndex={step}
          onNext={next}
          onPrev={prev}
          onExit={exit}
        />
      )}
    </>
  )
}

function TrackCard({ track, onClick, featured }: { track: PersonaTrack; onClick: () => void; featured?: boolean }) {
  return (
    <button
      onClick={onClick}
      className={`text-left bg-[#0B1220] border rounded-lg p-3 hover:border-databricks-red/60 transition-colors ${
        featured ? 'border-databricks-red/50 bg-databricks-red/[0.04]' : 'border-[#1E3A5F]'
      }`}
    >
      <div className="flex items-center justify-between mb-1">
        <span className={`text-[11px] font-bold uppercase tracking-widest ${track.color}`}>{track.name}</span>
        <span className="text-[9px] text-slate-500">{track.duration}</span>
      </div>
      <p className="text-[11px] text-slate-400">{track.subtitle}</p>
      {featured && (
        <p className="text-[10px] text-databricks-red mt-2 font-semibold">★ Strung-together end-to-end demo</p>
      )}
    </button>
  )
}
