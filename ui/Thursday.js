/* ═══════════════════════════════════════════════════════════════════════════
   THURSDAY 2.0 — Thursday.js
   HUD front-end. Talks to server.py over 127.0.0.1 only.
   - 0.6 s loading screen with robotic sounds (WebAudio)
   - glowing Thursday core that reacts to speaking / busy / listening
   - task panel on the SIDE, only opens when asked
   - failsafes: "Backend not connected" / "No internet connection" /
     "Could not connect to API key" — spoken by the Windows voice when offline
   ═══════════════════════════════════════════════════════════════════════════ */
"use strict";

const $ = id => document.getElementById(id);
const API = "";   // same origin
const THEMES = ["arc", "carbon", "iron", "stealth", "war", "holo", "ember"];
const normalizeTheme = theme => THEMES.includes(theme) ? theme : "arc";

const S = {
  backend: false, everConnected: false, spokeDown: false,
  internet: null, settings: {}, providers: {}, models: [], voices: [], voiceModels: [],
  pollLast: 0, busy: false, recOn: false, panelOpen: false, view: "chat",
  voicesLoaded: false, libLoaded: false, lastShot: "",
};

/* ─────────────────────────── tiny helpers ─────────────────────────── */
function el(tag, cls, txt) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (txt !== undefined) n.textContent = txt;
  return n;
}
function toast(text, cls) {
  const t = el("div", "toast" + (cls ? " " + cls : ""), text);
  $("toasts").appendChild(t);
  setTimeout(() => { t.style.opacity = "0"; t.style.transition = "opacity .3s"; }, 4200);
  setTimeout(() => t.remove(), 4600);
}
function setInternetStatus(online) {
  if (online === false && S.internet !== false)
    toast("No internet connection — local mode active.", "warn");
  S.internet = online;
}
async function jget(url) {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}
async function jpost(url, body) {
  const r = await fetch(url, { method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}

/* ─────────────────────────── particle orb ────────────────────────────────
   A lightweight canvas field replaces the old ring/core animation. The dots
   rotate, breathe, and ripple more strongly while Thursday is working. */
function cssRgb(value) {
  const m = (value || "").trim().match(/^#([0-9a-f]{6})$/i);
  if (!m) return [120, 220, 240];
  return [parseInt(m[1].slice(0, 2), 16), parseInt(m[1].slice(2, 4), 16), parseInt(m[1].slice(4, 6), 16)];
}
function rgba(rgb, alpha) { return `rgba(${rgb[0]},${rgb[1]},${rgb[2]},${alpha})`; }

function initCanvasOrb(viz) {
  const canvas = viz.querySelector(".viz-canvas");
  if (!canvas || canvas._orbReady) return;
  canvas._orbReady = true;
  const ctx = canvas.getContext("2d");
  const particles = [];
  const count = 720;
  for (let i = 0; i < count; i++) {
    const theta = Math.random() * Math.PI * 2;
    const u = Math.random() * 2 - 1;
    const ring = Math.sqrt(1 - u * u);
    const shell = Math.random() < .78 ? .72 + Math.random() * .3 : .12 + Math.random() * .62;
    particles.push({
      x: ring * Math.cos(theta) * shell,
      y: u * shell,
      z: ring * Math.sin(theta) * shell,
      phase: Math.random() * Math.PI * 2,
      speed: .45 + Math.random() * 1.4,
      size: .45 + Math.random() * 1.2,
      tint: Math.random() < .2,
    });
  }
  let lastW = 0, lastH = 0, dpr = 1;

  function frame(ms) {
    if (!document.body.contains(viz)) return;
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(1, rect.width), h = Math.max(1, rect.height);
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (w !== lastW || h !== lastH) {
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      lastW = w; lastH = h;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const root = getComputedStyle(document.body);
    const cyan = cssRgb(root.getPropertyValue("--accent2"));
    const warm = cssRgb(root.getPropertyValue("--accent"));
    const ok = cssRgb(root.getPropertyValue("--ok"));
    const busy = viz.classList.contains("busy");
    const speaking = viz.classList.contains("speaking");
    const listening = viz.classList.contains("listening");
    const motion = busy ? .105 : speaking ? .072 : listening ? .052 : .026;
    const spin = ms * .00012 * (busy ? 2.2 : speaking ? 1.45 : 1);
    const cx = w / 2, cy = h / 2, radius = Math.min(w, h) * .405;
    const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, radius * 1.12);
    const glowRgb = listening ? ok : cyan;
    glow.addColorStop(0, rgba(glowRgb, busy ? .2 : .12));
    glow.addColorStop(.52, rgba(glowRgb, .055));
    glow.addColorStop(1, rgba(glowRgb, 0));
    ctx.fillStyle = glow;
    ctx.beginPath(); ctx.arc(cx, cy, radius * 1.16, 0, Math.PI * 2); ctx.fill();

    const projected = particles.map(p => {
      const wave = Math.sin(ms * .001 * p.speed + p.phase) * motion * (0.35 + p.z * .45);
      const pulse = p.x * (1 + wave) + Math.sin(ms * .0007 + p.phase) * motion * .18;
      const py = p.y * (1 + wave) + Math.cos(ms * .0006 + p.phase * 1.7) * motion * .16;
      const angle = spin + p.phase * .025;
      const x = pulse * Math.cos(angle) - p.z * Math.sin(angle);
      const z = pulse * Math.sin(angle) + p.z * Math.cos(angle);
      const perspective = 1 / (1.18 - z * .34);
      return { x: cx + x * radius * perspective, y: cy + py * radius * perspective,
        z, size: p.size * perspective, phase: p.phase, tint: p.tint };
    }).sort((a, b) => a.z - b.z);

    for (const p of projected) {
      const depth = Math.max(.08, (p.z + 1) / 2);
      const alpha = Math.min(.98, .16 + depth * .78);
      const color = p.tint ? warm : glowRgb;
      ctx.fillStyle = rgba(color, alpha);
      ctx.beginPath();
      ctx.arc(p.x, p.y, Math.max(.35, p.size * (busy ? 1.08 : 1)), 0, Math.PI * 2);
      ctx.fill();
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}
function initThreeOrb(viz) {
  const canvas = viz.querySelector(".viz-canvas");
  if (!canvas || canvas._orbReady) return;
  const T = window.THREE;
  if (!T) { initCanvasOrb(viz); return; }
  try {
    canvas._orbReady = true;
    const scene = new T.Scene();
    const camera = new T.PerspectiveCamera(34, 1, .1, 20);
    camera.position.z = 4.25;
    const renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: true,
      powerPreference: "high-performance" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setClearColor(0x000000, 0);
    const orb = new T.Group();
    scene.add(orb);
    const count = 2100;
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);
    const base = new Float32Array(count * 3);
    const phases = new Float32Array(count);
    const speeds = new Float32Array(count);
    for (let i = 0; i < count; i++) {
      const theta = Math.random() * Math.PI * 2;
      const u = Math.random() * 2 - 1;
      const ring = Math.sqrt(1 - u * u);
      const shell = Math.random() < .84 ? .67 + Math.random() * .38 : .12 + Math.random() * .58;
      const j = i * 3;
      base[j] = ring * Math.cos(theta) * shell;
      base[j + 1] = u * shell;
      base[j + 2] = ring * Math.sin(theta) * shell;
      positions[j] = base[j]; positions[j + 1] = base[j + 1]; positions[j + 2] = base[j + 2];
      phases[i] = Math.random() * Math.PI * 2;
      speeds[i] = .45 + Math.random() * 1.6;
    }
    const geometry = new T.BufferGeometry();
    const positionAttr = new T.BufferAttribute(positions, 3);
    geometry.setAttribute("position", positionAttr);
    geometry.setAttribute("color", new T.BufferAttribute(colors, 3));
    const material = new T.PointsMaterial({ size: .058, vertexColors: true, transparent: true,
      opacity: .92, depthWrite: false, blending: T.AdditiveBlending, sizeAttenuation: true });
    const points = new T.Points(geometry, material);
    orb.add(points);

    const innerGeometry = new T.BufferGeometry();
    const innerCount = 650, innerPositions = new Float32Array(innerCount * 3);
    for (let i = 0; i < innerCount; i++) {
      const theta = Math.random() * Math.PI * 2, u = Math.random() * 2 - 1;
      const ring = Math.sqrt(1 - u * u), r = .08 + Math.random() * .7, j = i * 3;
      innerPositions[j] = ring * Math.cos(theta) * r;
      innerPositions[j + 1] = u * r;
      innerPositions[j + 2] = ring * Math.sin(theta) * r;
    }
    innerGeometry.setAttribute("position", new T.BufferAttribute(innerPositions, 3));
    const innerMaterial = new T.PointsMaterial({ size: .035, color: 0x8eeeff, transparent: true,
      opacity: .3, depthWrite: false, blending: T.AdditiveBlending, sizeAttenuation: true });
    const innerPoints = new T.Points(innerGeometry, innerMaterial);
    orb.add(innerPoints);

    const core = new T.Mesh(new T.SphereGeometry(.47, 32, 32), new T.MeshBasicMaterial({
      color: 0x04151d, transparent: true, opacity: .34, depthWrite: false,
      blending: T.AdditiveBlending }));
    orb.add(core);
    const glowCanvas = document.createElement("canvas"); glowCanvas.width = glowCanvas.height = 128;
    const glowCtx = glowCanvas.getContext("2d");
    const glowGradient = glowCtx.createRadialGradient(64, 64, 2, 64, 64, 64);
    glowGradient.addColorStop(0, "rgba(120,240,255,.72)");
    glowGradient.addColorStop(.28, "rgba(65,210,255,.28)");
    glowGradient.addColorStop(1, "rgba(65,210,255,0)");
    glowCtx.fillStyle = glowGradient; glowCtx.fillRect(0, 0, 128, 128);
    const glow = new T.Sprite(new T.SpriteMaterial({ map: new T.CanvasTexture(glowCanvas),
      transparent: true, opacity: .42, depthWrite: false, blending: T.AdditiveBlending }));
    glow.scale.set(2.45, 2.45, 1); orb.add(glow);

    let lastW = 0, lastH = 0, colorTick = 0;
    function updateColors() {
      const root = getComputedStyle(document.body);
      const cyan = cssRgb(root.getPropertyValue("--accent2"));
      const warm = cssRgb(root.getPropertyValue("--accent"));
      for (let i = 0; i < count; i++) {
        const rgb = i % 7 === 0 ? warm : cyan, j = i * 3;
        colors[j] = rgb[0] / 255; colors[j + 1] = rgb[1] / 255; colors[j + 2] = rgb[2] / 255;
      }
      geometry.attributes.color.needsUpdate = true;
      material.color.setRGB(1, 1, 1);
      core.material.color.setRGB(cyan[0] / 900, cyan[1] / 900, cyan[2] / 900);
      glow.material.color.setRGB(cyan[0] / 255, cyan[1] / 255, cyan[2] / 255);
    }
    function frame(ms) {
      if (!document.body.contains(viz)) return;
      const rect = canvas.getBoundingClientRect();
      if (rect.width !== lastW || rect.height !== lastH) {
        renderer.setSize(Math.max(1, rect.width), Math.max(1, rect.height), false);
        camera.aspect = Math.max(1, rect.width) / Math.max(1, rect.height);
        camera.updateProjectionMatrix(); lastW = rect.width; lastH = rect.height;
      }
      if (++colorTick % 30 === 0) updateColors();
      const busy = viz.classList.contains("busy");
      const speaking = viz.classList.contains("speaking");
      const listening = viz.classList.contains("listening");
      const intensity = busy ? .18 : speaking ? .12 : listening ? .085 : .045;
      const speed = busy ? 1.8 : speaking ? 1.25 : listening ? .95 : .52;
      const t = ms * .001 * speed;
      for (let i = 0; i < count; i++) {
        const j = i * 3, wave = Math.sin(t * speeds[i] + phases[i]) * intensity;
        const swirl = Math.cos(t * .7 + phases[i] * 1.7) * intensity * .34;
        positions[j] = base[j] * (1 + wave) + swirl * base[j + 2];
        positions[j + 1] = base[j + 1] * (1 + wave) + Math.sin(t * .8 + phases[i]) * intensity * .18;
        positions[j + 2] = base[j + 2] * (1 + wave) - swirl * base[j];
      }
      positionAttr.needsUpdate = true;
      orb.rotation.y = t * .22;
      orb.rotation.x = Math.sin(t * .32) * (busy ? .16 : .08);
      orb.rotation.z = Math.cos(t * .24) * (busy ? .07 : .035);
      innerPoints.rotation.y = -t * .34;
      innerPoints.rotation.x = t * .11;
      material.size = busy ? .072 : speaking ? .064 : .056;
      material.opacity = busy ? .98 : .88;
      innerMaterial.opacity = busy ? .56 : .27;
      core.scale.setScalar(1 + Math.sin(t * 2.1) * (busy ? .08 : .035));
      glow.scale.setScalar(busy ? 2.85 : speaking ? 2.65 : 2.45);
      renderer.render(scene, camera);
      requestAnimationFrame(frame);
    }
    updateColors();
    requestAnimationFrame(frame);
  } catch (e) {
    canvas._orbReady = false;
    initCanvasOrb(viz);
  }
}
function initParticleOrb(viz) {
  if (window.THREE) initThreeOrb(viz);
  else initCanvasOrb(viz);
}
function initParticleOrbs() {
  document.querySelectorAll(".viz").forEach(initParticleOrb);
}

/* ─────────────── Windows-voice speech fallback (backend down) ───────────────
   In the desktop app (WebView2/Edge) speechSynthesis IS the Windows voice.    */
function sayFallback(text) {
  try {
    if (!("speechSynthesis" in window) || !text) return;
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "en-US"; u.rate = 1; u.pitch = 1;
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  } catch (e) { /* silent */ }
}

/* ─────────────────────────────── sound ────────────────────────────────────
   The HUD is intentionally silent.  The old WebAudio beeps were easy to
   mistake for a mouse click, especially while the always-on listener polled.
   Voice replies remain controlled by the Voice setting/backend. */
function chimeOk()  {}
function chimeErr() {}

/* ─────────────────────────── boot screen (0.6 s) ─────────────────────────── */
let _bootStarted = false;
function boot() {
  if (_bootStarted) return;
  _bootStarted = true;
  const b = $("boot");
  if (S.settings.show_boot === false) { b.classList.add("gone"); return; }
  const subs = ["calibrating voice systems…", "linking local brain…"];
  let i = 0;
  const swap = setInterval(() => { $("bootSub").textContent = subs[i++ % subs.length]; }, 220);
  setTimeout(() => {
    clearInterval(swap);
    b.classList.add("gone");
    setTimeout(() => b.remove(), 350);
  }, 600);                                   // ← the 0.6 second loading screen
}

/* ─────────────────────────── greeting text ─────────────────────────── */
function greetByClock() {
  const h = new Date().getHours();
  $("greetTitle").textContent =
    h < 12 ? "Good morning." : h < 18 ? "Good afternoon." : "Good evening.";
}

/* ─────────────────────────── backend up / down ─────────────────────────── */
function backendDown() {
  if (!S.backend && S.everConnected === false && !S.spokeDown) {
    // first connect attempt failing counts too — the HUD must say it
  }
  S.backend = false;
  $("offlineBanner").classList.remove("hidden");
  document.body.classList.add("shifted");
  setDot("dotBackend", "err"); $("stBackend").textContent = "backend offline";
  setChip("OFFLINE", "var(--err)");
  if (!S.spokeDown) {
    S.spokeDown = true;
    sayFallback("Backend not connected. I will keep retrying, sir.");
    toast("Backend not connected — retrying…", "err");
    chimeErr();
  }
}
function backendUp() {
  const first = !S.everConnected;
  S.backend = true; S.everConnected = true; S.spokeDown = false;
  $("offlineBanner").classList.add("hidden");
  document.body.classList.remove("shifted");
  setDot("dotBackend", "ok"); $("stBackend").textContent = "backend online";
  if (!S.busy && !first) setChip("READY", "var(--ok)");
}

/* ─────────────────────────── dots / chips ─────────────────────────── */
function setDot(id, cls) {
  const d = $(id);
  d.className = "dot" + (cls ? " " + cls : "");
}
function setChip(text, color) {
  const c = $("chipStatus");
  c.textContent = text;
  c.style.color = color || "var(--muted)";
  c.style.borderColor = color || "var(--border)";
}

/* ─────────────────────────── ping loop ─────────────────────────── */
async function ping() {
  try {
    const d = await jget(API + "/api/ping");
    backendUp();
    setInternetStatus(d.internet);
    S.providers = d.providers || {};
    S.models = d.models || [];
    S.voiceModels = d.voice_models || [{ id: "local:windows", label: "Windows / local recognition" }];
    $("stNet").textContent = d.internet === false ? "no internet" : "internet ok";
    setDot("dotNet", d.internet === false ? "warn" : "ok");
    if (d.voice) $("stVoice").textContent = d.voice;
    if (d.user) $("stUser").textContent = (d.settings && d.settings.user_name) || d.user;
    if (d.settings_path) $("setPath").textContent = "memory: " + d.settings_path;
    if (d.settings) applySettings(d.settings);
    if (!S.backend) { /* first connect */ }
    if (firstPingModelsPending()) fillModelSelects();
  } catch (e) {
    backendDown();
  }
}
let _modelsFilled = false;
function firstPingModelsPending() { return !_modelsFilled && S.models.length > 0; }

/* ─────────────────────────── poll loop ─────────────────────────── */
let _pollBusy = false;
async function poll() {
  if (_pollBusy) return;
  _pollBusy = true;
  try {
    const d = await jget(API + "/api/poll?after=" + S.pollLast);
    S.pollLast = d.last || S.pollLast;
    (d.events || []).forEach(handleEvent);
    if (!S.backend) backendUp();               // poll working => backend is alive
  } catch (e) {
    backendDown();
  } finally {
    _pollBusy = false;
  }
}

/* ─────────────────────────── event handling ─────────────────────────── */
function handleEvent(ev) {
  switch (ev.kind) {
    case "msg":
      if (ev.role === "user") addMsg("user", ev.text, ev.mode);
      else addMsg("thursday", ev.text, ev.mode);
      break;
    case "Thursday":                              // live "now doing" agent note
      addSysNote(ev.msg || "");
      break;
    case "log":
      addLog(ev.msg, ev.cls);
      break;
    case "step":
      addStep(ev.n, ev.total);
      break;
    case "shot":
      setShot(ev.b64);
      break;
    case "status":
      setChip(ev.text || "", ev.color);
      if ((ev.text || "").toUpperCase().includes("NO INTERNET"))
        setInternetStatus(false);
      break;
    case "alert":
      toast(ev.text || "", ev.level === "err" ? "err" : "warn");
      if (ev.level === "err") chimeErr();
      break;
    case "sfx":
      /* backend already played its Windows chime; nothing to duplicate */
      break;
    case "busy":
      S.busy = !!ev.on;
      document.querySelectorAll(".viz").forEach(v => v.classList.toggle("busy", S.busy));
      $("btnStop").classList.toggle("hidden", !S.busy);
      $("btnSend").classList.toggle("hidden", S.busy);
      if (S.busy) setChip("RUNNING", "var(--accent)");
      else setChip("READY", "var(--ok)");
      break;
    case "speaking":
      document.querySelectorAll(".viz").forEach(v => v.classList.toggle("speaking", !!ev.on));
      break;
    case "rec":
      S.recOn = !!ev.on;
      setDot("dotMic", S.recOn ? "live" : "");
      $("stMic").textContent = S.recOn
        ? (ev.auto ? "listening (all speech)" : "recording…") : "mic off";
      document.querySelectorAll(".viz").forEach(v =>
        v.classList.toggle("listening", S.recOn));
      break;
    case "ui":
      if (ev.action === "panel") (ev.state === "close") ? closePanel() : openPanel();
      if (ev.action === "settings") openSettings();
      if (ev.action === "library") showView("library");
      break;
    case "email_setup":
      openEmailModal();
      break;
  }
}

/* ─────────────────────────── conversation ─────────────────────────── */
async function copyChatText(text, button) {
  if (!text) return;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      const area = document.createElement("textarea");
      area.value = text; area.style.position = "fixed"; area.style.opacity = "0";
      document.body.appendChild(area); area.focus(); area.select();
      document.execCommand("copy"); area.remove();
    }
    const old = button.textContent;
    button.textContent = "✓"; button.classList.add("copied");
    button.title = "Copied";
    setTimeout(() => { button.textContent = old; button.classList.remove("copied"); button.title = "Copy message"; }, 1400);
  } catch (e) {
    toast("Could not copy that message.", "err");
  }
}

function addMsg(role, text, mode) {
  $("greet").classList.add("compact");   // keep the glowing core, shrink it
  const m = el("div", "msg " + role);
  const who = el("div", "who");
  who.appendChild(el("span", null, role === "user" ? "You" : "Thursday"));
  if (mode === "chat" || mode === "command") {
    const b = el("span", "badge " + mode, mode.toUpperCase());
    who.appendChild(b);
  }
  const copy = el("button", "copy-msg", "⧉");
  copy.type = "button"; copy.title = "Copy message"; copy.setAttribute("aria-label", "Copy message");
  copy.onclick = () => copyChatText(String(text || ""), copy);
  who.appendChild(copy);
  m.appendChild(who);
  m.appendChild(el("div", "bubble", text));
  $("msgs").appendChild(m);
  scrollConvo();
}
function addSysNote(text) {
  if (!text) return;
  const m = el("div", "msg sysnote");
  const who = el("div", "who");
  who.appendChild(el("span", null, "Thursday"));
  const copy = el("button", "copy-msg", "⧉");
  copy.type = "button"; copy.title = "Copy message"; copy.setAttribute("aria-label", "Copy message");
  copy.onclick = () => copyChatText(String(text || ""), copy);
  who.appendChild(copy);
  m.appendChild(who);
  m.appendChild(el("div", "bubble", text));
  $("msgs").appendChild(m);
  scrollConvo();
}
function scrollConvo() {
  const sc = $("convoScroll");
  sc.scrollTop = sc.scrollHeight;
}

/* ─────────────────────────── task panel (side) ─────────────────────────── */
function openPanel() {
  S.panelOpen = true;
  $("panel").classList.remove("hidden");
}
function closePanel() {
  S.panelOpen = false;
  $("panel").classList.add("hidden");
}
function addStep(n, total) {
  const s = el("div", "step cur");
  s.appendChild(el("b", null, `STEP ${n}${total ? " / " + total : ""}`));
  s.appendChild(el("span", null, "executing…"));
  document.querySelectorAll("#steps .step").forEach(x => x.classList.remove("cur"));
  $("steps").appendChild(s);
}
function addLog(msg, cls) {
  const needScroll = $("logs").scrollTop + $("logs").clientHeight >= $("logs").scrollHeight - 20;
  $("logs").appendChild(el("div", "log " + (cls || ""), msg));
  const logs = $("logs");
  while (logs.children.length > 300) logs.removeChild(logs.firstChild);
  if (needScroll) logs.scrollTop = logs.scrollHeight;
}
function setShot(b64) {
  if (!b64) return;
  S.lastShot = b64;
  $("shotImg").src = "data:image/jpeg;base64," + b64;
  const feed = $("feedImg");
  if (feed) feed.src = $("shotImg").src;
}

/* ─────────────────────────── stage: animation | video ─────────────────────── */
function setStage(mode) {
  S.settings.hud_visual = mode;
  const existing = $("stageFeed");
  if (mode === "video") {
    if (!existing) {
      const wrap = el("div", "stage-feed");
      wrap.id = "stageFeed";
      wrap.appendChild(el("div", "feed-tag", "live screen feed"));
      const img = el("img"); img.id = "feedImg"; img.alt = "screen feed";
      if (S.lastShot) img.src = "data:image/jpeg;base64," + S.lastShot;
      wrap.appendChild(img);
      $("viewChat").appendChild(wrap);
    }
  } else if (existing) existing.remove();
  document.querySelectorAll("#segVisual button").forEach(b =>
    b.classList.toggle("on", b.dataset.vis === mode));
  if ($("s_hud_visual")) $("s_hud_visual").value = mode;
}

/* ─────────────────────────── send ─────────────────────────── */
async function send() {
  const inp = $("inp");
  const text = inp.value.trim();
  if (!text) return;
  if (!S.backend) {
    toast("Backend not connected — cannot send.", "err");
    sayFallback("Backend not connected.");
    return;
  }
  inp.value = ""; inp.style.height = "auto";
  $("intentBadge").classList.add("hidden");
  try {
    await jpost(API + "/api/say", { text: text, source: "typed" });
  } catch (e) {
    toast("Backend not connected — message not delivered.", "err");
    backendDown();
  }
}

/* live CHAT / COMMAND badge while typing */
function previewIntent() {
  const text = $("inp").value.trim();
  const badge = $("intentBadge");
  if (!text) { badge.classList.add("hidden"); return; }
  clearTimeout(S.intentTimer);
  S.intentTimer = setTimeout(async () => {
    try {
      const d = await jpost(API + "/api/intent", { text: text });
      if (d.mode) {
        badge.textContent = d.mode.toUpperCase();
        badge.style.borderColor = d.mode === "command" ? "var(--accent2)" : "var(--accent)";
        badge.style.color = d.mode === "command" ? "var(--accent2)" : "var(--accent)";
        badge.classList.remove("hidden");
      } else badge.classList.add("hidden");
    } catch (e) { /* backend offline */ }
  }, 280);
}

/* ─────────────────────────── settings screen ─────────────────────────── */
function openSettings() { $("settings").classList.remove("hidden"); fillSettings(); loadVoices(); loadLibraryMeta(); }
function closeSettings() { $("settings").classList.add("hidden"); }
function openEmailModal() {
  $("emailModal").classList.remove("hidden");
  $("e_email").value = S.settings.user_email || "";
  $("e_name").value = S.settings.user_name || "";
  $("e_formspree").value = S.settings.formspree_id || "";
}

function setCheck(id, v) { $(id).checked = !!v; }

function updateListenButton(on) {
  const b = $("btnListen");
  if (!b) return;
  b.classList.toggle("on", !!on); b.classList.toggle("off", !on);
  b.textContent = on ? "🎙 LISTEN" : "🎙 OFF";
  b.title = on ? "Turn off always-on voice listening" : "Turn on always-on voice listening";
  b.setAttribute("aria-pressed", on ? "true" : "false");
}

async function setAutolisten(on) {
  const previous = !!S.settings.autolisten;
  S.settings.autolisten = !!on;
  setCheck("s_autolisten", on);
  updateListenButton(on);                 // immediate visual response
  try {
    const d = await jpost(API + "/api/mic/auto", { on: !!on });
    if (d.settings) applySettings(d.settings);
  } catch (e) {
    S.settings.autolisten = previous;
    setCheck("s_autolisten", previous);
    updateListenButton(previous);
    toast("Could not change microphone listening.", "err");
  }
}

function fillSettings() {
  const s = S.settings;
  $("s_mode").value = s.mode || "auto";
  $("s_steps").value = s.steps ?? 7;
  setCheck("s_dry", s.dry); setCheck("s_allow_destructive", s.allow_destructive);
  setCheck("s_cursor_ai", s.cursor_ai);
  setCheck("s_autolisten", s.autolisten); setCheck("s_tts", s.tts);
  updateListenButton(!!s.autolisten);
  fillVoiceModels();
  $("s_voice_model").value = s.voice_model || "local:windows";
  $("s_tts_engine").value = s.tts_engine || "auto";
  $("s_tts_voice").value = s.tts_voice || "onyx";
  $("s_tts_voice_local").value = s.tts_voice_local || "";
  setCheck("s_narrate", s.narrate); setCheck("s_speak_errors", s.speak_errors);
  $("s_theme").value = normalizeTheme(s.theme);
  $("s_hud_visual").value = s.hud_visual || "animation";
  setCheck("s_boot_sound", s.boot_sound); setCheck("s_show_boot", s.show_boot);
  setCheck("s_windows_on_open", s.windows_on_open);
  setCheck("s_show_island_when_minimized", s.show_island_when_minimized);
  setCheck("s_minimize_on_run", s.minimize_on_run);
  setCheck("s_minimize_all_on_run", s.minimize_all_on_run);
  setCheck("s_restore_windows_after", s.restore_windows_after);
  setCheck("s_focus_opened_window", s.focus_opened_window);
  setCheck("s_always_on_top", s.always_on_top);
  setCheck("s_scan_on_start", s.scan_on_start);
  $("s_model_chat").value = s.model_chat || "";
  $("s_model_agent").value = s.model_agent || "";
  $("s_model_cursor").value = s.model_cursor || "";
  $("s_local_base_url").value = s.local_base_url || "http://127.0.0.1:11434/v1";
  $("s_local_model").value = s.local_model || "";
  $("s_local_api_key").value = s.local_api_key || "local";
  const emailOk = s.user_email && s.formspree_id;
  $("emailState").textContent = emailOk
    ? `configured — ${s.user_email}` : "not configured yet (Thursday will ask the first time)";
  renderProvStrip($("provStrip")); renderProvStrip($("provStrip2"));
  $("scanState").textContent = S_libMeta || "";
}

function collectSettings() {
  return {
    mode: $("s_mode").value,
    steps: parseInt($("s_steps").value || "7", 10),
    dry: $("s_dry").checked,
    allow_destructive: $("s_allow_destructive").checked,
    cursor_ai: $("s_cursor_ai").checked,
    autolisten: $("s_autolisten").checked,
    voice_model: $("s_voice_model").value || "local:windows",
    tts: $("s_tts").checked,
    tts_engine: $("s_tts_engine").value,
    tts_voice: $("s_tts_voice").value,
    tts_voice_local: $("s_tts_voice_local").value,
    narrate: $("s_narrate").checked,
    speak_errors: $("s_speak_errors").checked,
    theme: $("s_theme").value,
    hud_visual: $("s_hud_visual").value,
    boot_sound: $("s_boot_sound").checked,
    show_boot: $("s_show_boot").checked,
    windows_on_open: $("s_windows_on_open").checked,
    show_island_when_minimized: $("s_show_island_when_minimized").checked,
    minimize_on_run: $("s_minimize_on_run").checked,
    minimize_all_on_run: $("s_minimize_all_on_run").checked,
    restore_windows_after: $("s_restore_windows_after").checked,
    focus_opened_window: $("s_focus_opened_window").checked,
    always_on_top: $("s_always_on_top").checked,
    scan_on_start: $("s_scan_on_start").checked,
    model_chat: $("s_model_chat").value,
    model_agent: $("s_model_agent").value,
    model_cursor: $("s_model_cursor").value,
    local_base_url: $("s_local_base_url").value.trim(),
    local_model: $("s_local_model").value.trim(),
    local_api_key: $("s_local_api_key").value.trim() || "local",
    user_name: $("u_name").value.trim(),
    user_email: $("u_email").value.trim(),
    user_phone: $("u_phone").value.trim(),
    formspree_id: $("u_formspree").value.trim(),
  };
}

async function saveSettings(extra) {
  const payload = Object.assign(collectSettings(), extra || {});
  try {
    const d = await jpost(API + "/api/settings", payload);
    if (d.settings) {
      applySettings(d.settings);
      if (d.models) S.models = d.models;
      if (d.voice_models) S.voiceModels = d.voice_models;
      if (d.providers) S.providers = d.providers;
      fillModelSelects();
      renderProvStrip($("provStrip")); renderProvStrip($("provStrip2"));
    }
    toast("Settings saved to memory (settings.json).", "ok");
    chimeOk();
  } catch (e) {
    toast("Could not save settings — backend offline.", "err");
  }
}

function applySettings(s) {
  S.settings = s;
  const theme = normalizeTheme(s.theme);
  document.body.dataset.theme = theme;
  try { localStorage.setItem("thursday_theme", theme); } catch (e) {}
  document.querySelectorAll("#themeDots .th").forEach(b =>
    b.classList.toggle("on", b.dataset.th === theme));
  setStage(s.hud_visual === "video" ? "video" : "animation");
  document.querySelectorAll("#segVisual button").forEach(b =>
    b.classList.toggle("on", b.dataset.vis === (s.hud_visual || "animation")));
  $("chipMode").textContent = (s.mode || "auto").toUpperCase();
  $("stUser").textContent = s.user_name || $("stUser").textContent || "user";
  setCheck("s_autolisten", s.autolisten);
  setCheck("s_tts", s.tts);
  setCheck("s_show_island_when_minimized", s.show_island_when_minimized);
  updateListenButton(!!s.autolisten);
  if ($("s_voice_model")) {
    fillVoiceModels();
    $("s_voice_model").value = s.voice_model || "local:windows";
  }
}

/* model dropdowns — only providers that actually have a key */
function fillModelSelects() {
  const byProv = {};
  (S.models || []).forEach(m => {
    const p = m.split(":")[0];
    if (S.providers[p]) (byProv[p] = byProv[p] || []).push(m);
  });
  const fill = (sel, val) => {
    sel.innerHTML = "";
    Object.keys(byProv).forEach(p => {
      const og = el("optgroup"); og.label = p;
      byProv[p].forEach(m => {
        const o = el("option", null, m); o.value = m; og.appendChild(o);
      });
      sel.appendChild(og);
    });
    if (!sel.options.length) {
      const o = el("option", null, "no providers — add a key");
      o.value = ""; sel.appendChild(o);
    }
    if (val) sel.value = val;
  };
  fill($("s_model_chat"), S.settings.model_chat);
  fill($("s_model_agent"), S.settings.model_agent);
  fill($("s_model_cursor"), S.settings.model_cursor);
  _modelsFilled = true;
}

function fillVoiceModels() {
  const sel = $("s_voice_model");
  if (!sel) return;
  const current = S.settings.voice_model || "local:windows";
  sel.innerHTML = "";
  (S.voiceModels.length ? S.voiceModels : [{ id: "local:windows", label: "Windows / local recognition" }])
    .forEach(m => {
      const o = el("option", null, m.label || m.id);
      o.value = m.id; sel.appendChild(o);
    });
  if ([...sel.options].some(o => o.value === current)) sel.value = current;
}

function renderProvStrip(container) {
  if (!container) return;
  container.innerHTML = "";
  Object.keys(S.providers).forEach(p => {
    const c = el("span", "prov-chip" + (S.providers[p] ? " on" : ""),
      (S.providers[p] ? "✓ " : "✗ ") + p);
    container.appendChild(c);
  });
}

async function loadVoices() {
  if (S.voicesLoaded) return;
  try {
    const d = await jget(API + "/api/voices");
    const sel = $("s_tts_voice_local");
    sel.innerHTML = "";
    sel.appendChild(el("option", null, "System default")).value = "";
    (d.voices || []).forEach(v => {
      const o = el("option", null, v.name); o.value = v.id; sel.appendChild(o);
    });
    sel.value = S.settings.tts_voice_local || "";
    S.voicesLoaded = true;
  } catch (e) { /* offline */ }
}

/* ─────────────────────────── library ─────────────────────────── */
let S_libMeta = "";
async function loadLibraryMeta() {
  try {
    const d = await jget(API + "/api/library");
    S_libMeta = d.scanning ? "scanning…" :
      d.scanned ? `${(d.apps || []).length} apps · ${(d.files || []).length} files (${d.when})`
                : "not scanned yet";
    $("scanState").textContent = S_libMeta;
    $("libMeta").textContent = S_libMeta;
  } catch (e) { /* offline */ }
}
async function loadLibrary() {
  loadLibraryMeta();
  try {
    const d = await jget(API + "/api/library");
    renderLib($("libApps"), d.apps || [], "▣");
    renderLib($("libFiles"), d.files || [], "▯");
    $("libCountApps").textContent = `(${(d.apps || []).length})`;
    $("libCountFiles").textContent = `(${(d.files || []).length})`;
    S.libLoaded = true;
  } catch (e) {
    toast("Library unavailable — backend offline.", "err");
  }
}
function renderLib(container, items, ic) {
  container.innerHTML = "";
  const q = ($("libSearch").value || "").toLowerCase();
  const shown = items.filter(n => !q || n.includes(q)).slice(0, 400);
  if (!shown.length) {
    container.appendChild(el("div", "lib-empty",
      items.length ? "no match" : "nothing indexed yet — run a scan"));
    return;
  }
  shown.forEach(n => {
    const b = el("button", "lib-item");
    b.appendChild(el("span", "ic", ic));
    b.appendChild(el("span", null, n));
    b.onclick = async () => {
      try {
        const d = await jpost(API + "/api/library/open", { name: n });
        toast(d.reply || "opened", "ok");
      } catch (e) { toast("backend offline", "err"); }
    };
    container.appendChild(b);
  });
}
function showView(name) {
  S.view = name;
  $("viewChat").classList.toggle("hidden", name !== "chat");
  $("viewLibrary").classList.toggle("hidden", name !== "library");
  document.querySelectorAll(".sb-item").forEach(b =>
    b.classList.toggle("active", b.dataset.nav === name ||
      (name === "chat" && b.dataset.nav === "chat")));
  if (name === "library") loadLibrary();
  if (name === "tasks") { openPanel(); showView("chat"); }
  if (name === "settings") { openSettings(); showView("chat"); }
}

/* ─────────────────────────── wiring ─────────────────────────── */
function bind() {
  // composer
  $("btnSend").onclick = send;
  $("inp").addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
  });
  $("inp").addEventListener("input", () => {
    previewIntent();
    $("inp").style.height = "auto";
    $("inp").style.height = Math.min($("inp").scrollHeight, 140) + "px";
  });
  $("modeSel").onchange = () => {
    $("chipMode").textContent = $("modeSel").value.toUpperCase();
    if (S.backend) jpost(API + "/api/settings", { mode: $("modeSel").value });
  };
  $("btnStop").onclick = () => jpost(API + "/api/stop").catch(() => {});

  // topbar
  $("btnSide").onclick = () => $("sidebar").classList.toggle("slim");
  $("btnSettingsTop").onclick = openSettings;
  $("btnPanel").onclick = () => S.panelOpen ? closePanel() : openPanel();
  $("btnPanelClose").onclick = closePanel;
  $("btnPanelClear").onclick = () => { $("steps").innerHTML = ""; $("logs").innerHTML = ""; };
  $("btnListen").onclick = () => setAutolisten(!S.settings.autolisten);
  $("s_autolisten").onchange = () => setAutolisten($("s_autolisten").checked);
  $("s_show_island_when_minimized").onchange = async () => {
    const on = $("s_show_island_when_minimized").checked;
    S.settings.show_island_when_minimized = on;
    try {
      const d = await jpost(API + "/api/settings", { show_island_when_minimized: on });
      if (d.settings) applySettings(d.settings);
    } catch (e) {
      $("s_show_island_when_minimized").checked = !on;
      S.settings.show_island_when_minimized = !on;
      toast("Could not change Dynamic Island setting.", "err");
    }
  };
  $("btnPin").onclick = async () => {
    try {
      const d = await jpost(API + "/api/window/pin");
      if (d.settings) applySettings(d.settings);
      $("btnPin").classList.toggle("pinned", !!d.settings.always_on_top);
    } catch (e) { toast("backend offline", "err"); }
  };

  // sidebar nav
  document.querySelectorAll(".sb-item").forEach(b =>
    b.onclick = () => {
      const nav = b.dataset.nav;
      if (nav === "chat") showView("chat");
      else if (nav === "tasks") {
        S.panelOpen ? closePanel() : openPanel();
        showView("chat");
      }
      else if (nav === "library") showView("library");
      else if (nav === "settings") { openSettings(); }
    });
  $("btnNew").onclick = () => {
    $("msgs").innerHTML = "";
    $("greet").classList.remove("compact");
    showView("chat");
  };

  // stage + theme quick controls
  document.querySelectorAll("#segVisual button").forEach(b => b.onclick = () => {
    setStage(b.dataset.vis);
    if (S.backend) jpost(API + "/api/settings", { hud_visual: b.dataset.vis })
      .then(d => { if (d.settings) applySettings(d.settings); })
      .catch(() => toast("Could not save stage setting.", "err"));
  });
  document.querySelectorAll("#themeDots .th").forEach(b => b.onclick = () => {
    document.body.dataset.theme = b.dataset.th;
    document.querySelectorAll("#themeDots .th").forEach(x => x.classList.toggle("on", x === b));
    $("s_theme").value = b.dataset.th;
    if (S.backend) jpost(API + "/api/settings", { theme: b.dataset.th });
  });

  // library
  $("btnLibScan").onclick = async () => {
    try { await jpost(API + "/api/library/scan"); toast("Scanning apps & files…", "ok");
      setTimeout(loadLibrary, 2500);
    } catch (e) { toast("backend offline", "err"); }
  };
  $("btnLibClose").onclick = () => showView("chat");
  $("libSearch").oninput = () => { if (S.libLoaded) loadLibrary(); };

  // settings modal
  $("btnSetClose").onclick = closeSettings;
  $("btnSetSave").onclick = () => { saveSettings(); closeSettings(); };
  $("btnLocalTest").onclick = async () => {
    const state = $("localTestState");
    state.textContent = "testing…";
    try {
      // Save first so the backend tests exactly what is shown in the form.
      await saveSettings();
      const d = await jpost(API + "/api/local/test", {});
      state.textContent = d.message || "connected";
      state.style.color = "var(--ok)";
      toast("Local AI connection is ready.", "ok");
    } catch (e) {
      state.textContent = e.message || "connection failed";
      state.style.color = "var(--err)";
      toast(state.textContent, "err");
    }
  };
  document.querySelectorAll("#setTabs button").forEach(b => b.onclick = () => {
    document.querySelectorAll("#setTabs button").forEach(x => x.classList.toggle("on", x === b));
    document.querySelectorAll(".set-page").forEach(p =>
      p.classList.toggle("on", p.dataset.page === b.dataset.tab));
  });
  $("btnVoiceTest").onclick = async () => {
    if (!S.backend) { sayFallback("Voice test — all systems nominal."); return; }
    try { await jpost(API + "/api/speak", { text: "Voice test — all systems nominal, sir." }); }
    catch (e) { sayFallback("Voice test — all systems nominal."); }
  };
  $("btnRescan").onclick = async () => {
    try { await jpost(API + "/api/library/scan"); $("scanState").textContent = "scanning…"; }
    catch (e) { toast("backend offline", "err"); }
  };

  // keys
  $("btnKeySave").onclick = async () => {
    const prov = $("k_provider").value, key = $("k_key").value.trim();
    if (!key) { toast("Paste the key first.", "warn"); return; }
    try {
      const d = await jpost(API + "/api/keys", { provider: prov, key: key });
      S.providers = d.providers || S.providers;
      if (d.voice_models) S.voiceModels = d.voice_models;
      fillVoiceModels();
      renderProvStrip($("provStrip")); renderProvStrip($("provStrip2"));
      $("k_key").value = "";
      toast(prov + " key saved — stored in settings.json and .env", "ok");
      chimeOk();
    } catch (e) { toast("backend offline", "err"); }
  };
  $("btnKeyClear").onclick = async () => {
    const prov = $("k_provider").value;
    try {
      const d = await jpost(API + "/api/keys", { provider: prov, key: "" });
      S.providers = d.providers || S.providers;
      if (d.voice_models) S.voiceModels = d.voice_models;
      fillVoiceModels();
      renderProvStrip($("provStrip")); renderProvStrip($("provStrip2"));
      toast(prov + " key cleared", "ok");
    } catch (e) { toast("backend offline", "err"); }
  };

  // e-mail modal
  $("btnEmailClose").onclick = () => $("emailModal").classList.add("hidden");
  $("btnEmailSave").onclick = async () => {
    const email = $("e_email").value.trim();
    const fid = $("e_formspree").value.trim();
    if (!email.includes("@")) { toast("That gmail does not look right, sir.", "warn"); return; }
    await saveSettings({
      user_email: email,
      user_name: $("e_name").value.trim() || S.settings.user_name || "",
      formspree_id: fid,
    });
    $("emailModal").classList.add("hidden");
  };

  // escape closes modals
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") {
      $("settings").classList.add("hidden");
      $("emailModal").classList.add("hidden");
    }
  });
}

/* ─────────────────────────── init ─────────────────────────── */
window.addEventListener("load", () => {
  try { document.body.dataset.theme = normalizeTheme(localStorage.getItem("thursday_theme")); }
  catch (e) {}
  greetByClock();
  bind();
  initParticleOrbs();
  // Wait briefly for the first ping so the saved boot_sound setting is known.
  // The fallback keeps the HUD responsive if the backend is slow or offline.
  const bootFallback = setTimeout(boot, 900);
  ping().then(() => { clearTimeout(bootFallback); boot(); });
  setInterval(ping, 4000);
  poll();
  setInterval(poll, 800);
});
