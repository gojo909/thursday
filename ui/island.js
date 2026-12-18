"use strict";

/* Thursday's top-centre notch popup.
   The native window is hidden by default; the server watcher unfolds it when
   the pointer touches the top-centre hotspot and folds it away again when the
   pointer leaves (or immediately on close / Escape). This script owns the
   popup's content: conversation, status, microphone and pin controls. */

const $ = id => document.getElementById(id);
const ui = {
  root: $("island"), panel: $("islandPanel"),
  chat: $("islandChat"), empty: $("chatEmpty"), input: $("islandInput"),
  composer: $("islandComposer"), send: $("islandSend"), thinking: $("thinking"),
  pin: $("islandPin"), mic: $("islandMic"), clear: $("islandClear"),
  close: $("islandClose"), progress: $("islandProgress"),
  step: $("islandStep"), bar: $("progressBar"), sub: $("islandSub"),
};
const token = document.querySelector('meta[name="thursday-token"]')?.content || "";
const headers = token ? { "X-Thursday-Token": token } : {};
const THEMES = new Set(["arc", "carbon", "iron", "stealth", "war", "holo", "ember"]);

const S = {
  pinned: false, busy: false, micOn: true, thinking: false, inFlight: false,
  offline: false, pinPendingUntil: 0, pinSaving: false, micToken: 0,
  pollId: 0, pollBusy: false, pollTimer: 0, thinkingTimer: 0, taskHideTimer: 0,
  lastStatus: "Ready", lastRefresh: 0,
};

/* ───────────────────────────── API ───────────────────────────── */
async function request(path, body, timeout = 6000) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeout);
  const options = { cache: "no-store", headers: { ...headers }, signal: controller.signal };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  try {
    const response = await fetch(path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.ok === false) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    return data;
  } finally {
    window.clearTimeout(timer);
  }
}

/* ───────────────────────────── theme ───────────────────────────── */
function applyTheme(theme) {
  if (typeof theme === "string" && THEMES.has(theme) && document.body.dataset.theme !== theme) {
    document.body.dataset.theme = theme;
  }
}

/* ─────────────────────────── pin / dismiss ─────────────────────────── */
function setPinned(on, opts = {}) {
  const next = !!on;
  const persist = opts.persist !== false;
  const changed = next !== S.pinned;
  S.pinned = next;
  ui.pin.classList.toggle("on", next);
  ui.pin.setAttribute("aria-pressed", String(next));
  ui.pin.title = next ? "Unpin assistant" : "Keep assistant open";
  if (changed && persist) queuePinSave();
}

// Persist pin changes one request at a time so rapid pin/unpin clicks can
// never land out of order on the server.
function queuePinSave() {
  if (S.pinSaving) return;
  const target = S.pinned;
  S.pinSaving = true;
  S.pinPendingUntil = performance.now() + 2000;
  request("/api/settings", { island_pinned: target })
    .then(() => {
      S.pinSaving = false;
      if (S.pinned !== target) {
        queuePinSave();
        return;
      }
      S.pinPendingUntil = performance.now() + 450;
    })
    .catch(() => {
      S.pinSaving = false;
      S.pinPendingUntil = 0;
      if (S.pinned !== target) queuePinSave();
    });
}

function blurInside() {
  const active = document.activeElement;
  if (active && ui.root.contains(active)) {
    try { active.blur(); } catch (_) {}
  }
}

function dismissPopup() {
  if (S.pinned) setPinned(false, { persist: false });
  S.pinPendingUntil = 0;
  setThinking(false);
  window.clearTimeout(S.taskHideTimer);
  blurInside();
  request("/api/island/dismiss", {}).catch(() => {});
}

/* ───────────────────────────── status ───────────────────────────── */
const STATUS_LABELS = {
  READY: "Ready",
  LISTENING: "Listening",
  "LISTENING — SPEAK NATURALLY": "Listening",
  THINKING: "Thinking…",
  RUNNING: "Working…",
  DONE: "Done",
  STOPPED: "Stopped",
  ERROR: "Error",
  "NO INTERNET": "Offline",
  "NO API KEYS": "No API keys",
  "MIC OFF": "Mic off",
  TRANSCRIBING: "Transcribing…",
  "VOICE ERROR": "Voice error",
  "EMPTY RESPONSE": "No action returned",
  "CAP REACHED": "Step cap reached",
  "SAFETY CAP": "Safety cap reached",
  OFFLINE: "Offline",
};

function prettyStatus(text) {
  const raw = String(text ?? "").trim();
  if (!raw) return "Ready";
  return STATUS_LABELS[raw.toUpperCase()] || raw.replace(/…/g, "");
}

function setStatus(text) {
  const raw = String(text ?? "").trim();
  if (!raw) return;
  const label = prettyStatus(raw);
  S.lastStatus = label;
  ui.sub.textContent = label;
}

/* ─────────────────────────── task progress ─────────────────────────── */
function showProgress() {
  window.clearTimeout(S.taskHideTimer);
  S.taskHideTimer = 0;
  if (ui.progress.hidden) {
    ui.progress.hidden = false;
    ui.step.textContent = "Starting…";
    ui.bar.style.width = "8%";
  }
}

function hideProgressSoon(delay = 1500) {
  window.clearTimeout(S.taskHideTimer);
  S.taskHideTimer = window.setTimeout(() => {
    S.taskHideTimer = 0;
    ui.progress.hidden = true;
    ui.bar.style.width = "0%";
    ui.step.textContent = "";
  }, delay);
}

function applyBusy(on) {
  const busy = !!on;
  const changed = busy !== S.busy;
  S.busy = busy;
  ui.root.classList.toggle("busy", busy);
  window.clearTimeout(S.taskHideTimer);
  if (busy) {
    showProgress();
  } else {
    hideProgressSoon(1400);
    if (!changed && ui.progress.hidden) ui.step.textContent = "";
  }
}

/* ───────────────────────────── chat ───────────────────────────── */
function scrollChat() {
  ui.chat.scrollTop = ui.chat.scrollHeight;
}

function addMessage(kind, text) {
  if (!text) return;
  ui.empty.hidden = true;
  const row = document.createElement("article");
  row.className = `message message-${kind}`;
  if (kind === "thursday") {
    const label = document.createElement("span");
    label.className = "message-label";
    label.textContent = "THURSDAY";
    row.appendChild(label);
  }
  const bubble = document.createElement("p");
  bubble.className = "message-body";
  bubble.textContent = text;
  row.appendChild(bubble);
  ui.chat.appendChild(row);
  while (ui.chat.querySelectorAll(".message").length > 100) {
    ui.chat.querySelector(".message")?.remove();
  }
  scrollChat();
}

function setThinking(on) {
  const thinking = !!on;
  S.thinking = thinking;
  window.clearTimeout(S.thinkingTimer);
  ui.thinking.hidden = !thinking;
  ui.send.disabled = thinking;
  if (thinking) {
    scrollChat();
    S.thinkingTimer = window.setTimeout(() => {
      if (S.thinking) setThinking(false);
    }, 120000);
  }
}

function fitInput() {
  ui.input.style.height = "0px";
  const next = Math.min(Math.max(ui.input.scrollHeight, 22), 84);
  ui.input.style.height = `${next}px`;
}

async function sendMessage() {
  const text = ui.input.value.trim();
  if (!text || S.inFlight || S.thinking) return;
  S.inFlight = true;
  ui.input.value = "";
  fitInput();
  setThinking(true);
  try {
    await request("/api/say", { text, source: "island" });
  } catch (error) {
    setThinking(false);
    const detail = error && error.name === "AbortError" ? "" : String(error?.message || "");
    addMessage("error", detail && !/fetch|network/i.test(detail)
      ? `Could not send: ${detail}`
      : "Thursday could not be reached.");
  } finally {
    S.inFlight = false;
    if (!document.hidden && !ui.input.value) {
      try { ui.input.focus({ preventScroll: true }); } catch (_) {}
    }
  }
}

function clearConversation() {
  ui.chat.querySelectorAll(".message").forEach(node => node.remove());
  ui.empty.hidden = false;
  setThinking(false);
  request("/api/history/clear", {}).catch(() => {});
}

/* ───────────────────────────── microphone ───────────────────────────── */
function setMic(on) {
  S.micOn = !!on;
  ui.mic.classList.toggle("mic-on", S.micOn);
  ui.mic.setAttribute("aria-pressed", String(S.micOn));
  ui.mic.title = S.micOn ? "Mute microphone" : "Unmute microphone";
}

async function toggleMic() {
  const before = S.micOn;
  const next = !before;
  const myToken = ++S.micToken;
  setMic(next);
  try {
    const data = await request("/api/mic/auto", { on: next });
    if (myToken !== S.micToken) return;
    if (data.settings && "autolisten" in data.settings) setMic(!!data.settings.autolisten);
  } catch (_) {
    if (myToken === S.micToken) setMic(before);
  }
}

/* ───────────────────────────── events ───────────────────────────── */
const TERMINAL_STATUS = /^(READY|ERROR|DONE|STOPPED|MIC OFF|NO INTERNET|NO API KEYS|CAP REACHED|SAFETY CAP|EMPTY RESPONSE|VOICE ERROR)\b/i;

function event(e) {
  switch (e.kind) {
    case "msg": {
      const role = String(e.role || "").toLowerCase();
      if (role === "user") {
        addMessage("user", e.text);
      } else {
        addMessage("thursday", e.text);
        setThinking(false);
      }
      break;
    }
    case "Thursday":
      if (e.msg) {
        addMessage("thursday", e.msg);
        setThinking(false);
      }
      break;
    case "alert":
      if (e.text) addMessage(e.level === "err" ? "error" : "note", e.text);
      setThinking(false);
      break;
    case "status": {
      setStatus(e.text);
      const raw = String(e.text || "");
      if (/^THINKING\b/i.test(raw)) setThinking(true);
      else if (TERMINAL_STATUS.test(raw)) setThinking(false);
      break;
    }
    case "busy":
      applyBusy(!!e.on);
      break;
    case "step": {
      showProgress();
      const n = Number(e.n) || 0;
      const total = Number(e.total) || 0;
      ui.step.textContent = total ? `Step ${n} of ${total}` : `Step ${n}`;
      const pct = total ? Math.min(100, Math.max(4, Math.round(n * 100 / total))) : 12;
      ui.bar.style.width = `${pct}%`;
      break;
    }
    case "rec":
      if (e.auto) ui.root.classList.toggle("listening", !!e.on);
      break;
    case "speaking":
      ui.root.classList.toggle("speaking", !!e.on);
      break;
    case "island":
      if (e.state === "task" || S.busy) setStatus("Working…");
      else if (["Working…", "Offline", "Done", "Stopped"].includes(S.lastStatus)) setStatus("Ready");
      break;
    case "theme":
      applyTheme(e.theme);
      break;
    case "island_ui":
      if (e.action === "pin") {
        // Ignore the echo of a pin click while our own save is in flight.
        if (performance.now() >= S.pinPendingUntil) setPinned(!!e.on, { persist: false });
      } else if (e.action === "collapse") {
        if (S.pinned && performance.now() >= S.pinPendingUntil) setPinned(false, { persist: false });
        blurInside();
      }
      break;
    default:
      break;
  }
}

/* ───────────────────────────── polling / sync ───────────────────────────── */
async function poll() {
  if (S.pollBusy) return;
  S.pollBusy = true;
  try {
    const data = await request(`/api/poll?after=${S.pollId}`, undefined, 8000);
    const wasOffline = S.offline;
    S.offline = false;
    if (typeof data.last === "number") S.pollId = data.last;
    (data.events || []).forEach(event);
    if (wasOffline) sync();
  } catch (_) {
    if (!S.offline) {
      S.offline = true;
      setStatus("Offline");
    }
  } finally {
    S.pollBusy = false;
    window.clearTimeout(S.pollTimer);
    S.pollTimer = window.setTimeout(poll, S.offline ? 800 : 220);
  }
}

async function sync() {
  try {
    const data = await request("/api/ping", undefined, 5000);
    const wasOffline = S.offline;
    S.offline = false;
    const settings = data.settings || {};
    applyTheme(settings.theme);
    if ("autolisten" in settings) setMic(!!settings.autolisten);
    if ("island_pinned" in settings && performance.now() >= S.pinPendingUntil) {
      const pinned = !!settings.island_pinned;
      if (pinned !== S.pinned) setPinned(pinned, { persist: false });
    }
    if (typeof data.busy === "boolean" && data.busy !== S.busy) applyBusy(data.busy);
    if (wasOffline || S.lastStatus === "Offline") setStatus(data.busy ? "Working…" : "Ready");
    return data;
  } catch (_) {
    S.offline = true;
    setStatus("Offline");
    return null;
  }
}

function refreshNow() {
  const now = performance.now();
  if (now - S.lastRefresh < 350) return;
  S.lastRefresh = now;
  poll();
  sync();
}

/* ───────────────────────────── wiring ───────────────────────────── */
ui.pin.addEventListener("click", () => setPinned(!S.pinned));
ui.close.addEventListener("click", dismissPopup);
ui.clear.addEventListener("click", clearConversation);
ui.mic.addEventListener("click", toggleMic);

ui.composer.addEventListener("submit", e => {
  e.preventDefault();
  sendMessage();
});
ui.input.addEventListener("input", fitInput);
ui.input.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    sendMessage();
  }
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape") {
    e.preventDefault();
    dismissPopup();
  }
});

// Catch up immediately whenever the popup reappears after being hidden.
window.addEventListener("pointerenter", refreshNow);
window.addEventListener("focus", refreshNow);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refreshNow();
});

/* ───────────────────────────── init ───────────────────────────── */
setMic(true);
sync().then(() => poll());
window.setInterval(sync, 15000);
