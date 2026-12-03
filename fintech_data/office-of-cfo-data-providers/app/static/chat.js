// Dedicated full-page Genie chat. Messages append (oldest at top, newest at bottom),
// auto-scrolls to bottom on each new message.

const SUGGESTIONS = {
  product_pl: [
    "What is gross margin % by product family in the last 12 months?",
    "Compare gross margin to fully-loaded operating margin by product family.",
    "Which products have the highest personnel cost relative to revenue?",
    "Break down cloud cost by AWS, Azure, and GCP for the last month.",
  ],
  usage: [
    "Which 5 customers had the largest revenue leakage last month?",
    "Show ML-flagged overage anomalies for Tier 1 banks in the last quarter.",
    "Which clients have utilization under 30% and are up for renewal in 90 days?",
    "Compare Stratus Asset Management's utilization to other Tier 1 asset managers on ESGView.",
  ],
  renewal: [
    "Which 10 clients have the highest churn probability and what is their TTM revenue at risk?",
    "Show net margin % by segment for clients with revenue over $5M.",
    "List upsell candidates: under-utilized clients with positive net margin in Banks and Insurers.",
    "What is Stratus Asset Management Group's TTM revenue, by product, and what's their churn probability?",
  ],
};

let CURRENT_SPACE = (typeof INITIAL_SPACE !== 'undefined' && INITIAL_SPACE) || "renewal";
// Track an in-flight conversation per Genie space so follow-up questions carry context.
const CONVERSATIONS = {};   // { space_key: conversation_id }

function setSpace(key) {
  // Switching spaces drops the prior thread — each space has its own conversation thread.
  if (key !== CURRENT_SPACE) {
    document.getElementById("chat-stream").innerHTML = `<div class="text-center text-db-text-muted text-sm py-12">
      Conversation reset for the <span class="text-beacon-gold">${key.replace('_',' ')}</span> space. Ask a question to start.
    </div>`;
  }
  CURRENT_SPACE = key;
  document.querySelectorAll(".space-btn").forEach(b => {
    const active = b.dataset.space === key;
    b.classList.toggle("border-beacon-gold", active);
    b.classList.toggle("bg-beacon-gold/10", active);
  });
  const sug = document.getElementById("suggestions");
  sug.innerHTML = (SUGGESTIONS[key] || []).map(q => `
    <button class="suggestion w-full text-left px-3 py-2 text-sm bg-db-navy/60 hover:bg-db-navy rounded-lg border border-db-border" data-q="${q.replace(/"/g,'&quot;')}">${q}</button>
  `).join("");
  sug.querySelectorAll(".suggestion").forEach(b => b.addEventListener("click", () => sendMessage(b.dataset.q)));
}

function appendMessage(role, html) {
  const stream = document.getElementById("chat-stream");
  // Clear "pick a space" placeholder
  if (stream.children.length === 1 && stream.firstElementChild.textContent.includes("Pick a Genie")) {
    stream.innerHTML = "";
  }
  const wrap = document.createElement("div");
  wrap.className = role === "user"
    ? "flex justify-end"
    : "flex justify-start";
  const bubble = document.createElement("div");
  bubble.className = role === "user"
    ? "max-w-[80%] bg-beacon-blue/30 border border-beacon-blue/40 rounded-2xl rounded-tr-sm px-4 py-3 text-sm"
    : "max-w-[90%] bg-db-panel border border-db-border rounded-2xl rounded-tl-sm px-4 py-3 text-sm";
  bubble.innerHTML = html;
  wrap.appendChild(bubble);
  stream.appendChild(wrap);
  stream.scrollTop = stream.scrollHeight;
  return bubble;
}

async function sendMessage(question) {
  if (!question || !question.trim()) return;
  appendMessage("user", `<div>${question}</div>`);
  const thinkingBubble = appendMessage("genie", `<div class="text-db-text-muted italic">Genie is thinking…</div>`);

  try {
    const body = { question, space: CURRENT_SPACE };
    // Follow-up: send the existing conversation_id for this space so Genie has context
    if (CONVERSATIONS[CURRENT_SPACE]) body.conversation_id = CONVERSATIONS[CURRENT_SPACE];
    const resp = await fetch("/api/genie/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const text = await resp.text();
    let data;
    try { data = JSON.parse(text); }
    catch { throw new Error(`Non-JSON response (${resp.status}): ${text.slice(0,200)}`); }
    if (data.error) {
      thinkingBubble.innerHTML = `<div class="text-red-300"><strong>Genie error:</strong> ${data.type||'error'} — ${data.error}</div>`
        + (data.details ? `<details class="mt-2 text-xs"><summary class="cursor-pointer text-db-text-muted">details</summary><pre class="mt-1 bg-db-navy-deep p-2 rounded overflow-auto">${JSON.stringify(data.details, null, 2)}</pre></details>` : "");
      return;
    }
    // Remember this conversation for subsequent turns in this space
    if (data.conversation_id) CONVERSATIONS[CURRENT_SPACE] = data.conversation_id;
    thinkingBubble.innerHTML = renderGenieAnswer(data);
  } catch (e) {
    thinkingBubble.innerHTML = `<div class="text-red-300"><strong>Genie error:</strong> ${e.message}</div>`;
  }
}

function renderGenieAnswer(data) {
  let html = "";
  (data.attachments || []).forEach(a => {
    if (a.text) {
      html += `<div class="mb-2">${a.text.replace(/\n/g,'<br>')}</div>`;
    }
    if (a.query) {
      html += `<details class="mt-2 mb-2"><summary class="cursor-pointer text-xs text-db-text-muted">SQL generated</summary>
               <pre class="mt-1 text-[11px] bg-db-navy-deep text-emerald-200 p-3 rounded overflow-auto">${a.query}</pre></details>`;
    }
    if (a.columns && a.rows && a.rows.length) {
      html += `<div class="mt-2 overflow-x-auto"><table class="data-table w-full text-xs">
               <thead><tr>${a.columns.map(c=>`<th class="text-left p-1">${c}</th>`).join("")}</tr></thead>
               <tbody>${a.rows.map(r=>`<tr>${r.map(v=>`<td class="p-1">${v??""}</td>`).join("")}</tr>`).join("")}</tbody>
               </table></div>`;
    }
  });
  if (!html) html = `<div class="text-db-text-muted italic">No attachments returned.</div>`;
  return html;
}

document.addEventListener("DOMContentLoaded", () => {
  setSpace(CURRENT_SPACE);
  document.querySelectorAll(".space-btn").forEach(b => b.addEventListener("click", () => setSpace(b.dataset.space)));
  document.getElementById("chat-send").addEventListener("click", () => {
    const inp = document.getElementById("chat-input");
    const q = inp.value.trim();
    if (q) { sendMessage(q); inp.value = ""; }
  });
  document.getElementById("chat-input").addEventListener("keydown", e => {
    if (e.key === "Enter") document.getElementById("chat-send").click();
  });
});
