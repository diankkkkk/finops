const state = {
  runId: localStorage.getItem("afcDemoRun"),
  events: [],
  source: null,
  startedAt: null,
  active: false,
  paused: false,
  activeLane: "personal",
  suiteView: "onboarding",
  restoredRisk: null,
  riskHistory: {},
  riskCases: [],
  selectedRiskCase: null,
  controls: {},
};
// The narrative deepens the banking relationship across three stages, in this order.
const LANE_ORDER = ["personal", "business", "charity"];
const STAGE_LABEL = { personal: "Personal", business: "Business", charity: "Non-profit" };
const ICE_STATION_RISK_CASE = {
  application_id: "BUS-0417",
  customer_id: "ORG-US-ICE-0417",
  lane: "business",
  display_name: "Ice Station Zebra Associates",
  aliases: "Ice Station Zebra",
  website: null,
  product: "Business checking",
  risk_profile_id: "STATIC-PROFILE-BUS-0417",
  risk_classification: "low",
  residual_risk: 1.42,
  scored_at: "2026-08-24T07:56:00Z",
  parent_run_id: null,
  profile: {
    risk_profile_id: "STATIC-PROFILE-BUS-0417",
    risk_classification: "low",
    risk_score: 1.42,
    inherent_risk: 1.56,
    controls_quality: 1.28,
    residual_risk: 1.42,
    score_completeness: 1,
    scoring_model_version: "det-2026.08-v2",
    risk_factors_version: "2026.08-v2",
    controls_quality_version: "2026.08-controls-v4",
    scored_at: "2026-08-24T07:56:00Z",
  },
};
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
let charityCapture = null;
let charityAudioContext = null;
let runGeneration = 0;

window.addEventListener("message", (event) => {
  const monitoringFrame = $("#monitoring-app");
  const investigationFrame = $("#investigations-app");
  if (event.origin !== location.origin) return;
  if (event.source === investigationFrame?.contentWindow && event.data?.type === "afc-open-disclosure") {
    openInvestigationModule("reporting");
    return;
  }
  if (event.source !== monitoringFrame?.contentWindow) return;
  if (event.data?.type === "afc-open-investigation") {
    openInvestigationModule("investigations");
    return;
  }
  if (event.data?.type !== "afc-monitoring-height") return;
  const height = Number(event.data.height);
  if (Number.isFinite(height) && height > 0)
    monitoringFrame.style.height = `${Math.max(height, window.innerHeight - 170)}px`;
});

function prepareCharityPlayback() {
  runGeneration += 1;
  const previous = charityCapture;
  charityCapture = null;
  if (previous?.previewTimer) window.clearInterval(previous.previewTimer);
  try { previous?.source?.stop(); } catch { /* already stopped */ }
  if (charityAudioContext && charityAudioContext.state !== "closed")
    charityAudioContext.close().catch(() => {});
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  charityAudioContext = new AudioContextClass();
  // This runs synchronously inside the Run/Start over click, while the browser
  // still considers audio playback user-authorized.
  charityAudioContext.resume().catch(() => {});

  const card = $("#customer-view [data-lane=\"charity\"]");
  if (!card) return runGeneration;
  const audio = card.querySelector(".call-audio");
  audio.pause();
  audio.onended = null;
  audio.removeAttribute("src");
  audio.load();
  audio.currentTime = 0;
  audio.dataset.playbackSeconds = "0";
  audio.muted = false;
  const start = card.querySelector(".start-call");
  delete start.dataset.autoStarted;
  start.disabled = false;
  start.textContent = "Call queued";
  const mute = card.querySelector(".mute-call");
  mute.textContent = "Mute";
  mute.setAttribute("aria-pressed", "false");
  card.querySelector(".call-state").textContent = "Ready";
  const consentStatus = card.querySelector(".call-head small");
  consentStatus.textContent = "Recorded · consent required";
  consentStatus.classList.remove("consent-confirmed");
  card.querySelector(".transcript").innerHTML = '<div class="placeholder">Waiting to start…</div>';
  const transcript = card.querySelector(".transcript");
  transcript.dataset.followLatest = "true";
  transcript.scrollTop = 0;
  card.querySelector(".transcript-follow").classList.add("hidden");
  const history = card.querySelector(".channel-history");
  delete history.dataset.callShown;
  return runGeneration;
}

function blobBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] || "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

async function apiError(response, fallback) {
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    const payload = await response.json().catch(() => ({}));
    if (payload.detail) return payload.detail;
  }
  return `${fallback} (HTTP ${response.status})`;
}

function wavSlice(audioBuffer, startSeconds, endSeconds, outputRate = 16000) {
  const firstFrame = Math.max(0, Math.floor(startSeconds * audioBuffer.sampleRate));
  const finalFrame = Math.min(audioBuffer.length, Math.floor(endSeconds * audioBuffer.sampleRate));
  const sourceFrames = finalFrame - firstFrame;
  const ratio = audioBuffer.sampleRate / outputRate;
  const sampleCount = Math.floor(sourceFrames / ratio);
  const buffer = new ArrayBuffer(44 + sampleCount * 2);
  const view = new DataView(buffer);
  const write = (position, value) => {
    for (let index = 0; index < value.length; index += 1)
      view.setUint8(position + index, value.charCodeAt(index));
  };
  write(0, "RIFF");
  view.setUint32(4, 36 + sampleCount * 2, true);
  write(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, outputRate, true);
  view.setUint32(28, outputRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  write(36, "data");
  view.setUint32(40, sampleCount * 2, true);
  for (let index = 0; index < sampleCount; index += 1) {
    const start = firstFrame + Math.floor(index * ratio);
    const end = Math.min(finalFrame, firstFrame + Math.max(start - firstFrame + 1, Math.floor((index + 1) * ratio)));
    let sum = 0;
    let values = 0;
    for (let channel = 0; channel < audioBuffer.numberOfChannels; channel += 1) {
      const samples = audioBuffer.getChannelData(channel);
      for (let input = start; input < end; input += 1) {
        sum += samples[input];
        values += 1;
      }
    }
    const sample = Math.max(-1, Math.min(1, sum / values));
    view.setInt16(44 + index * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}

function quietBoundary(audioBuffer, targetSeconds, radiusSeconds = 1) {
  const rate = audioBuffer.sampleRate;
  const windowFrames = Math.max(1, Math.floor(rate * 0.04));
  const first = Math.max(0, Math.floor((targetSeconds - radiusSeconds) * rate));
  const last = Math.min(audioBuffer.length - windowFrames, Math.floor((targetSeconds + radiusSeconds) * rate));
  let bestFrame = Math.floor(targetSeconds * rate);
  let bestEnergy = Number.POSITIVE_INFINITY;
  for (let frame = first; frame <= last; frame += windowFrames) {
    let energy = 0;
    for (let channel = 0; channel < audioBuffer.numberOfChannels; channel += 1) {
      const samples = audioBuffer.getChannelData(channel);
      for (let offset = 0; offset < windowFrames; offset += 1)
        energy += samples[frame + offset] ** 2;
    }
    if (energy < bestEnergy) {
      bestEnergy = energy;
      bestFrame = frame + Math.floor(windowFrames / 2);
    }
  }
  return bestFrame / rate;
}

async function beginCharityCall(audio, button, status, audioUrl, generation) {
  if (charityCapture || !state.runId || generation !== runGeneration) return;
  const runId = state.runId;
  const context = charityAudioContext;
  if (!context || context.state === "closed")
    throw new Error("Verification-call audio was not prepared for this run");
  charityCapture = { audio, context, generation, runId };
  button.disabled = true;
  button.textContent = "Call in progress";
  status.textContent = "Connecting";
  const started = await fetch(`/api/runs/${runId}/charity-call/start`, { method: "POST" });
  if (!started.ok) {
    status.textContent = await apiError(started, "Call could not start");
    button.disabled = false;
    button.textContent = "Start call";
    charityCapture = null;
    return;
  }
  const sourceResponse = await fetch(audioUrl);
  if (!sourceResponse.ok) throw new Error("Verification-call audio could not be loaded");
  const sourceBlob = await sourceResponse.blob();
  const decodedAudio = await context.decodeAudioData(await sourceBlob.arrayBuffer());
  if (generation !== runGeneration || runId !== state.runId) return;
  const source = context.createBufferSource();
  const gain = context.createGain();
  source.buffer = decodedAudio;
  gain.gain.value = audio.muted ? 0 : 1;
  source.connect(gain);
  gain.connect(context.destination);
  let sequence = 0;
  let uploadQueue = Promise.resolve();
  let uploadFailure = null;
  let finalizing = false;
  let clipStartSecond = 0;
  let playbackStartedAt = 0;

  const upload = (blob, clipSequence) => {
    const attempt = uploadQueue.then(async () => {
      if (uploadFailure) throw uploadFailure;
      if (generation === runGeneration) status.textContent = `Updating live transcript`;
      const response = await fetch(`/api/runs/${runId}/charity-call/chunks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sequence: clipSequence,
          mime_type: blob.type.split(";")[0],
          audio_b64: await blobBase64(blob),
        }),
      });
      if (!response.ok) throw new Error(await apiError(response, "Transcription failed"));
    });
    uploadQueue = attempt.catch((error) => {
      uploadFailure = error;
      if (generation === runGeneration)
        status.textContent = `Live transcription failed · ${error.message}`;
      throw error;
    });
    return attempt;
  };
  const finish = async () => {
    if (finalizing) return;
    finalizing = true;
    if (generation === runGeneration) status.textContent = "Finalizing transcript";
    try {
      await uploadQueue;
      const response = await fetch(`/api/runs/${runId}/charity-call/complete`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mime_type: sourceBlob.type.split(";")[0] || "audio/mp4",
          audio_b64: await blobBase64(sourceBlob),
        }),
      });
      if (!response.ok) throw new Error(await apiError(response, "Call could not complete"));
      if (generation === runGeneration) status.textContent = "Transcript complete";
    } catch (error) {
      if (generation === runGeneration) status.textContent = error.message;
    } finally {
      if (charityCapture?.generation === generation) charityCapture = null;
      source.disconnect();
      gain.disconnect();
    }
  };
  const previewTimer = window.setInterval(() => {
    const playbackSecond = Math.min(decodedAudio.duration, context.currentTime - playbackStartedAt);
    audio.dataset.playbackSeconds = String(playbackSecond);
    try { audio.currentTime = playbackSecond; } catch { /* metadata still loading */ }
    const targetSecond = clipStartSecond + 6;
    if (playbackSecond < targetSecond + 1) return;
    const clipEndSecond = quietBoundary(decodedAudio, targetSecond);
    upload(wavSlice(decodedAudio, clipStartSecond, clipEndSecond), sequence++)
      .catch((error) => {
        if (generation === runGeneration) status.textContent = error.message;
      });
    clipStartSecond = clipEndSecond;
  }, 500);
  source.onended = () => {
    window.clearInterval(previewTimer);
    audio.dataset.playbackSeconds = String(decodedAudio.duration);
    try { audio.currentTime = decodedAudio.duration; } catch { /* metadata still loading */ }
    if (generation === runGeneration) status.textContent = "Finalizing transcript";
    finish();
  };
  charityCapture = { audio, context, source, gain, previewTimer, generation, runId };
  await context.resume();
  if (context.state !== "running") {
    window.clearInterval(previewTimer);
    charityCapture = null;
    source.disconnect();
    gain.disconnect();
    throw new Error("Verification-call audio could not resume");
  }
  if (generation !== runGeneration || runId !== state.runId) {
    window.clearInterval(previewTimer);
    charityCapture = null;
    source.disconnect();
    gain.disconnect();
    return;
  }
  status.textContent = "Listening and transcribing";
  playbackStartedAt = context.currentTime;
  source.start();
}

async function configureNavigation() {
  $$('[data-pending-module]').forEach((link) => {
    link.onclick = (event) => event.preventDefault();
  });
  $("#agent-ledger-nav").onclick = async (event) => {
    event.preventDefault();
    await showSuiteView("ledger");
    openLedgerRoute("/case-types");
  };
  $("#risk-model-nav").onclick = (event) => {
    event.preventDefault();
    showSuiteView("risk");
  };
  $("#monitoring-nav").onclick = (event) => {
    event.preventDefault();
    showSuiteView("monitoring");
  };
  $("#payment-network-nav").onclick = async (event) => {
    event.preventDefault();
    await showSuiteView("payment-network");
  };
  $("#investigations-nav").onclick = async (event) => {
    event.preventDefault();
    await openInvestigationModule("investigations");
  };
  $("#reporting-nav").onclick = async (event) => {
    event.preventDefault();
    await openInvestigationModule("reporting");
  };
  $("#insights-nav").onclick = async (event) => {
    event.preventDefault();
    await openInvestigationModule("insights");
  };
  $("#insights-2-nav").onclick = async (event) => {
    event.preventDefault();
    const frame = $("#insights-2-app");
    if (frame.getAttribute("src") === "about:blank") frame.src = "/insights-2";
    await showSuiteView("insights-2");
  };
  $("#onboarding-nav").onclick = (event) => {
    event.preventDefault();
    showSuiteView("onboarding");
  };
}
async function openInvestigationModule(module) {
  await showSuiteView(module);
  const frame = $("#investigations-app");
  const activate = () => {
    if (typeof frame.contentWindow?.switchModule !== "function") return false;
    frame.contentWindow.switchModule(module);
    return true;
  };
  if (activate()) return;
  await new Promise((resolve) => frame.addEventListener("load", resolve, { once: true }));
  activate();
}
function openLedgerRoute(route) {
  const frame = $("#ledger-app");
  if (!frame.src.endsWith(route)) frame.src = route;
}
async function showSuiteView(view) {
  state.suiteView = view;
  $("#suite-lifecycle").classList.toggle("hidden", !["onboarding", "payment-network", "monitoring", "investigations"].includes(view));
  $("#suite-lifecycle").classList.toggle("module-stage", ["payment-network", "monitoring", "investigations"].includes(view));
  $("#payment-network-metrics").classList.toggle("hidden", view !== "payment-network");
  if (view === "payment-network") {
    $("#narrative-day")?.replaceChildren("Day —");
    setLifecycleStage("network");
    await loadPaymentNetworkLifecycle();
  } else if (view === "monitoring") {
    setLifecycleStage("monitor");
    $("#narrative-day")?.replaceChildren("Day 169");
  } else if (view === "investigations") {
    setLifecycleStage("investigate");
    $("#narrative-day")?.replaceChildren("Day 171");
  } else if (view === "onboarding") {
    setLifecycleStage("onboard");
    $("#narrative-day")?.replaceChildren(STAGE_LABEL[state.activeLane]);
  }
  $("#live-screen").classList.toggle("active", view === "onboarding");
  $("#risk-screen").classList.toggle("active", view === "risk");
  $("#ledger-screen").classList.toggle("active", view === "ledger");
  $("#monitoring-screen").classList.toggle("active", view === "monitoring");
  $("#payment-network-screen").classList.toggle("active", view === "payment-network");
  $("#investigations-screen").classList.toggle("active", ["investigations", "reporting", "insights"].includes(view));
  $("#insights-2-screen").classList.toggle("active", view === "insights-2");
  $("#onboarding-nav").classList.toggle("active", view === "onboarding");
  $("#risk-model-nav").classList.toggle("active", view === "risk");
  $("#agent-ledger-nav").classList.toggle("active", view === "ledger");
  $("#monitoring-nav").classList.toggle("active", view === "monitoring");
  $("#payment-network-nav").classList.toggle("active", view === "payment-network");
  $("#investigations-nav").classList.toggle("active", view === "investigations");
  $("#reporting-nav").classList.toggle("active", view === "reporting");
  $("#insights-nav").classList.toggle("active", view === "insights");
  $("#insights-2-nav").classList.toggle("active", view === "insights-2");
  if (view === "risk") {
    await Promise.all([restoreGovernedRisk(), loadRiskCases()]);
  }
}
async function loadPaymentNetworkLifecycle() {
  const response = await fetch("/payment-network/api/pn/state");
  if (!response.ok) throw new Error(`Screening lifecycle failed (${response.status})`);
  const data = await response.json();
  const day = Number(data?.subject?.business_day);
  if (!Number.isFinite(day)) throw new Error("Screening business day is unavailable");
  $("#narrative-day")?.replaceChildren(`Day ${day}`);
  $("#pn-tps").textContent = Number(data.counters.tps).toFixed(1);
  $("#pn-p99").textContent = `${Number(data.counters.p99_ms).toFixed(0)}ms`;
  $("#pn-screened").textContent = Number(data.counters.screened_today).toLocaleString();
  $("#pn-list-version").textContent = data.counters.list_version;
}
function setLifecycleStage(stage) {
  const order = ["onboard", "network", "monitor", "investigate", "file", "exit"];
  const current = order.indexOf(stage);
  $$('[data-lifecycle-stage]').forEach((item) => {
    const position = order.indexOf(item.dataset.lifecycleStage);
    item.classList.toggle("current", position === current);
    item.classList.toggle("complete", position >= 0 && position < current);
  });
}

function setActiveLane(lane) {
  state.activeLane = lane;
  $("#narrative-day")?.replaceChildren(STAGE_LABEL[lane]);
  $(".narrative-rail").dataset.activeLane = lane;
  $$('[data-lane]').forEach((card) =>
    card.classList.toggle("journey-hidden", card.dataset.lane !== lane),
  );
  renderTransport();
}

// The transport buttons drive the demo at the presenter's pace: play starts the run, pause freezes
// the live feed so nothing new appears while they talk, and back/forward move between the three
// relationship stages.
function renderTransport() {
  const playPause = $("#play-pause");
  if (!playPause) return;
  if (!state.active) {
    playPause.textContent = "▶";
    playPause.setAttribute("aria-label", "Play");
    playPause.title = "Play";
  } else {
    playPause.textContent = state.paused ? "▶" : "⏸";
    playPause.setAttribute("aria-label", state.paused ? "Resume" : "Pause");
    playPause.title = state.paused ? "Resume" : "Pause";
  }
  const index = LANE_ORDER.indexOf(state.activeLane);
  $("#nav-back").disabled = index <= 0;
  $("#nav-forward").disabled = !state.active || index >= LANE_ORDER.length - 1;
  $("#reset-run").classList.toggle("hidden", !state.active);
}

async function startRun() {
  const generation = prepareCharityPlayback();
  state.events = [];
  state.restoredRisk = null;
  state.activeLane = "personal";
  state.startedAt = Date.now();
  state.active = true;
  state.paused = false;
  $("#run-message").textContent = "Personal onboarding started. Business and non-profit are waiting.";
  render();
  const r = await fetch("/api/runs", { method: "POST" });
  const d = await r.json();
  if (!r.ok) {
    alert(d.detail || "Run failed to start");
    state.active = false;
    state.startedAt = null;
    if (generation === runGeneration && charityAudioContext?.state !== "closed")
      charityAudioContext.close().catch(() => {});
    render();
    return;
  }
  state.runId = d.run_id;
  localStorage.setItem("afcDemoRun", state.runId);
  connect(0);
  render();
}

async function cancelRun() {
  if (!state.active || !state.runId) return;
  const response = await fetch(`/api/runs/${state.runId}/cancel`, { method: "POST" });
  if (!response.ok) {
    alert(await apiError(response, "Run could not be cancelled"));
    return;
  }
  const snapshot = await fetch(`/api/runs/${state.runId}`);
  if (snapshot.ok) state.events = (await snapshot.json()).events;
  prepareCharityPlayback();
  finishClientRun();
  render();
}

$("#play-pause").onclick = async () => {
  if (!state.active) {
    await startRun();
    return;
  }
  state.paused = !state.paused;
  if (!state.paused) render();   // resume flushes anything buffered while frozen
  renderTransport();
};

$("#nav-forward").onclick = async () => {
  if (!state.active || !state.runId) return;
  const nextLane = LANE_ORDER[LANE_ORDER.indexOf(state.activeLane) + 1];
  if (!nextLane) return;
  const alreadyStarted = state.events.some((event) => event.lane === nextLane);
  if (!alreadyStarted) {
    if (nextLane === "charity") prepareCharityPlayback();
    const button = $("#nav-forward");
    button.disabled = true;
    const response = await fetch(`/api/runs/${state.runId}/lanes/${nextLane}/start`, { method: "POST" });
    const payload = await response.json();
    button.disabled = false;
    if (!response.ok) {
      alert(payload.detail || `${nextLane} could not start`);
      return;
    }
    $("#run-message").textContent = nextLane === "business"
      ? "Business onboarding started · A1A Car Wash. Personal continues in the background."
      : "Non-profit onboarding started · Blue Sky Trust. Earlier journeys continue in the background.";
  }
  setActiveLane(nextLane);
  render();
};

$("#nav-back").onclick = () => {
  const prevLane = LANE_ORDER[LANE_ORDER.indexOf(state.activeLane) - 1];
  if (!prevLane) return;
  setActiveLane(prevLane);
  render();
};

// The timeline nodes are navigation links: click one to jump to that stage. A stage already run is
// view-only; a later stage the run has not reached is started (forward-filling any prior stage), so
// any node is reachable in one click.
$$('[data-timeline-lane]').forEach((button) => {
  button.onclick = async () => {
    const lane = button.dataset.timelineLane;
    if (!lane || lane === state.activeLane) return;
    const started = (target) => target === "personal" || state.events.some((event) => event.lane === target);
    if (!started(lane)) {
      if (!state.active || !state.runId) return;
      const targetIndex = LANE_ORDER.indexOf(lane);
      for (let i = 1; i <= targetIndex; i++) {
        const stage = LANE_ORDER[i];
        if (started(stage)) continue;
        if (stage === "charity") prepareCharityPlayback();
        const response = await fetch(`/api/runs/${state.runId}/lanes/${stage}/start`, { method: "POST" });
        if (!response.ok) {
          alert(await apiError(response, `${stage} could not start`));
          return;
        }
      }
    }
    setActiveLane(lane);
    render();
  };
});

$("#reset-run").onclick = () => cancelRun();

async function restore() {
  if (!state.runId) {
    render();
    renderTransport();
    await restoreGovernedRisk();
    return;
  }
  const r = await fetch(`/api/runs/${state.runId}`);
  if (!r.ok) {
    localStorage.removeItem("afcDemoRun");
    state.runId = null;
    await restoreGovernedRisk();
    return;
  }
  const d = await r.json();
  state.events = d.events;
  state.active = d.active;
  state.activeLane = state.events.some((event) => event.details?.lane === "charity")
    ? "charity"
    : state.events.some((event) => event.details?.lane === "business")
      ? "business"
      : "personal";
  if (d.active) {
    state.startedAt = Date.parse(state.events[0]?.occurred_at) || Date.now();
  }
  render();
  renderTransport();
  if (d.active) connect(Math.max(0, ...state.events.map((e) => e.sequence)));
  else finishClientRun();
}
async function restoreGovernedRisk() {
  const response = await fetch("/api/risk/latest");
  if (!response.ok) return;
  const payload = await response.json();
  state.restoredRisk = payload.risk;
  state.riskHistory = payload.history || {};
  renderRisk();
}
async function loadRiskCases(query = "") {
  const response = await fetch(`/api/risk/cases?q=${encodeURIComponent(query)}`);
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    $("#risk-case-count").textContent = "Search unavailable";
    $("#risk-case-list").innerHTML = `<div class="risk-case-empty"><p>${escapeHtml(detail.detail || "Lakebase risk search failed")}</p></div>`;
    return;
  }
  const payload = await response.json();
  const normalizedQuery = query.trim().toLowerCase();
  const staticSearchText = [
    ICE_STATION_RISK_CASE.application_id,
    ICE_STATION_RISK_CASE.customer_id,
    ICE_STATION_RISK_CASE.display_name,
    ICE_STATION_RISK_CASE.aliases,
    ICE_STATION_RISK_CASE.product,
  ].join(" ").toLowerCase();
  const cases = payload.cases || [];
  const includeStatic = (!normalizedQuery || staticSearchText.includes(normalizedQuery))
    && !cases.some((item) => item.application_id === ICE_STATION_RISK_CASE.application_id);
  state.riskCases = includeStatic ? [...cases, ICE_STATION_RISK_CASE] : cases;
  renderRiskCases();
}
function renderRiskCases() {
  $("#risk-case-count").textContent = `${state.riskCases.length} case${state.riskCases.length === 1 ? "" : "s"}`;
  $("#risk-case-list").innerHTML = state.riskCases.length
    ? state.riskCases.map((item) => `<button type="button" class="risk-case-item ${state.selectedRiskCase?.application_id === item.application_id ? "selected" : ""}" data-risk-case="${escapeHtml(item.application_id)}"><span>${escapeHtml(item.application_id)} · ${escapeHtml(item.product)}</span><strong>${escapeHtml(item.display_name)}</strong><small>${escapeHtml(item.website || item.customer_id)}</small>${item.risk_classification ? `<em class="risk-band ${escapeHtml(item.risk_classification)}">${escapeHtml(String(item.risk_classification).toUpperCase())} · ${Number(item.residual_risk).toFixed(2)}</em>` : '<em class="risk-band">NOT SCORED</em>'}</button>`).join("")
    : '<div class="risk-case-empty"><p>No cases match this search.</p></div>';
  $$('[data-risk-case]').forEach((button) => {
    button.onclick = () => {
      state.selectedRiskCase = state.riskCases.find((item) => item.application_id === button.dataset.riskCase);
      $("#risk-case-empty").classList.add("hidden");
      $("#risk-detail-content").classList.remove("hidden");
      renderRiskCases();
      renderRisk();
    };
  });
}
let riskSearchTimer = null;
$("#risk-case-search").addEventListener("input", (event) => {
  window.clearTimeout(riskSearchTimer);
  riskSearchTimer = window.setTimeout(() => loadRiskCases(event.target.value), 180);
});
function finishClientRun() {
  state.active = false;
  state.paused = false;
  if (state.source) state.source.close();
  restoreGovernedRisk();
  renderTransport();
}
function connect(after) {
  if (state.source) state.source.close();
  state.source = new EventSource(
    `/api/runs/${state.runId}/events?after=${after}`,
  );
  state.source.addEventListener("progress", (e) => {
    const event = JSON.parse(e.data);
    if (!state.events.some((x) => x.sequence === event.sequence))
      state.events.push(event);
    if (!state.paused) render();   // paused: buffer the event, keep the screen frozen until resume
    const terminalRun =
      event.kind === "run" && ["completed", "failed", "cancelled"].includes(event.status);
    if (terminalRun) finishClientRun();
  });
}

function visible(kind) {
  return state.events.filter(
    (e) => e.visibility === kind || e.visibility === "both",
  );
}
function latestLifecycle(events) {
  const projected = [];
  const positions = new Map();
  for (const event of events) {
    if (event.kind !== "step") {
      projected.push(event);
      continue;
    }
    const key = `${event.lane}:${event.kind}:${event.title}`;
    if (positions.has(key)) projected[positions.get(key)] = event;
    else {
      positions.set(key, projected.length);
      projected.push(event);
    }
  }
  return projected;
}
function render() {
  setActiveLane(state.activeLane);
  $("#run-id").textContent = state.runId || "—";
  const run = state.events.find(
    (e) => e.kind === "run" && e.status === "running",
  );
  if (run) {
    const narrative = {
      personal: "personal onboarding is active",
      business: "A1A Car Wash onboarding is active; personal continues in the background",
      charity: "Blue Sky Trust onboarding is active; earlier journeys continue in the background",
    }[state.activeLane];
    $("#run-message").textContent = `Live execution · ${narrative}`;
  }
  const final = [...state.events]
    .reverse()
    .find(
      (e) => e.kind === "run" && ["completed", "failed", "cancelled"].includes(e.status),
    );
  if (final)
    $("#run-message").textContent =
      final.status === "completed"
        ? `Onboarding complete · ${final.summary} · Agent Ledger continues offline`
        : final.status === "cancelled"
          ? "Onboarding cancelled · ready to start over"
          : `Onboarding stopped · ${final.summary} · review the failed steps`;
  const terminalLedger = [...state.events]
    .reverse()
    .find((e) => e.kind === "ledger" && ["ready", "failed"].includes(e.status));
  if (terminalLedger)
    $("#run-message").textContent =
      `Live execution complete · Agent Ledger ${terminalLedger.status} · personal → business → non-profit onboarded`;
  renderCustomer();
  renderOperations();
  renderRisk();
  const completedChecks = state.events.filter(
    (e) => e.kind === "step" && e.status === "completed",
  );
  const checksByLane = LANE_ORDER
    .map((lane) => `${STAGE_LABEL[lane]} ${completedChecks.filter((event) => event.lane === lane).length}`)
    .join(" · ");
  $("#step-count").textContent = checksByLane;
  $("#step-count-label").textContent = "Completed controls by journey";
  $("#human-count").textContent = state.events.filter(
    (e) => e.kind === "human" && e.status === "completed",
  ).length;
  const ledger = [...state.events].reverse().find((e) => e.kind === "ledger");
  $("#ledger-status").textContent = ledger
    ? ledger.status.toUpperCase()
    : "WAITING";
}
const riskMeta = {
  personal: ["PERS-8841", "Personal checking"],
  business: ["BUS-2207", "A1A Car Wash LLC"],
  charity: ["NPO-0417", "Blue Sky Trust Inc."],
};
function riskLane(lane) {
  const events = state.events.filter((e) => e.lane === lane && e.kind === "step");
  const score = [...events].reverse().find((e) =>
    ["Score risk", "Score business risk", "Score non-profit risk"].includes(e.title),
  );
  if (!score) return state.restoredRisk?.lanes?.[lane] || { status: "not_started" };
  if (score.status !== "completed") return { status: score.status, error: score.summary };
  if (!score.details?.result || !score.details?.features)
    return { status: "unavailable", error: "Score result is incomplete" };
  return { status: "complete", ...score.details };
}
function selectedCaseRisk(lanes) {
  const selected = state.selectedRiskCase;
  if (!selected) return null;
  const profile = typeof selected.profile === "string"
    ? JSON.parse(selected.profile || "{}")
    : (selected.profile || {});
  const projected = {
    ...profile,
    risk_profile_id: selected.risk_profile_id || profile.risk_profile_id,
    risk_classification: selected.risk_classification || profile.risk_classification,
    residual_risk: selected.residual_risk ?? profile.residual_risk,
    scored_at: selected.scored_at || profile.scored_at,
  };
  const narrativeLane = {
    "PERS-8841": "personal", "BUS-2207": "business", "NPO-0417": "charity",
  }[selected.application_id];
  const live = narrativeLane ? lanes[narrativeLane] : null;
  const result = live?.status === "complete" && live.result.risk_profile_id === projected.risk_profile_id
    ? { ...projected, ...live.result }
    : projected;
  return result.risk_profile_id ? { status: "complete", result } : { status: "not_started" };
}

function renderRisk() {
  const lanes = Object.fromEntries(["personal", "business", "charity"].map((lane) => [lane, riskLane(lane)]));
  const completed = Object.entries(lanes).filter(([, lane]) => lane.status === "complete");
  const selected = state.selectedRiskCase;
  const selectedItem = selectedCaseRisk(lanes);
  const displayed = selected ? [[selected.lane, selectedItem]] : Object.entries(lanes);
  const displayedComplete = displayed.filter(([, item]) => item?.status === "complete");
  const highest = [...displayedComplete].sort((a, b) => Number(b[1].result.residual_risk) - Number(a[1].result.residual_risk))[0];
  const focus = selectedItem?.result || completed[0]?.[1].result;

  $("#risk-run-id").textContent = selected
    ? (selected.parent_run_id || (selected.application_id.startsWith("SYN-") ? "Synthetic population" : "Run linkage unavailable"))
    : state.runId || (state.restoredRisk ? "Governed latest" : "No run");
  $("#risk-completed").textContent = selected ? (selectedItem?.status === "complete" ? "Scored" : "Not scored") : `${completed.length} of 3`;
  $("#risk-highest").textContent = highest
    ? `${Number(highest[1].result.residual_risk).toFixed(2)} · ${String(highest[1].result.risk_classification).toUpperCase()}`
    : "—";
  // The raw UC alias (e.g. "det-2026.08-v4-investigations-preserve-onboarding") reads like a debug
  // string on screen — show the clean version, keep the full alias as a hover tooltip for provenance.
  const setVersion = (id, raw, fallback) => {
    const el = $(id); if (!el) return;
    el.textContent = raw ? prettyVersion(raw) : fallback;
    el.title = raw || "";
  };
  setVersion("#risk-model-version", focus?.scoring_model_version, "Waiting for score");
  setVersion("#risk-method-version", focus?.risk_factors_version, "—");
  setVersion("#governance-champion", focus?.scoring_model_version, "Unavailable");
  $("#governance-lineage").textContent = focus ? "Complete" : "Waiting";
  $("#controls-copy").textContent = Number.isFinite(Number(focus?.controls_quality))
    ? `Calculated composite ${Number(focus.controls_quality).toFixed(2)} (${focus.controls_quality_version || "version unavailable"}). Lower scores mean stronger controls. If controls are at least as strong as inherent risk, residual risk is their mean; otherwise residual risk remains equal to inherent risk.`
    : "Controls decomposition is unavailable for this projected score.";
  $("#controls-components").innerHTML = (focus?.controls_quality_components || []).map((component) =>
    `<p><b>${escapeHtml(component.control_domain.replaceAll("_", " "))}</b> ${Number(component.score).toFixed(2)} · ${(Number(component.weight) * 100).toFixed(0)}%</p>`
  ).join("");

  $("#risk-selected-case").innerHTML = selected
    ? `<span>${escapeHtml(selected.application_id)} · ${escapeHtml(selected.customer_id)}</span><h2>${escapeHtml(selected.display_name)}</h2><p>${escapeHtml(selected.product)}${selected.website ? ` · ${escapeHtml(selected.website)}` : ""}</p>`
    : "";
  const riskNumber = (value) => Number.isFinite(Number(value)) ? Number(value).toFixed(2) : "—";
  $("#risk-rows").innerHTML = displayed.map(([lane, item]) => {
    const [account, product] = selected
      ? [selected.application_id, selected.product]
      : riskMeta[lane];
    if (!item || item.status !== "complete") return `<tr class="risk-pending"><td><b>${escapeHtml(account)}</b><small>${escapeHtml(product)}</small></td><td colspan="8">No risk assessment has run</td></tr>`;
    const r = item.result, c = r.category_scores;
    const w = r.category_weights || {};
    const scoreCell = (category) => c?.[category]
      ? `${Number(c[category].score).toFixed(2)}<small>${w[category] == null ? "weight unavailable" : `${(Number(w[category]) * 100).toFixed(0)}% weight`}</small>`
      : `—<small>not stored in projection</small>`;
    return `<tr class="risk-complete" data-risk-lane="${lane}"><td><b>${escapeHtml(account)}</b><small>${escapeHtml(product)}</small></td><td>${scoreCell("customer")}</td><td>${scoreCell("product")}</td><td>${scoreCell("channel")}</td><td>${scoreCell("geography")}</td><td><b>${riskNumber(r.inherent_risk)}</b></td><td>${riskNumber(r.controls_quality)}</td><td><b>${riskNumber(r.residual_risk)}</b></td><td><span class="risk-band ${escapeHtml(r.risk_classification || "")}">${escapeHtml(String(r.risk_classification || "unavailable").toUpperCase())}</span></td></tr>`;
  }).join("");
  $$("[data-risk-lane]").forEach((row) => row.onclick = () =>
    renderRiskExplanation(row.dataset.riskLane, selected ? selectedItem : lanes[row.dataset.riskLane], selected));
  if (selected && selectedItem?.status === "complete")
    renderRiskExplanation(selected.lane, selectedItem, selected);
  else if (completed.length && !$("#risk-explanation").dataset.selected)
    renderRiskExplanation(completed[0][0], completed[0][1]);
}
function renderRiskExplanation(lane, item, selected = null) {
  if (!item?.result) return;
  $("#risk-explanation").dataset.selected = lane;
  const r = item.result;
  const title = selected?.display_name || riskMeta[lane][1];
  if (!r.category_scores) {
    $("#risk-explanation").innerHTML = `<div class="risk-explanation-head"><div><span>GOVERNED SCORE HISTORY</span><h2>${escapeHtml(title)}</h2></div><p>Profile <b>${escapeHtml(r.risk_profile_id)}</b> · scored ${escapeHtml(r.scored_at || "time unavailable")}</p></div><p>The durable headline score and pinned methodology were restored from the Risk Engine-owned history. Category and factor decomposition belonged to the live endpoint result and is not stored in the current governed contract; run onboarding to inspect it here.</p>`;
    return;
  }
  $("#risk-explanation").innerHTML = `<div class="risk-explanation-head"><div><span>FACTOR EVIDENCE</span><h2>${escapeHtml(title)}</h2></div><p>Completeness <b>${(Number(r.score_completeness) * 100).toFixed(0)}%</b> · Country pin <b>${escapeHtml(r.country_risk_id || "Unavailable")}</b></p></div><div class="factor-grid">${Object.entries(r.category_scores).map(([category, value]) => `<article><h3>${escapeHtml(category)}</h3><strong>${Number(value.score).toFixed(2)}</strong>${value.contributions.map((factor) => `<p class="${factor.present ? "" : "absent"}"><b>${escapeHtml(factor.factor_name.replaceAll("_", " "))}</b><span>${factor.present ? `value ${Number(factor.feature_value).toFixed(2)} · weight ${Number(factor.factor_weight).toFixed(2)}` : "Not observed — excluded"}</span></p>`).join("")}</article>`).join("")}</div>`;
}
function transcriptHtml(text) {
  return (
    String(text || "")
      .split("\n")
      .filter(Boolean)
      .map((line) => {
        const match = line.match(/^\[(\d\d:\d\d:\d\d)\]\s+([^:]+):\s*(.*)$/);
        if (match) {
          const customer = match[2].includes("WALTER");
          return `<div class="turn ${customer ? "customer" : "agent"}"><span>${escapeHtml(match[1])} · ${customer ? "Walter White" : "Meridian"}</span><p>${escapeHtml(match[3])}</p></div>`;
        }
        const live = line.match(/^\s*(REPRESENTATIVE|WALTER)\s*:\s*(.*)$/i);
        const customer = live?.[1].toUpperCase() === "WALTER";
        return `<div class="turn ${customer ? "customer" : "agent"}"><span>${customer ? "Walter White" : live ? "Meridian" : "Live transcript"}</span><p>${escapeHtml(live?.[2] || line)}</p></div>`;
      })
      .join("") +
    `<div class="call-foot">Recorded for verification · consent captured · live speech recognition</div>`
  );
}
function laneDurationMs(lane) {
  const laneEvents = state.events.filter((event) => event.lane === lane);
  if (!laneEvents.length) return null;
  const started = Date.parse(laneEvents[0].occurred_at);
  const completed = laneEvents.find(
    (event) =>
      event.kind === "lane" && ["completed", "failed"].includes(event.status),
  );
  if (!completed) return null;
  return Math.max(0, Date.parse(completed.occurred_at) - started);
}
function setMetric(card, name, value) {
  const element = card.querySelector(`[data-metric="${name}"]`);
  if (element) element.textContent = value;
}
function emailThreadHtml(thread) {
  return String(thread || "")
    .split(/\n---\n/)
    .filter((message) => message.trim())
    .map((message) => {
      const from = message.match(/^From:\s*(.+)$/m)?.[1] || "";
      const to = message.match(/^To:\s*(.+)$/m)?.[1] || "";
      const subject = message.match(/^Subject:\s*(.+)$/m)?.[1] || "";
      const body = message.split("\n\n").slice(1).join("\n\n").trim();
      const attachments = [...body.matchAll(/([\w-]+\.pdf)/g)].map(
        (match) => match[1],
      );
      const cleanBody = body.replace(/Attachments:.*$/ms, "").trim();
      return `<article class="email-message"><div class="gmail-sender"><span>${escapeHtml(from[0]?.toUpperCase() || "M")}</span><div><b>${escapeHtml(subject)}</b><small>${escapeHtml(from)} to ${escapeHtml(to)}</small></div></div><p>${escapeHtml(cleanBody)}</p>${attachments.length ? `<div class="gmail-attachments">${attachments.map((name) => `<span><i>PDF</i>${escapeHtml(name)}</span>`).join("")}</div>` : ""}</article>`;
    })
    .join("");
}
function populateWebForm(card, populated) {
  card.querySelectorAll(".web-form strong[data-value]").forEach((field) => {
    field.textContent = populated ? field.dataset.value : "";
  });
}
function renderCustomer() {
  for (const lane of ["personal", "business", "charity"]) {
    const card = $(`#customer-view [data-lane="${lane}"]`);
    const events = visible("customer").filter((e) => e.lane === lane);
    const feed = card.querySelector(".customer-feed");
    feed.innerHTML = events
      .filter((event) => event.kind !== "call_transcript")
      .map(
        (e) =>
          `<div class="customer-event"><div><strong>${escapeHtml(e.title)}</strong><span>${escapeHtml(e.summary)}</span></div></div>`,
      )
      .join("");
    const status = card.querySelector(".lane-status");
    status.textContent = events.length
      ? events.some((e) => /opened/.test(e.title))
        ? "Complete"
        : "In progress"
      : state.active
        ? "Starting"
        : "Waiting";
    const latest = [...events].reverse().find((event) => event.kind !== "call_transcript");
    if (latest && lane === "personal") {
      const p = card.querySelector(".placeholder");
      if (p) p.textContent = latest.summary;
    }
    if (lane === "personal") {
      const messages = [];
      if (events.some((e) => e.title === "Mobile application submitted")) {
        messages.push([
          "bank",
          "Hello. I’m Meridian’s onboarding assistant. What name should I use for your application?",
        ]);
        messages.push([
          "customer",
          "Hello. I’m Walter H. White from Albuquerque, New Mexico.",
        ]);
        messages.push([
          "bank",
          "Thanks, Walter. Please scan the front and back of your driver licence.",
        ]);
      }
      if (events.some((e) => e.title === "Identity document captured")) {
        messages.push(["customer", "", "licence"]);
      }
      if (events.some((e) => e.title === "Proof of address requested")) {
        messages.push([
          "bank",
          "Thanks, Walter. We also need a recent proof of residential address. Please upload a utility statement or bank statement.",
        ]);
      }
      if (events.some((e) => e.title === "Proof of address captured")) {
        messages.push(["customer", "", "utility"]);
        messages.push(["bank", "Thank you. We’re verifying your identity and residential address."]);
      }
      if (events.some((e) => e.title === "Personal checking opened")) {
        messages.push([
          "bank",
          "You’re all set. Personal checking ••8841 is ready to use.",
        ]);
      }
      card.querySelector(".mobile-chat").innerHTML = messages
        .map(([who, text, kind]) => {
          if (kind === "licence") return `<div class="chat-msg customer licence-upload"><div class="licence-card"><div class="licence-state">NEW MEXICO <b>DRIVER LICENSE</b></div><div class="licence-body"><img class="licence-photo" src="/onboarding-assets/walter-white-id-portrait.png" alt="Walter White identification portrait"><div><b>WHITE, WALTER H</b><small>308 NEGRA ARROYO LN</small><small>ALBUQUERQUE NM</small><em>DL ·••• 1902</em></div></div></div><small class="upload-confirmation">Front and back uploaded</small></div>`;
          if (kind === "utility") return `<div class="chat-msg customer licence-upload"><div class="utility-card"><header><b>ALBUQUERQUE GAS &amp; ELECTRIC</b><span>UTILITY STATEMENT</span></header><strong>Walter Hartwell White</strong><small>308 Negra Arroyo Lane · Albuquerque, NM 87104</small><small>Account AGE-308-1902 · August 2026</small><div class="utility-total"><span>AMOUNT DUE</span><b>$184.17</b></div></div><small class="upload-confirmation">Proof of address uploaded</small></div>`;
          return `<div class="chat-msg ${who}">${escapeHtml(text)}</div>`;
        })
        .join("");
      setMetric(card, "messages", messages.length);
      setMetric(
        card,
        "documents",
        Number(events.some((e) => e.title === "Identity document captured")) +
          Number(events.some((e) => e.title === "Proof of address captured")),
      );
      setMetric(
        card,
        "humans",
        events.filter((e) => e.kind === "human" && e.status === "completed").length,
      );
      setMetric(card, "elapsed", formatMs(laneDurationMs(lane)));
    }
    if (lane === "business") {
      const email = [...events]
        .reverse()
        .find((e) => e.details?.surface === "email");
      const submitted = events.some(
        (e) => e.details?.surface === "business_web",
      );
      populateWebForm(card, submitted);
      const submit = card.querySelector(".web-form button");
      submit.disabled = true;
      submit.textContent = submitted ? "Application submitted" : "Continue";
      const gmailWindow = card.querySelector(".gmail-window");
      const preview = card.querySelector(".email-preview");
      gmailWindow.classList.toggle("hidden", !email);
      if (email) {
        preview.innerHTML = emailThreadHtml(email.details.thread);
        preview.scrollTop = preview.scrollHeight;
        const history = card.querySelector(".channel-history");
        history.scrollTop = history.scrollHeight;
      }
      const extraction = state.events.find(
        (e) =>
          e.lane === lane &&
          e.status === "completed" &&
          Array.isArray(e.details?.documents),
      );
      setMetric(card, "updates", events.length);
      setMetric(card, "documents", extraction?.details.documents.length || 0);
      setMetric(
        card,
        "humans",
        state.events.filter(
          (e) =>
            e.lane === lane && e.kind === "human" && e.status === "completed",
        ).length,
      );
      setMetric(card, "elapsed", formatMs(laneDurationMs(lane)));
    }
    if (lane === "charity") {
      const call = events.find((e) => e.details?.transcript);
      const callReady = [...events].reverse().find((e) => e.details?.call_state === "ready");
      const fragments = events.filter((e) => e.kind === "call_transcript" && e.details?.text);
      const submitted = events.some(
        (e) => e.details?.surface === "charity_web",
      );
      populateWebForm(card, submitted);
      const submit = card.querySelector(".web-form button");
      submit.disabled = true;
      submit.textContent = submitted ? "Application submitted" : "Continue";
      card
        .querySelector(".document-request")
        .classList.toggle("hidden", !submitted);
      card.querySelector(".charity-call").classList.toggle("hidden", !callReady && !call);
      const callAudio = card.querySelector(".call-audio");
      const startCall = card.querySelector(".start-call");
      const muteCall = card.querySelector(".mute-call");
      const callState = card.querySelector(".call-state");
      const startPreparedCall = () => {
        let callGeneration = runGeneration;
        if (!charityAudioContext || charityAudioContext.state === "closed")
          callGeneration = prepareCharityPlayback();
        if (callAudio.getAttribute("src") !== callReady.details.audio_url)
          callAudio.setAttribute("src", callReady.details.audio_url);
        startCall.dataset.autoStarted = "true";
        startCall.disabled = true;
        startCall.textContent = "Starting call";
        beginCharityCall(
          callAudio, startCall, callState, callReady.details.audio_url, callGeneration,
        ).catch((error) => {
          if (callGeneration !== runGeneration) return;
          callState.textContent = error.message;
          startCall.disabled = false;
          startCall.textContent = "Retry call";
          delete startCall.dataset.autoStarted;
          if (charityCapture?.generation === callGeneration) charityCapture = null;
          renderTransport();
        });
      };
      startCall.onclick = startPreparedCall;
      muteCall.onclick = () => {
        callAudio.muted = !callAudio.muted;
        if (charityCapture?.gain)
          charityCapture.gain.gain.value = callAudio.muted ? 0 : 1;
        muteCall.textContent = callAudio.muted ? "Unmute" : "Mute";
        muteCall.setAttribute("aria-pressed", String(callAudio.muted));
      };
      if (callReady && !call) {
        if (callAudio.getAttribute("src") !== callReady.details.audio_url)
          callAudio.setAttribute("src", callReady.details.audio_url);
        if (!startCall.dataset.autoStarted && charityAudioContext?.state !== "closed")
          startPreparedCall();
        else if (!startCall.dataset.autoStarted) {
          startCall.disabled = false;
          startCall.textContent = "Start call";
          callState.textContent = "Ready";
        }
      }
      const liveTranscript = fragments.at(-1)?.details.text || "";
      const currentTranscript = call?.details.transcript || liveTranscript;
      const consentCaptured = /\b(?:yes[,.]?\s+)?i consent\b/i.test(currentTranscript);
      const consentStatus = card.querySelector(".call-head small");
      consentStatus.textContent = consentCaptured
        ? "Recorded · consent captured"
        : "Recorded · consent required";
      consentStatus.classList.toggle("consent-confirmed", consentCaptured);
      if (call || liveTranscript) {
        renderLiveTranscript(card, currentTranscript);
        const history = card.querySelector(".channel-history");
        if (!history.dataset.callShown) {
          history.dataset.callShown = "true";
          requestAnimationFrame(() =>
            history.scrollTo({ top: history.scrollHeight, behavior: "smooth" }),
          );
        }
      }
      if (call) {
        startCall.disabled = true;
        startCall.textContent = "Call complete";
        callState.textContent = `${call.details.clip_count || fragments.length} live updates · transcript complete`;
      }
      const extraction = state.events.find(
        (e) =>
          e.lane === lane &&
          e.status === "completed" &&
          Array.isArray(e.details?.documents),
      );
      const turns = String(call?.details.transcript || liveTranscript)
        .split("\n")
        .filter((line) => line.trim()).length;
      setMetric(card, "turns", turns);
      setMetric(card, "documents", extraction?.details.documents.length || 0);
      setMetric(
        card,
        "humans",
        state.events.filter(
          (e) =>
            e.lane === lane && e.kind === "human" && e.status === "completed",
        ).length,
      );
      setMetric(card, "elapsed", formatMs(laneDurationMs(lane)));
    }
  }
}
function renderOperations() {
  for (const lane of ["personal", "business", "charity"]) {
    const card = $(`#operations-view [data-lane="${lane}"]`);
    const events = latestLifecycle(
      visible("operations").filter(
        (e) => e.lane === lane && (e.kind === "step" || e.kind === "human"),
      ),
    );
    const status = card.querySelector(".lane-status");
    const laneCompleted = state.events.some(
      (event) =>
        event.lane === lane &&
        event.kind === "lane" &&
        event.status === "completed",
    );
    status.textContent = events.length
      ? laneCompleted
        ? "Complete"
        : "In progress"
      : state.active
        ? "Starting"
        : "Waiting";
    // Pre-list the full deterministic control set for this product; each control shows as pending
    // until a run event satisfies it (matched by title), then flips to its real status.
    const controls = state.controls[lane] || [];
    const eventByTitle = new Map(events.map((event) => [event.title, event]));
    const rows = controls.length
      ? controls.map((title) => eventByTitle.get(title) || { title, status: "pending", kind: "step" })
      : events;
    card.querySelector(".steps").innerHTML = rows
      .map(
        (e) => {
          const summary = String(e.summary || "");
          const compactSummary = summary.length <= 180
            ? `<small>${escapeHtml(summary)}</small>`
            : "";
          const documents = e.status === "completed" && Array.isArray(e.details?.documents)
            ? e.details.documents
            : [];
          const evidence = documents.length
            ? `<div class="step-evidence"><div class="evidence-label">Attached evidence · source artifact</div>${documents
                .map((doc) => renderEvidenceDocument(doc, e))
                .join("")}</div>`
            : "";
          const callGuidance = lane === "charity" && e.title === "Analyse verification call"
            ? renderCallGuidance()
            : "";
          return `<div class="step-group"><div class="step ${e.status} ${e.kind === "human" ? "human" : ""}"><i class="icon"></i><div><strong>${escapeHtml(e.title)}</strong>${compactSummary}</div><time>${e.duration_ms == null ? "" : formatMs(e.duration_ms)}</time></div>${evidence}${callGuidance}</div>`;
        },
      )
      .join("");
    const done = [...state.events]
      .reverse()
      .find(
        (e) => e.lane === lane && e.kind === "lane" && e.status === "completed",
      );
    const el = card.querySelector(".risk-result");
    if (done) {
      const risk = done.details.risk;
      el.className = `risk-result ready ${String(risk.risk_classification).toLowerCase()}`;
      el.textContent = `${Number(risk.residual_risk).toFixed(2)} ${String(risk.risk_classification).toUpperCase()} · TOTAL ${formatMs(laneDurationMs(lane))}`;
    } else {
      el.className = "risk-result";
      el.textContent = events.length ? "Risk pending" : "—";
    }
  }
}
const evidenceNames = {
  member_identity: "New Mexico driver licence",
  personal_proof_of_address: "Residential utility statement",
  articles_of_organization: "Articles of Organization",
  operating_agreement: "Operating Agreement",
  charity_determination_letter: "IRS determination letter",
  charity_funding_plan: "Initial funding plan",
};
function renderEvidenceDocument(doc, event) {
  const fixtureId = String(doc.fixture_id || "");
  const label = evidenceNames[fixtureId] || fixtureId.replaceAll("_", " ");
  const channel = String(doc.source_channel || "secure_upload").replaceAll("_", " ");
  const digest = String(doc.source_sha256 || "");
  const received = Number.isFinite(Number(doc.received_business_day))
    ? `Business day ${Number(doc.received_business_day)}`
    : formatEvidenceTime(event?.occurred_at);
  return `<details class="evidence-card"><summary><span>${escapeHtml(label)}</span><small>Open original</small></summary><div class="evidence-custody"><span><b>Received</b>${escapeHtml(received)}</span><span><b>Channel</b>${escapeHtml(channel)}</span><span><b>Extraction</b>Document AI verified</span><span title="${escapeHtml(digest)}"><b>SHA-256</b>${escapeHtml(digest ? `${digest.slice(0, 12)}…` : "Unavailable")}</span></div><img class="evidence-document" alt="${escapeHtml(label)}" src="/api/evidence/${encodeURIComponent(fixtureId)}" loading="lazy"></details>`;
}
function formatEvidenceTime(value) {
  const date = new Date(value || "");
  return Number.isNaN(date.getTime()) ? "Time unavailable" : date.toLocaleString();
}

const callRequirements = [
  { label: "Recording consent", asked: /consent/i, verified: /\bi consent\b/i, next: "Confirm consent to record and continue the verification call." },
  { label: "Purpose and beneficiaries", asked: /describe what|what .*does/i, verified: /cancer patients|treatment and medicine/i, next: "Ask what the charity does and who receives support." },
  { label: "Founder and initial funding", asked: /established|initial funding/i, verified: /eighteen thousand|18,?000|supplied .* personally/i, next: "Confirm who established the charity and supplied its initial funds." },
  { label: "Donors and donor geography", asked: /expect .*donat|who .*donate/i, verified: /family and friends|fundraising website|Arizona|Colorado/i, next: "Ask who will donate and from which locations." },
  { label: "Expected monthly volume", asked: /how much .*month|receive each month/i, verified: /four thousand to six thousand|4,?000.*6,?000/i, next: "Confirm the expected monthly receipt range." },
  { label: "Expected cash activity", asked: /collect cash/i, verified: /community events|one thousand dollars|bank transfer or card/i, next: "Ask whether the charity expects to collect cash." },
  { label: "Beneficiary governance", asked: /selects? the beneficiaries/i, verified: /three-person .*committee|no one approves .*alone/i, next: "Confirm who selects beneficiaries and who can approve assistance." },
  { label: "International payments and intermediaries", asked: /outside the United States|intermediar/i, verified: /Guatemala|Honduras|correspondents|Camino Aid Network/i, next: "Ask about international payments, intermediaries and approval controls." },
  { label: "Completeness confirmation", asked: /complete and accurate/i, verified: /yes,? it is complete and accurate/i, next: "Ask the customer to confirm that the information is complete and accurate." },
];
function renderCallGuidance() {
  const callEvents = state.events.filter((event) => event.lane === "charity");
  const transcript = String(
    [...callEvents].reverse().find((event) => event.details?.transcript)?.details.transcript
      || [...callEvents].reverse().find((event) => event.kind === "call_transcript")?.details?.text
      || "",
  );
  const statuses = callRequirements.map((requirement) => ({
    ...requirement,
    state: requirement.verified.test(transcript)
      ? "verified"
      : requirement.asked.test(transcript)
        ? "asked"
        : "pending",
  }));
  const verified = statuses.filter((requirement) => requirement.state === "verified").length;
  const next = statuses.find((requirement) => requirement.state !== "verified");
  return `<div class="call-guidance"><div class="call-guidance-head"><div><span>CALL REQUIREMENTS</span><strong>${verified} of ${statuses.length} verified</strong></div></div><div class="requirement-list">${statuses.map((requirement) => `<div class="requirement ${requirement.state}"><i></i><span>${escapeHtml(requirement.label)}</span><b>${requirement.state === "verified" ? "Verified" : requirement.state === "asked" ? "Asked" : "Not asked"}</b></div>`).join("")}</div><div class="next-best-action"><span>NEXT BEST ACTION</span><strong>${escapeHtml(next?.next || "All required information has been verified. Conclude the call.")}</strong></div></div>`;
}

function bindTranscriptFollow(card) {
  const transcript = card.querySelector(".transcript");
  const button = card.querySelector(".transcript-follow");
  if (transcript.dataset.followBound) return;
  transcript.dataset.followBound = "true";
  transcript.dataset.followLatest = "true";
  transcript.addEventListener("scroll", () => {
    if (transcript.dataset.autoScroll === "true") return;   // ignore our own repositioning
    const atBottom = transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight < 28;
    transcript.dataset.followLatest = String(atBottom);
    button.classList.toggle("hidden", atBottom);
  });
  button.onclick = () => {
    transcript.dataset.followLatest = "true";
    button.classList.add("hidden");
    transcript.scrollTo({ top: transcript.scrollHeight, behavior: "smooth" });
  };
}
function renderLiveTranscript(card, text) {
  bindTranscriptFollow(card);
  const transcript = card.querySelector(".transcript");
  const previousScrollTop = transcript.scrollTop;
  const shouldFollow = transcript.dataset.followLatest !== "false";
  // Guard the follow flag while we rewrite and reposition: replacing innerHTML resets scrollTop and
  // fires async scroll events that would otherwise flip followLatest and make the view fight itself.
  transcript.dataset.autoScroll = "true";
  transcript.innerHTML = transcriptHtml(text);
  requestAnimationFrame(() => {
    transcript.scrollTop = shouldFollow ? transcript.scrollHeight : previousScrollTop;
    setTimeout(() => { transcript.dataset.autoScroll = "false"; }, 60);
  });
}
function formatMs(ms) {
  if (ms == null || !Number.isFinite(ms)) return "—";
  return ms < 1000 ? "< 1s" : `${(ms / 1000).toFixed(1)}s`;
}
function escapeHtml(s) {
  const d = document.createElement("div");
  d.textContent = s ?? "";
  return d.innerHTML;
}
// A UC model/methodology alias like "det-2026.08-v4-investigations-preserve-onboarding" is a registry
// name, not something to show raw — pull out the clean "YYYY.MM[-vN]" version for display.
function prettyVersion(v) {
  if (!v) return "";
  const m = String(v).match(/(\d{4}\.\d{2}(?:-v\d+)?)/);
  return m ? m[1] : String(v);
}
// The deterministic control set each product runs, so the Operations view can list every required
// control up front and cross it off as the run satisfies it.
async function loadControls() {
  const response = await fetch("/api/demo");
  if (!response.ok) return;
  state.controls = (await response.json()).controls || {};
  render();
}

configureNavigation().catch((error) => {
  console.error(error);
  $("#agent-ledger-nav").setAttribute("aria-disabled", "true");
});
loadControls().catch((error) => console.error(error));
restore();
