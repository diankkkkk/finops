import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { X, ArrowLeft, ArrowRight, Compass } from 'lucide-react';
import { TOUR_STEPS } from './steps';

interface Rect { top: number; left: number; width: number; height: number }

const PAD = 8;         // spotlight padding around the target
const CARD_W = 340;    // tooltip card width
const CARD_GAP = 14;   // gap between spotlight and card

export default function TutorialOverlay({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [idx, setIdx] = useState(0);
  const [rect, setRect] = useState<Rect | null>(null);
  const rafRef = useRef<number | null>(null);

  const step = TOUR_STEPS[idx];
  const total = TOUR_STEPS.length;

  const next = () => setIdx((i) => (i < total - 1 ? i + 1 : (onClose(), i)));
  const prev = () => setIdx((i) => (i > 0 ? i - 1 : i));

  // Reset to first step whenever the tour is (re)opened.
  useEffect(() => { if (open) setIdx(0); }, [open]);

  // On each step: navigate to the step's tab, then locate the target element.
  useEffect(() => {
    if (!open || !step) return;
    window.dispatchEvent(new CustomEvent('navigate-tab', { detail: { tab: step.tab } }));

    let cancelled = false;
    let tries = 0;
    const locate = () => {
      if (cancelled) return;
      if (!step.selector) { setRect(null); return; }
      const el = document.querySelector<HTMLElement>(`[data-tour="${step.selector}"]`);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        // Give the scroll a beat, then measure.
        window.setTimeout(() => {
          if (cancelled) return;
          const r = el.getBoundingClientRect();
          setRect({ top: r.top, left: r.left, width: r.width, height: r.height });
        }, 220);
      } else if (tries++ < 20) {
        window.setTimeout(locate, 100);   // element not mounted yet — retry briefly
      } else {
        setRect(null);                    // give up gracefully → centered card
      }
    };
    // Let the tab switch render first.
    const t = window.setTimeout(locate, 180);
    return () => { cancelled = true; window.clearTimeout(t); };
  }, [open, idx, step]);

  // Keep the spotlight aligned on scroll / resize.
  useLayoutEffect(() => {
    if (!open || !step?.selector) return;
    const update = () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      rafRef.current = requestAnimationFrame(() => {
        const el = document.querySelector<HTMLElement>(`[data-tour="${step.selector}"]`);
        if (el) {
          const r = el.getBoundingClientRect();
          setRect({ top: r.top, left: r.left, width: r.width, height: r.height });
        }
      });
    };
    window.addEventListener('scroll', update, true);
    window.addEventListener('resize', update);
    return () => {
      window.removeEventListener('scroll', update, true);
      window.removeEventListener('resize', update);
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [open, step]);

  // Esc exits; arrows navigate.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      else if (e.key === 'ArrowRight') next();
      else if (e.key === 'ArrowLeft') prev();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, idx]);

  if (!open || !step) return null;

  const vw = window.innerWidth;
  const vh = window.innerHeight;

  // Spotlight box (padded target) — null → intro/centered.
  const spot = rect
    ? { top: Math.max(rect.top - PAD, 4), left: Math.max(rect.left - PAD, 4),
        width: rect.width + PAD * 2, height: rect.height + PAD * 2 }
    : null;

  // Card placement: prefer the step hint, fall back to below/centered.
  let cardStyle: React.CSSProperties;
  if (!spot) {
    cardStyle = { top: vh / 2 - 110, left: vw / 2 - CARD_W / 2, width: CARD_W };
  } else {
    const place = step.placement || 'bottom';
    let top = spot.top + spot.height + CARD_GAP;
    let left = spot.left;
    if (place === 'top') top = spot.top - CARD_GAP - 190;
    if (place === 'right') { left = spot.left + spot.width + CARD_GAP; top = spot.top; }
    if (place === 'left') { left = spot.left - CARD_W - CARD_GAP; top = spot.top; }
    // Clamp into the viewport.
    left = Math.min(Math.max(left, 8), vw - CARD_W - 8);
    top = Math.min(Math.max(top, 8), vh - 210);
    cardStyle = { top, left, width: CARD_W };
  }

  return (
    <div className="fixed inset-0 z-[11000]" style={{ animation: 'fade-in 0.2s ease-out' }}>
      {/* Dim layer with a spotlight cutout (box-shadow ring around the target). */}
      {spot ? (
        <div className="absolute rounded-lg pointer-events-none transition-all duration-200"
             style={{ top: spot.top, left: spot.left, width: spot.width, height: spot.height,
                      boxShadow: '0 0 0 9999px rgba(15,23,42,0.55)', outline: '2px solid #7c3aed',
                      outlineOffset: '2px', borderRadius: 10 }} />
      ) : (
        <div className="absolute inset-0" style={{ background: 'rgba(15,23,42,0.55)' }} />
      )}

      {/* Tooltip card */}
      <div className="absolute bg-surface rounded-xl shadow-2xl border border-hairline p-4"
           style={{ ...cardStyle, animation: 'modal-in 0.15s ease-out' }}>
        <div className="flex items-start justify-between gap-3 mb-1.5">
          <div className="flex items-center gap-1.5 text-acorn-700">
            <Compass size={15} />
            <span className="text-[11px] font-semibold uppercase tracking-wide">Guided tour</span>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700" title="End tour"><X size={16} /></button>
        </div>
        <h3 className="text-sm font-bold text-gray-900 mb-1">{step.title}</h3>
        <p className="text-xs text-gray-600 leading-relaxed">{step.body}</p>

        <div className="flex items-center justify-between mt-3.5">
          {/* progress dots */}
          <div className="flex items-center gap-1">
            {TOUR_STEPS.map((_, i) => (
              <span key={i} className={`h-1.5 rounded-full transition-all ${i === idx ? 'w-4 bg-acorn-500' : 'w-1.5 bg-gray-300'}`} />
            ))}
          </div>
          <div className="flex items-center gap-1.5">
            <span className="text-[11px] text-gray-400 mr-1">{idx + 1} / {total}</span>
            {idx > 0 && (
              <button onClick={prev}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium border border-hairline text-gray-600 hover:bg-black/5">
                <ArrowLeft size={13} /> Back
              </button>
            )}
            <button onClick={onClose} className="px-2.5 py-1 rounded-lg text-xs text-gray-500 hover:text-gray-700">Skip</button>
            <button onClick={next}
              className="inline-flex items-center gap-1 px-3 py-1 rounded-lg text-xs font-medium bg-acorn-500 text-white hover:bg-acorn-600">
              {idx < total - 1 ? <>Next <ArrowRight size={13} /></> : 'Done'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
