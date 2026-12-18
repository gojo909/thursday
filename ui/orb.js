/* ─────────────────────────── thinking orb ────────────────────────────────
   Dotted thought-orb for the Thursday HUD, powered by the vendored
   thinking-orbs engine (see orb-engine.js).

   A canvas opts in with  <canvas data-orb>  and is driven by the state
   classes on its host element, the way the HUD already annotates .viz:

     host.listening  → "listening"   waveform rolls through the rings
     host.speaking   → "composing"   undulating multi-band sash
     host.busy       → "working"     particles on tilted orbits
     idle            → "breathing"   a ring slowly morphing

   Override with data-orb-state="searching" (any of the nine states), pick
   the tuned preset with data-orb-size="64" or "20", and pin the host with
   data-orb-host="#selector" when the classes live further up the tree.
   ─────────────────────────────────────────────────────────────────────── */
(function () {
  "use strict";
  const E = window.ThinkingOrbEngine;
  if (!E) return;

  const LABELS = {
    working: "Working…",
    searching: "Searching…",
    solving: "Solving…",
    listening: "Listening…",
    connecting: "Connecting…",
    weaving: "Weaving…",
    composing: "Composing…",
    breathing: "Thursday is thinking…",
    shaping: "Shaping…",
  };
  const STATES = Object.keys(LABELS);
  const IDLE = "breathing";
  const REDUCED = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  const reduced = () => !!(REDUCED && REDUCED.matches);

  /* ── colour ─────────────────────────────────────────────────────────── */
  function parseColor(value) {
    const v = (value || "").trim();
    let m = v.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
    if (m) {
      let h = m[1];
      if (h.length === 3) h = h.replace(/./g, c => c + c);
      const n = parseInt(h, 16);
      return { r: n >> 16 & 255, g: n >> 8 & 255, b: n & 255 };
    }
    m = v.match(/^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)/i);
    return m ? { r: +m[1], g: +m[2], b: +m[3] } : null;
  }

  function readTheme() {
    const cs = getComputedStyle(document.body);
    const scheme = (cs.colorScheme || "").toLowerCase();
    let dark;
    if (scheme.indexOf("dark") !== -1) dark = true;
    else if (scheme.indexOf("light") !== -1) dark = false;
    else {
      const bg = parseColor(cs.getPropertyValue("--bg"));
      dark = !bg || bg.r * 0.299 + bg.g * 0.587 + bg.b * 0.114 < 140;
    }
    // The engine tints toward the theme accent: bright ink on dark
    // substrates, deep ink on light ones.
    const tint = parseColor(cs.getPropertyValue("--accent2")) || parseColor(cs.getPropertyValue("--accent"));
    return { dark, tint };
  }

  function hostOf(canvas) {
    const sel = canvas.getAttribute("data-orb-host");
    if (sel) {
      try { return canvas.closest(sel) || document.querySelector(sel) || canvas; } catch (e) { /* bad selector */ }
    }
    return canvas.closest(".viz, .island") || canvas.parentElement || canvas;
  }

  function stateOf(host, canvas) {
    const pinned = canvas.getAttribute("data-orb-state");
    if (pinned && LABELS[pinned]) return pinned;
    if (host.classList.contains("speaking")) return "composing";
    if (host.classList.contains("busy")) return "working";
    if (host.classList.contains("listening")) return "listening";
    return IDLE;
  }

  /* ── one orb ────────────────────────────────────────────────────────── */
  function mount(canvas, options) {
    if (!canvas || canvas._orb || !canvas.getContext) return null;
    const o = options || {};
    const presetSize = o.presetSize === 20 || canvas.getAttribute("data-orb-size") === "20" ? 20 : 64;
    const host = o.host || hostOf(canvas);
    const speedMul = o.speed || 1;
    const densityPow = o.densityPow == null ? 0.6 : o.densityPow;
    const dprCap = o.dprCap || 2;

    const ctx = canvas.getContext("2d");
    if (!ctx) return null;

    let state = "";
    let frameFn = null;
    let opts = null;
    let baseSpeed = 1;
    let size = 0;
    let dpr = 0;
    // Start a little way in so the reduced-motion still frame is composed
    // rather than caught at a degenerate t=0.
    let phase = 0.6;
    let last = 0;
    let raf = 0;
    let running = false;
    let visible = true;
    let themeTick = 0;
    let theme = readTheme();
    let lastState = "";

    function configure() {
      const next = stateOf(host, canvas);
      if (next === state && opts) return;
      state = next;
      const preset = E.resolvePreset(state, presetSize);
      // The library only tunes the 20 / 64 presets; a larger hero canvas
      // keeps the same look but earns proportionally more dots. "working"
      // is a deliberately sparse particle field, so it gets extra density
      // on the big canvas to still read as an orb.
      let density = Math.pow(Math.max(1, size / presetSize), densityPow);
      if (preset.mode === "orbits" && size >= 96) density *= 2;
      opts = density > 1.02 ? E.scaleCounts(preset.opts, density) : preset.opts;
      frameFn = E.MODE_FRAMES[preset.mode];
      baseSpeed = preset.speed;
      if (!canvas.getAttribute("aria-label")) canvas.setAttribute("aria-label", LABELS[state] || "Thursday");
    }

    function resize() {
      const rect = canvas.getBoundingClientRect();
      const css = Math.max(1, Math.round(Math.min(rect.width, rect.height) || rect.width || 230));
      const ratio = Math.min(window.devicePixelRatio || 1, dprCap);
      if (css === size && ratio === dpr) return false;
      size = css;
      dpr = ratio;
      canvas.width = Math.round(size * dpr);
      canvas.height = Math.round(size * dpr);
      lastState = "";
      return true;
    }

    function draw(now) {
      const dt = last ? Math.min(0.1, Math.max(0, (now - last) / 1000)) : 0;
      last = now;
      if (!frameFn) return;
      configure();
      if (visible && !reduced()) phase += dt * baseSpeed * speedMul;
      if (++themeTick % 30 === 0) theme = readTheme();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, size, size);
      E.paintFrame(ctx, frameFn(size, phase, opts), theme.dark, theme.tint);
      if (state !== lastState) {
        lastState = state;
        canvas.setAttribute("aria-label", LABELS[state] || "Thursday");
      }
    }

    const loop = now => {
      if (!running) return;
      if (!canvas.isConnected) { running = false; return; }
      draw(now);
      raf = requestAnimationFrame(loop);
    };
    function start() {
      if (running || reduced() || document.visibilityState === "hidden") return;
      running = true;
      last = 0;
      raf = requestAnimationFrame(loop);
    }
    function stop() {
      running = false;
      cancelAnimationFrame(raf);
    }
    function kick() {
      if (reduced()) {
        stop();
        if (frameFn) draw(performance.now());
        return;
      }
      if (visible) start();
    }

    if (resize()) configure();
    configure();
    draw(performance.now());
    if (!reduced()) start();

    const io = typeof IntersectionObserver !== "undefined"
      ? new IntersectionObserver(entries => {
          visible = entries[0].isIntersecting;
          if (visible) start(); else stop();
        }) : null;
    if (io) io.observe(canvas);
    else visible = true;

    const ro = typeof ResizeObserver !== "undefined"
      ? new ResizeObserver(() => {
          const before = state;
          if (resize()) { state = ""; configure(); if (state !== before) canvas.setAttribute("aria-label", LABELS[state]); }
          if (reduced()) draw(performance.now());
        }) : null;
    if (ro) ro.observe(canvas);

    const onVis = () => {
      if (document.visibilityState === "hidden") stop();
      else if (visible) start();
    };
    document.addEventListener("visibilitychange", onVis);
    const onMotion = () => { stop(); draw(performance.now()); if (!reduced()) start(); };
    if (REDUCED) {
      REDUCED.addEventListener ? REDUCED.addEventListener("change", onMotion) : REDUCED.addListener(onMotion);
    }
    // Theme switches only repaint; the palette is re-read inside draw().
    const themeWatch = typeof MutationObserver !== "undefined"
      ? new MutationObserver(() => { themeTick = 29; if (reduced()) draw(performance.now()); })
      : null;
    if (themeWatch) themeWatch.observe(document.body, { attributes: true, attributeFilter: ["data-theme", "class"] });
    // Busy / speaking / listening are toggled as classes on the host; react
    // even when the main loop is paused for reduced motion.
    const stateWatch = typeof MutationObserver !== "undefined"
      ? new MutationObserver(() => { state = ""; configure(); if (reduced()) draw(performance.now()); })
      : null;
    if (stateWatch) stateWatch.observe(host, { attributes: true, attributeFilter: ["class"] });

    canvas._orb = {
      kick,
      refresh() { themeTick = 29; state = ""; resize(); configure(); if (reduced()) draw(performance.now()); },
      destroy() {
        stop();
        if (io) io.disconnect();
        if (ro) ro.disconnect();
        if (themeWatch) themeWatch.disconnect();
        if (stateWatch) stateWatch.disconnect();
        document.removeEventListener("visibilitychange", onVis);
        if (REDUCED) {
          REDUCED.removeEventListener ? REDUCED.removeEventListener("change", onMotion) : REDUCED.removeListener(onMotion);
        }
        canvas._orb = null;
      },
    };
    return canvas._orb;
  }

  function autoInit() {
    document.querySelectorAll("canvas[data-orb]").forEach(cv => {
      if (cv._orb) return;
      mount(cv, {
        presetSize: cv.getAttribute("data-orb-size") === "20" ? 20 : 64,
        speed: parseFloat(cv.getAttribute("data-orb-speed")) || 1,
      });
    });
  }

  window.ThursdayOrbs = { mount, refresh: autoInit, states: STATES };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", autoInit);
  else autoInit();
})();
