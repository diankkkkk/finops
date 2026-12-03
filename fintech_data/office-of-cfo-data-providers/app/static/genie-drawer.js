// Beacon CFO copilot — global slide-over drawer (the floating "Ask CFO copilot" button).
// A thin shell around BeaconCopilotCore: this file owns only the drawer chrome (fab, overlay,
// open/close, full-screen, reset). All chat rendering + conversation logic lives in the core.
// The drawer is available on every page EXCEPT the dedicated full-page /conversational view.

(function () {
  // The full-page copilot is the chat on /conversational — don't also float the drawer there.
  if (location.pathname.startsWith("/conversational")) {
    document.addEventListener("DOMContentLoaded", () => {
      const fab = document.getElementById("genie-fab");
      if (fab) fab.style.display = "none";
    });
    return;
  }

  // Page-contextual starter questions, shown only in the empty state (before the first ask).
  const SAMPLES = {
    product: [
      "What are my highest and lowest margin products?",
      "What are the main cost drivers in my lowest-margin products?",
    ],
    usage: [
      "Who are my top 3 customers with the lowest utilization this month, and how can I upsell them?",
      "Which clients have the largest revenue leakage right now?",
    ],
    assurance: [
      "Why is there a billing discrepancy between recognized and invoiced for Quill Alpha Group?",
      "Which clients are over-billed this month, and what's causing it?",
    ],
    renewal: [
      "Which clients have the highest churn risk and the most revenue at risk?",
      "Which under-utilized clients are the best upsell candidates?",
    ],
  };
  function pageContext() {
    const p = location.pathname;
    if (p.startsWith("/assurance")) return "assurance";
    if (p.startsWith("/usage")) return "usage";
    if (p.startsWith("/clients") || p.startsWith("/approvals")) return "renewal";
    return "product";
  }

  const $ = (id) => document.getElementById(id);
  let cp = null;

  const isOpen = () => !$("genie-drawer").classList.contains("translate-x-full");

  // A small dot on the fab flags a background answer that arrived while the drawer was closed.
  function setBadge(on) {
    const fab = $("genie-fab");
    if (!fab) return;
    let dot = $("genie-fab-badge");
    if (on) {
      if (!dot) {
        dot = document.createElement("span");
        dot.id = "genie-fab-badge";
        dot.className = "absolute -top-1 -right-1 w-3.5 h-3.5 rounded-full bg-db-lava border-2 border-db-navy-deep animate-pulse";
        fab.style.position = "relative";
        fab.appendChild(dot);
      }
    } else if (dot) {
      dot.remove();
    }
  }

  function openDrawer() { $("genie-overlay").classList.remove("hidden"); $("genie-drawer").classList.remove("translate-x-full"); setBadge(false); setTimeout(() => cp && cp.focus(), 150); }
  function closeDrawer() { $("genie-drawer").classList.add("translate-x-full"); $("genie-overlay").classList.add("hidden"); }
  // Exposed so other UI (e.g. the toast, or a shortcut) can open the copilot.
  window.openBeaconCopilot = openDrawer;

  function toggleFullscreen() {
    const d = $("genie-drawer");
    const full = d.classList.toggle("genie-fullscreen");
    d.classList.toggle("sm:w-[440px]", !full);
    d.classList.toggle("sm:w-full", full);
  }

  document.addEventListener("DOMContentLoaded", () => {
    if ($("genie-agent-label")) $("genie-agent-label").textContent = BeaconCopilotCore.COPILOT;

    cp = BeaconCopilotCore.create({
      streamEl: $("genie-stream"),
      inputEl: $("genie-input"),
      sendEl: $("genie-send"),
      // One shared conversation across every page (and the full-page view).
      storeKey: "copilot:conversation",
      samples: SAMPLES[pageContext()] || [],
      placeholder: `Ask the ${BeaconCopilotCore.COPILOT}…`,
      isVisible: isOpen,
    });
    cp.renderAll();

    // Background answer landed while closed → flag the fab.
    window.addEventListener("copilot:answered", () => { if (!isOpen()) setBadge(true); });

    $("genie-fab").addEventListener("click", openDrawer);
    $("genie-close").addEventListener("click", closeDrawer);
    $("genie-reset").addEventListener("click", () => cp.reset());
    $("genie-fullscreen").addEventListener("click", toggleFullscreen);
    $("genie-overlay").addEventListener("click", closeDrawer);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && $("genie-lightbox").classList.contains("hidden")) closeDrawer();
    });
  });
})();
