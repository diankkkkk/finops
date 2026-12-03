// Beacon CFO copilot — shared chat engine.
// Renders supervisor (/api/agent/ask) answers and drives a chat stream. Used by BOTH the
// slide-over drawer (genie-drawer.js) and the full-page view (conversational.js) so the
// rendering + conversation logic lives in exactly one place.
//
// Usage:
//   const cp = BeaconCopilotCore.create({
//     streamEl, inputEl, sendEl, storeKey, samples, placeholder, emptyHint
//   });
//   cp.renderAll(); cp.reset(); cp.focus();
window.BeaconCopilotCore = (function () {
  const COPILOT = "Beacon CFO copilot";

  // ---------- markdown → safe HTML ----------
  const escapeHtml = (s) => String(s ?? "").replace(/[&<>"]/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  function inlineMd(s) {
    s = escapeHtml(s);
    s = s.replace(/`([^`]+)`/g, '<code class="bg-db-navy-deep px-1 py-0.5 rounded text-[11px]">$1</code>');
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>');
    s = s.replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener" class="underline text-beacon-gold">$1</a>');
    return s;
  }
  const splitRow = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
  function mdTable(header, body) {
    return `<div class="overflow-x-auto my-2"><table class="data-table w-full text-xs">
      <thead><tr>${header.map(h => `<th class="text-left p-1">${inlineMd(h)}</th>`).join("")}</tr></thead>
      <tbody>${body.map(r => `<tr>${r.map(c => `<td class="p-1">${inlineMd(c)}</td>`).join("")}</tr>`).join("")}</tbody>
      </table></div>`;
  }
  function mdToHtml(md) {
    const lines = String(md || "").split(/\r?\n/);
    let html = "", i = 0;
    const isSep = (l) => /^\s*\|?[\s:-]+\|[\s:|-]*$/.test(l || "");
    while (i < lines.length) {
      const line = lines[i];
      if (/^\s*$/.test(line)) { i++; continue; }
      if (/\|/.test(line) && isSep(lines[i + 1])) {
        const header = splitRow(line); i += 2; const body = [];
        while (i < lines.length && /\|/.test(lines[i]) && !/^\s*$/.test(lines[i])) { body.push(splitRow(lines[i])); i++; }
        html += mdTable(header, body); continue;
      }
      if (/^\s*[-*]\s+/.test(line)) {
        const items = []; while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { items.push(lines[i].replace(/^\s*[-*]\s+/, "")); i++; }
        html += `<ul class="list-disc pl-5 space-y-0.5 my-1">${items.map(t => `<li>${inlineMd(t)}</li>`).join("")}</ul>`; continue;
      }
      if (/^\s*\d+\.\s+/.test(line)) {
        const items = []; while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) { items.push(lines[i].replace(/^\s*\d+\.\s+/, "")); i++; }
        html += `<ol class="list-decimal pl-5 space-y-0.5 my-1">${items.map(t => `<li>${inlineMd(t)}</li>`).join("")}</ol>`; continue;
      }
      const h = line.match(/^(#{1,6})\s+(.*)$/);
      if (h) { html += `<div class="font-bold mt-1">${inlineMd(h[2])}</div>`; i++; continue; }
      const para = [line]; i++;
      while (i < lines.length && !/^\s*$/.test(lines[i]) && !/^\s*[-*]\s+/.test(lines[i]) &&
             !/^\s*\d+\.\s+/.test(lines[i]) && !/^#{1,6}\s+/.test(lines[i]) &&
             !(/\|/.test(lines[i]) && isSep(lines[i + 1]))) { para.push(lines[i]); i++; }
      html += `<p class="my-1 leading-relaxed">${inlineMd(para.join(" "))}</p>`;
    }
    return html || `<p>${inlineMd(md)}</p>`;
  }

  // ---------- render a supervisor result ----------
  const fmtCell = (v) => {
    if (v === null || v === undefined) return "";
    const s = String(v);
    if (/^-?\d+\.\d{4,}$/.test(s)) return Number(s).toFixed(3);   // trim long floats
    return escapeHtml(s);
  };
  function resultTable(cols, rows) {
    if (!cols || !cols.length || !rows || !rows.length) return "";
    return `<div class="overflow-x-auto"><table class="data-table w-full text-xs">
      <thead><tr>${cols.map(c => `<th class="text-left p-1">${escapeHtml(c)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(r => `<tr>${r.map(c => `<td class="p-1">${fmtCell(c)}</td>`).join("")}</tr>`).join("")}</tbody>
      </table></div>`;
  }
  function agentsBadge(list) {
    if (!list || !list.length) return "";
    return `<div class="mb-2 flex flex-wrap items-center gap-1.5 text-[10px] text-db-text-muted">
      <span class="uppercase tracking-widest">Consulted</span>
      ${list.map(a => `<span class="px-1.5 py-0.5 rounded-full bg-db-navy-deep border border-db-border text-beacon-gold-soft">${escapeHtml(a)}</span>`).join("")}
    </div>`;
  }

  function buildGenieHtml(data) {
    const atts = data.attachments || [];
    const images = atts.filter(a => a.type === "viz" && a.image_data_uri);
    const queries = atts.filter(a => a.type === "query");
    const suggestions = atts.flatMap(a => a.type === "suggested_questions" ? (a.questions || []) : []);
    const extraText = atts.filter(a => a.type === "text" && a.content && a.content !== data.answer_text);
    let html = agentsBadge(data.agents_used);

    if (data.answer_text) html += `<div class="text-sm">${mdToHtml(data.answer_text)}</div>`;
    extraText.forEach(t => { html += `<div class="text-sm mt-2">${mdToHtml(t.content)}</div>`; });

    images.forEach(im => {
      html += `<figure class="mt-3">
        <img src="${im.image_data_uri}" alt="${escapeHtml(im.title || "Genie chart")}" title="Click to expand"
             class="genie-chart w-full rounded-lg border border-db-border bg-white/5 cursor-zoom-in hover:opacity-90 transition" />
        <figcaption class="text-[10px] text-db-text-muted mt-1 text-center">${escapeHtml(im.title || "Click chart to expand")}</figcaption>
      </figure>`;
    });

    // Supporting data is secondary to the written answer — tuck it behind a disclosure.
    queries.forEach(q => {
      const hasThoughts = (q.thoughts && q.thoughts.length) || q.description || q.sql;
      if (hasThoughts) {
        const thoughtHtml = (q.thoughts || []).map(t =>
          `<div class="mb-1.5"><span class="text-[9px] uppercase tracking-widest text-beacon-gold/80">${escapeHtml(t.type || "note")}</span>
            <div class="text-[11px] text-db-text-muted whitespace-pre-line">${escapeHtml(t.content || "")}</div></div>`).join("");
        html += `<details class="mt-3 group">
          <summary class="cursor-pointer text-[11px] text-db-text-muted hover:text-db-text flex items-center gap-1">
            <svg class="w-3 h-3 text-beacon-gold" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"/></svg>
            How the agent reasoned
          </summary>
          <div class="mt-2 pl-2 border-l border-db-border">${thoughtHtml}
            ${q.sql ? `<div class="mt-1"><div class="text-[9px] uppercase tracking-widest text-beacon-gold/80 mb-1">SQL</div>
              <pre class="text-[10px] bg-db-navy-deep text-emerald-200 p-2 rounded overflow-auto">${escapeHtml(q.sql)}</pre></div>` : ""}
          </div></details>`;
      }
      const table = resultTable(q.columns, q.rows);
      if (table) {
        const n = q.row_count || (q.rows ? q.rows.length : 0);
        html += `<details class="mt-2"><summary class="cursor-pointer text-[11px] text-db-text-muted hover:text-db-text">Show supporting data (${n} rows)</summary><div class="mt-1">${table}</div></details>`;
      }
    });

    if (suggestions.length) {
      html += `<div class="mt-3 space-y-1.5">
        <div class="text-[10px] uppercase tracking-widest text-db-text-muted">Follow-up</div>
        ${suggestions.map(qq => `<button class="genie-suggestion block w-full text-left text-[12px] px-2.5 py-1.5 rounded border border-db-border hover:bg-db-navy-deep" data-q="${escapeHtml(qq)}">${escapeHtml(qq)}</button>`).join("")}
      </div>`;
    }
    return html || `<div class="text-db-text-muted italic">No answer returned.</div>`;
  }

  // ---------- global chart lightbox (markup lives in _layout.html) ----------
  function openLightbox(src) {
    const lb = document.getElementById("genie-lightbox"), img = document.getElementById("genie-lightbox-img");
    if (!lb || !img) return;
    img.src = src; lb.classList.remove("hidden");
  }
  function closeLightbox() {
    const lb = document.getElementById("genie-lightbox"), img = document.getElementById("genie-lightbox-img");
    if (!lb || !img) return;
    lb.classList.add("hidden"); img.src = "";
  }
  // ---------- toast (background-answer notification) ----------
  function ensureToastHost() {
    let host = document.getElementById("copilot-toasts");
    if (!host) {
      host = document.createElement("div");
      host.id = "copilot-toasts";
      host.className = "fixed bottom-24 right-6 z-[70] flex flex-col gap-2 items-end";
      document.body.appendChild(host);
    }
    return host;
  }
  function toast(title, sub) {
    const host = ensureToastHost();
    const el = document.createElement("button");
    el.type = "button";
    el.className = "text-left max-w-xs bg-db-panel border border-beacon-gold/40 rounded-lg shadow-2xl px-4 py-3 " +
                   "hover:border-beacon-gold transition animate-[fadeIn_.3s_ease-out]";
    el.innerHTML = `<div class="flex items-center gap-2">
        <span class="w-2 h-2 rounded-full bg-beacon-gold"></span>
        <span class="text-sm font-bold text-beacon-gold">${escapeHtml(title)}</span>
      </div>
      ${sub ? `<div class="text-[11px] text-db-text-muted mt-1 truncate">${escapeHtml(sub)}</div>` : ""}
      <div class="text-[10px] text-db-text-muted mt-1">Click to view</div>`;
    const dismiss = () => { el.remove(); };
    el.addEventListener("click", () => {
      dismiss();
      if (window.openBeaconCopilot) window.openBeaconCopilot();   // open drawer where present
    });
    host.appendChild(el);
    setTimeout(dismiss, 12000);   // auto-dismiss
  }

  let _lightboxWired = false;
  function wireLightboxOnce() {
    if (_lightboxWired) return;
    _lightboxWired = true;
    const lb = document.getElementById("genie-lightbox");
    if (lb) lb.addEventListener("click", closeLightbox);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && lb && !lb.classList.contains("hidden")) closeLightbox();
    });
  }

  // ---------- factory: a chat instance bound to a set of DOM elements ----------
  function create(opts) {
    const streamEl = opts.streamEl;
    const inputEl = opts.inputEl;
    const sendEl = opts.sendEl;
    const STORE_KEY = opts.storeKey;
    const samples = opts.samples || [];
    const emptyHintText = opts.emptyHint ||
      `Ask ${COPILOT} anything about your product economics, usage &amp; leakage, or client renewals. It routes your question to the right data agents and answers in plain language.`;
    const busyLabel = opts.busyLabel || `${COPILOT} is analyzing…`;

    function loadState() {
      try {
        const s = JSON.parse(sessionStorage.getItem(STORE_KEY) || "null");
        if (s && Array.isArray(s.messages)) return { conversations: s.conversations || {}, messages: s.messages };
      } catch (e) { /* ignore */ }
      return { conversations: {}, messages: [] };
    }
    let STATE = loadState();

    function persist() {
      const attempt = (msgs) => sessionStorage.setItem(STORE_KEY, JSON.stringify({ ...STATE, messages: msgs }));
      try { attempt(STATE.messages); return; } catch (e) { /* too big */ }
      const trimmed = STATE.messages.map((m, i) => {
        if (m.role === "genie" && m.data && i < STATE.messages.length - 2) {
          return { ...m, data: { ...m.data, attachments: (m.data.attachments || []).map(a =>
            a.type === "viz" ? { ...a, image_data_uri: undefined } : a) } };
        }
        return m;
      });
      try { attempt(trimmed); } catch (e) {
        try { attempt(STATE.messages.slice(-4)); } catch (e2) { /* give up caching */ }
      }
    }

    function historyForApi() {
      return STATE.messages.map(m => m.role === "user"
        ? { role: "user", content: m.text }
        : { role: "assistant", content: (m.data && m.data.answer_text) || "" }
      ).filter(h => h.content).slice(-6);
    }

    function bubble(role) {
      const wrap = document.createElement("div");
      wrap.className = role === "user" ? "flex justify-end" : "flex justify-start";
      const b = document.createElement("div");
      b.className = role === "user"
        ? "max-w-[85%] bg-beacon-blue/30 border border-beacon-blue/40 rounded-2xl rounded-tr-sm px-3.5 py-2.5 text-sm"
        : "max-w-[95%] bg-db-panel border border-db-border rounded-2xl rounded-tl-sm px-3.5 py-2.5 text-sm";
      wrap.appendChild(b);
      return { wrap, b };
    }
    function wireSuggestions(el) {
      el.querySelectorAll(".genie-suggestion").forEach(btn =>
        btn.addEventListener("click", () => sendMessage(btn.dataset.q)));
    }
    function renderMessage(m) {
      if (m.role === "user") {
        const { wrap, b } = bubble("user"); b.innerHTML = `<div>${escapeHtml(m.text)}</div>`; streamEl.appendChild(wrap);
      } else if (m.pending) {
        const { wrap, b } = bubble("genie");
        b.innerHTML = `<div class="inline-flex items-center gap-2 text-db-text-muted"><span class="skeleton inline-block w-28 h-3"></span><span class="text-[11px] italic">${busyLabel}</span></div>`;
        streamEl.appendChild(wrap);
      } else if (m.error) {
        const { wrap, b } = bubble("genie"); b.innerHTML = `<div class="text-red-300"><strong>Copilot error:</strong> ${escapeHtml(m.error)}</div>`; streamEl.appendChild(wrap);
      } else {
        const { wrap, b } = bubble("genie"); b.innerHTML = buildGenieHtml(m.data); wireSuggestions(b); streamEl.appendChild(wrap);
      }
      streamEl.scrollTop = streamEl.scrollHeight;
    }

    function emptyHint() {
      return `<div class="text-db-text-muted text-sm py-8 px-2">
        <p class="text-center">${emptyHintText}</p>
        ${samples.length ? `<div class="mt-5 space-y-2 max-w-xl mx-auto">
          <div class="text-[10px] uppercase tracking-widest text-db-text-muted">Try asking</div>
          ${samples.map(q => `<button class="genie-sample block w-full text-left text-[12px] px-2.5 py-2 rounded-lg border border-db-border hover:bg-db-navy-deep hover:border-beacon-gold/40" data-q="${escapeHtml(q)}">${escapeHtml(q)}</button>`).join("")}
        </div>` : ""}
      </div>`;
    }
    function wireSamples(el) {
      el.querySelectorAll(".genie-sample").forEach(b => b.addEventListener("click", () => sendMessage(b.dataset.q)));
    }
    function renderAll() {
      streamEl.innerHTML = "";
      if (!STATE.messages.length) { streamEl.innerHTML = emptyHint(); wireSamples(streamEl); return; }
      STATE.messages.forEach(renderMessage);
    }

    // Job ids currently being polled by THIS page instance (dedupe guard).
    const polling = new Set();

    function finishPending(msg, patch) {
      msg.pending = false;
      delete msg.jobId;
      Object.assign(msg, patch);
      persist();
      renderAll();
    }

    async function pollJob(msg) {
      const jid = msg.jobId;
      if (!jid || polling.has(jid)) return;
      polling.add(jid);
      const tick = async () => {
        try {
          const r = await fetch("/api/agent/result?job_id=" + encodeURIComponent(jid));
          if (r.status === 404) {
            polling.delete(jid);
            finishPending(msg, { error: "This answer was lost (the app restarted). Please ask again." });
            return;
          }
          const d = await r.json();
          if (d.status === "running") { setTimeout(tick, 2000); return; }
          polling.delete(jid);
          if (d.status === "error") {
            finishPending(msg, { error: `${d.type || "error"} — ${d.error}` });
            return;
          }
          // done
          if (d.result && d.result.conversations) STATE.conversations = d.result.conversations;
          finishPending(msg, { data: d.result });
          notifyAnswer(d.result, msg.question);
        } catch (e) {
          setTimeout(tick, 3000);   // transient network hiccup — keep trying
        }
      };
      tick();
    }

    // Resume any in-flight jobs (e.g. after navigating to another page mid-answer).
    function resumePending() {
      let changed = false;
      STATE.messages.forEach(m => {
        if (m.role === "genie" && m.pending) {
          if (m.jobId) pollJob(m);
          else { m.pending = false; m.error = "This question was interrupted. Please ask again."; changed = true; }
        }
      });
      if (changed) { persist(); renderAll(); }
    }

    async function sendMessage(question) {
      if (!question || !question.trim()) return;
      if (STATE.messages.length === 0) streamEl.innerHTML = "";  // clear hint
      const hist = historyForApi();   // snapshot BEFORE appending the new turn
      STATE.messages.push({ role: "user", text: question });
      const pending = { role: "genie", pending: true, jobId: null, question };
      STATE.messages.push(pending);
      renderAll();
      persist();

      try {
        const body = { question, page: location.pathname, history: hist, conversations: STATE.conversations };
        const resp = await fetch("/api/agent/ask_async", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
        });
        const data = await resp.json();
        if (data.error || !data.job_id) throw new Error(data.error || `submit failed (${resp.status})`);
        pending.jobId = data.job_id;
        persist();                    // job id is now durable — survives navigation
        pollJob(pending);
      } catch (e) {
        finishPending(pending, { error: e.message });
      }
    }

    // Notify when a background answer lands. Toast only when the chat isn't already on-screen
    // (so it's not noisy while you're watching it); always fire the event so the fab can badge.
    function notifyAnswer(result, question) {
      const visible = opts.isVisible ? opts.isVisible() : true;
      if (!visible || document.hidden) {
        const label = (result && result.agents_used && result.agents_used.length)
          ? "Answer ready · " + result.agents_used.join(", ") : "Your answer is ready";
        toast(label, question);
        try {
          if (window.Notification && Notification.permission === "granted") {
            new Notification("Beacon CFO copilot", { body: (result && result.answer_text || "Your answer is ready.").slice(0, 140) });
          }
        } catch (e) { /* ignore */ }
      }
      try { window.dispatchEvent(new CustomEvent("copilot:answered", { detail: { question } })); } catch (e) { /* ignore */ }
    }

    function reset() {
      STATE = { conversations: {}, messages: [] };
      persist(); renderAll(); if (inputEl) inputEl.focus();
    }
    function focus() { if (inputEl) inputEl.focus(); }

    // Wiring: send button, Enter key, chart lightbox (delegated so restored charts work too).
    wireLightboxOnce();
    if (inputEl) inputEl.placeholder = opts.placeholder || `Ask ${COPILOT}…`;
    if (sendEl && inputEl) {
      sendEl.addEventListener("click", () => {
        const q = inputEl.value.trim();
        if (q) { sendMessage(q); inputEl.value = ""; }
      });
      inputEl.addEventListener("keydown", (e) => { if (e.key === "Enter") sendEl.click(); });
    }
    streamEl.addEventListener("click", (e) => {
      const img = e.target.closest && e.target.closest("img.genie-chart");
      if (img) openLightbox(img.src);
    });

    // Pick up any answer still in flight from a previous page (background jobs survive nav).
    resumePending();

    return { sendMessage, renderAll, reset, focus, resumePending, get state() { return STATE; } };
  }

  return { create, buildGenieHtml, openLightbox, closeLightbox, COPILOT };
})();
