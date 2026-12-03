// Full-page Beacon CFO copilot (/conversational). Thin controller over BeaconCopilotCore —
// same supervisor, same rendering as the drawer, but a dedicated single-page chat surface.
document.addEventListener("DOMContentLoaded", () => {
  const cp = BeaconCopilotCore.create({
    streamEl: document.getElementById("cc-stream"),
    inputEl: document.getElementById("cc-input"),
    sendEl: document.getElementById("cc-send"),
    // Same shared conversation as the floating drawer on every other page.
    storeKey: "copilot:conversation",
    placeholder: "Ask the Beacon CFO copilot anything…",
    isVisible: () => !document.hidden,
    // A cross-domain starter set covering the marquee workflows.
    samples: [
      "What are my highest and lowest margin products, and what's driving the low ones?",
      "Who are my top 3 lowest-utilization customers this month, and how do I upsell them?",
      "Which clients have the highest churn risk and the most revenue at risk?",
    ],
  });
  cp.renderAll();
  cp.focus();

  const reset = document.getElementById("cc-reset");
  if (reset) reset.addEventListener("click", () => cp.reset());
});
