/**
 * Tiny pub/sub so any page can ask the floating ChatDock to open and
 * (optionally) send a prompt.
 *
 *    // From HomeView journey cards + starter chips, OperationsView banner:
 *    dockController.open();                      // expand the dock
 *    dockController.openAndSend("Why…");         // expand + auto-send
 *                                                // in the persistent dock
 *                                                // conversation
 *    dockController.newAndSend("Why…");          // create a fresh
 *                                                // conversation + send
 *
 * `openAndSend` continues the user's ongoing dock conversation (good for
 * "follow up"). `newAndSend` starts a new one (good for home-page entry
 * points where every click should be a clean demo).
 *
 * The dock subscribes on mount, drives its own `open` + `pending` state.
 */
type Request =
  | { action: 'open' }
  | { action: 'toggle' }
  | { action: 'askAbout' }
  | { action: 'openConversation'; id: string }
  | { action: 'send'; prompt: string; context?: string }
  | { action: 'new'; prompt: string; context?: string };

type Listener = (req: Request) => void;

class DockController {
  private listeners = new Set<Listener>();

  subscribe(fn: Listener): () => void {
    this.listeners.add(fn);
    return () => {
      this.listeners.delete(fn);
    };
  }

  open() {
    this.listeners.forEach((fn) => fn({ action: 'open' }));
  }

  toggle() {
    this.listeners.forEach((fn) => fn({ action: 'toggle' }));
  }

  /** Open the dock showing the current page's starter questions
   *  ("Ask about this" button in page headers). */
  askAbout() {
    this.listeners.forEach((fn) => fn({ action: 'askAbout' }));
  }

  // ── open-state broadcast (header button label) ──
  private isOpen = false;
  private openListeners = new Set<() => void>();
  setOpenState(v: boolean) {
    if (v === this.isOpen) return;
    this.isOpen = v;
    this.openListeners.forEach((fn) => fn());
  }
  getOpenState = () => this.isOpen;
  subscribeOpen = (fn: () => void) => {
    this.openListeners.add(fn);
    return () => {
      this.openListeners.delete(fn);
    };
  };

  /** Open the dock on a specific saved conversation (old /c/:id links). */
  openConversation(id: string) {
    this.listeners.forEach((fn) => fn({ action: 'openConversation', id }));
  }

  /** Open the dock's persistent conversation and send a prompt into it. */
  openAndSend(prompt: string, context?: string) {
    this.listeners.forEach((fn) => fn({ action: 'send', prompt, context }));
  }

  /** Start a fresh conversation in the dock and send a prompt into it. */
  newAndSend(prompt: string, context?: string) {
    this.listeners.forEach((fn) => fn({ action: 'new', prompt, context }));
  }
}

export const dockController = new DockController();
