"use strict";

let last = 0, step = 0, total = 0, expanded = false, listening = true;
const $ = id => document.getElementById(id);
const island = $("island");

function expand() {
  if (!expanded) {
    expanded = true;
    island.classList.remove("compact", "collapsing");
    island.classList.add("expanded");
  }
}

function updateListening(on) {
  listening = !!on;
  const b = $("islandListen");
  b.textContent = listening ? "MIC ON" : "MIC OFF";
  b.classList.toggle("on", listening);
  b.classList.toggle("off", !listening);
  b.setAttribute("aria-pressed", listening ? "true" : "false");
}

async function toggleListening() {
  const previous = listening;
  updateListening(!previous); // react before the request completes
  try {
    const r = await fetch("/api/mic/auto", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ on: !previous })
    });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const d = await r.json();
    if (d.settings) updateListening(!!d.settings.autolisten);
  } catch (_) {
    updateListening(previous);
  }
}

function state(title, sub, kind) {
  expand();
  $("islandTitle").textContent = title;
  $("islandSub").textContent = sub;
  $("pulseIcon").style.color = kind === "error" ? "#ff5364" : kind === "done" ? "#77f0a2" : "#42e8ff";
  island.classList.toggle("error", kind === "error");
  island.classList.toggle("done", kind === "done");
}

function progress() {
  const pct = total ? Math.min(100, Math.round(step * 100 / total)) : 12;
  $("progressBar").style.width = pct + "%";
}

function collapse() {
  island.classList.add("collapsing");
  setTimeout(() => {
    island.classList.remove("expanded", "done", "error", "collapsing");
    island.classList.add("compact"); expanded = false;
  }, 800);
}

function handle(e) {
  if (e.kind === "island" && e.state === "minimized") {
    state("THURSDAY READY", listening ? "Microphone on" : "Microphone off", "ready");
  } else if (e.kind === "busy" && e.on) {
    expand(); state("TASK STARTED", "Preparing desktop…", "run");
  } else if (e.kind === "step") {
    step = e.n || step; total = e.total || total;
    $("stepIcon").textContent = total ? `${step}` : "⟳";
    $("stepIcon").className = "progress-icon active";
    progress(); state("TASK RUNNING", total ? `Step ${step} of ${total}` : `Step ${step}`, "run");
  } else if (e.kind === "shot") {
    $("shotIcon").className = "progress-icon active";
    setTimeout(() => $("shotIcon").className = "progress-icon done", 450);
  } else if (e.kind === "rec") {
    updateListening(e.auto ? !!e.on : listening);
  } else if (e.kind === "status") {
    const t = String(e.text || "").toUpperCase();
    if (t.includes("STOPPED") || t.includes("CAP") || t.includes("SAFETY"))
      state(t, "Task needs attention", "error");
    else if (t === "DONE") {
      state("TASK COMPLETE", "Thursday is ready", "done");
      setTimeout(collapse, 700);
    }
  } else if (e.kind === "alert" && e.level === "err") {
    state("TASK ERROR", e.text || "Check Thursday", "error");
  }
}

async function syncSettings() {
  try {
    const r = await fetch("/api/ping", { cache: "no-store" });
    const d = await r.json();
    updateListening(!!(d.settings && d.settings.autolisten));
  } catch (_) {}
}

$("islandListen").onclick = toggleListening;
syncSettings();

async function poll() {
  try {
    const r = await fetch(`/api/poll?after=${last}`, { cache: "no-store" });
    const d = await r.json();
    last = d.last || last;
    (d.events || []).forEach(handle);
  } catch (_) {}
  setTimeout(poll, 350);
}
poll();
