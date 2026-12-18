"""
THURSDAY 2.0 — HUD backend.
Run:  python server.py            (app window)
      python server.py --browser  (browser fallback)
Roles:  CHAT -> Groq | AGENT (clicking) -> Gemini/ChatGPT | CURSOR -> DeepSeek
INPUT:  ONE box. Every line is classified as CHAT or COMMAND (intent.py) — rules first,
        a small LLM only for ambiguous lines. Prefix "chat:" / "do:" or use the mode selector to force it.
VOICE:  every reply is spoken. API voice (OpenAI TTS) first, local Windows voice as fallback.
Keys:   API keys are loaded from the project-root .env file
MIC:    ALWAYS-ON by default — every recognized phrase is routed through chat/command classification.
WINDOW: task sequence — 1) snapshot the desktop, 2) minimise the HUD and EVERY open app,
        3) wait until the desktop is truly clear, 4) ONLY THEN start vision/planning.
        When the task ends (any outcome) every window is restored to its EXACT original
        size/position, then the task model chooses which visible window should finish
        in the foreground. If that is not the HUD, the HUD stays minimised.
        The HUD is NOT always-on-top by default — the 📌 PIN button (or settings) pins it,
        so you can move freely between the Thursday window and your other windows.
STEPS:  settings "steps" caps the agent loop. 0 = as many steps as needed (safety cap 200).
EMERGENCY STOP: slam mouse to TOP-LEFT corner, or the STOP button.
"""
import os, sys, json, time, threading, subprocess, argparse, webbrowser, base64, io, tempfile, re
import http.server
from urllib.parse import urlparse, parse_qs

IS_WIN = os.name == "nt"

def _module_ok(name):
    try:
        __import__(name); return True
    except Exception:
        return False

def _ensure_deps():
    """Auto pip-install anything missing so a fresh machine never dead-ends.
    Skipped inside the frozen exe (everything is bundled there)."""
    if getattr(sys, "frozen", False):
        return
    need = {"requests": "requests", "pyautogui": "pyautogui", "PIL": "Pillow",
            "numpy": "numpy", "dotenv": "python-dotenv", "webview": "pywebview",
            "pyttsx3": "pyttsx3", "sounddevice": "sounddevice",
            "speech_recognition": "SpeechRecognition"}
    missing = [pkg for mod, pkg in need.items() if not _module_ok(mod)]
    if not missing:
        return
    print("[Thursday] missing libraries — installing:", ", ".join(missing))
    for pkg in missing:
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install",
                                   "--disable-pip-version-check", pkg])
        except Exception as e:
            print(f"[Thursday] could not install {pkg}: {e}  (run:  pip install {pkg})")

_ensure_deps()

import requests
from PIL import Image, ImageDraw

if getattr(sys, "frozen", False):                    # running as Thursday.exe
    HERE    = os.path.dirname(sys.executable)        # keys + settings live next to the exe
    RES_DIR = getattr(sys, "_MEIPASS", HERE)         # bundled ui/ resources
else:
    HERE = os.path.dirname(os.path.abspath(__file__))
    RES_DIR = HERE
UI_DIR = os.path.join(RES_DIR, "ui")
if HERE not in sys.path: sys.path.insert(0, HERE)

import voice, local_brain, intent
from agent import (execute, screenshot_b64, flagged, ask_model, chat,
                   load_keys, KEYS, PROVIDERS, ALL_MODELS, LAST_RAW,
                   aim, pick_default_model, configure_local, W, H,
                   transcribe_audio, GROQ_STT_MODELS, OPENAI_STT_MODELS,
                   DEEPSEEK_STT_MODELS)

SUPPORTED_STT_MODELS = {"local:windows"}
SUPPORTED_STT_MODELS.update(f"groq:{m}" for m in GROQ_STT_MODELS)
SUPPORTED_STT_MODELS.update(f"deepseek:{m}" for m in DEEPSEEK_STT_MODELS)
SUPPORTED_STT_MODELS.update(f"openai:{m}" for m in OPENAI_STT_MODELS)

USER = os.environ.get("USERNAME", "sir")
SETTINGS_PATH = os.path.join(HERE, "settings.json")
DEFAULT_SETTINGS = {
    # Defaults are picked from the models your keys can actually use, so a retired
    # model name can never be baked in. Falls back to fixed names only if nothing matches.
    "model":        pick_default_model("agent") or "openai:gpt-4o",     # legacy fallback only
    "model_chat":   pick_default_model("chat")  or "groq:llama-3.3-70b-versatile",
    "model_agent":  pick_default_model("agent") or "openai:gpt-4o",
    "model_cursor": "deepseek:deepseek-chat",                            # aiming -> DeepSeek
    "steps": 7,                           # agent step cap; 0 = as many as needed (safety cap 200)
    "dry": False, "allow_destructive": False, "tts": True,
    "autolisten": True,
    "voice_model": "local:windows",        # local Windows or supported hosted STT model
    "show_island_when_minimized": True,     # Dynamic Island follows a minimized HUD by default
    "cursor_ai": False,                   # DeepSeek only sees a text description, so it can hurt aim; opt in
    "mode": "auto",                       # auto | chat | command   (the UI selector)
    "tts_engine": "auto",                 # auto = API voice, local fallback | local = Windows voice only
    "tts_voice": "onyx", "tts_model": "gpt-4o-mini-tts",
    "narrate": False,                     # also speak the agent's per-step notes
    "minimize_on_run": True,              # hide the HUD while the desktop agent works
    "minimize_all_on_run": True,          # minimise EVERY open app so the agent sees a clean desktop
    "restore_windows_after": True,        # bring the apps back (exact original size) when the task ends
    "always_on_top": False,               # ── NEW ── pin the HUD above everything (📌 PIN button toggles)
    "focus_opened_window": True,          # use the task model to choose the final foreground window
    "theme": "arc",
    # ── NEW ── user profile: greeting + outgoing e-mail use these (Settings › User info)
    "user_name": "",                      # "Welcome back, {user}" — empty says just "Welcome back."
    "user_email": "",                     # the gmail Thursday uses as the sender identity
    "formspree_id": "",                   # Formspree form code — carries outgoing e-mail (you paste it)
    "groq_key": "",                       # Groq API key pasted in Settings (memory: settings.json)
    "local_base_url": "http://127.0.0.1:11434/v1",  # Ollama / LM Studio endpoint
    "local_model": "",                    # local model name, e.g. llama3.1:8b
    "local_api_key": "local",             # usually ignored by local servers
    # ── NEW ── stage / appearance
    "hud_visual": "animation",            # animation = glowing Thursday core | video = live screen feed
    "boot_sound": False,                  # keep startup silent by default
    "show_boot": True,                    # 0.6 s loading screen on launch
    # ── NEW ── speech detail
    "tts_voice_local": "",                # Windows SAPI voice used by the local engine (Settings › Voice)
    "speak_errors": False,                # side-panel errors are spoken ONLY if this is on
    # ── NEW ── windows & startup
    "windows_on_open": True,              # allow / disallow Thursday rearranging windows when it opens
    "scan_on_start": True,                # index all apps + files when Thursday opens
}

THEMES = {"arc", "carbon", "iron", "stealth", "war", "holo", "ember"}

_MODEL_KEYS = ("model", "model_chat", "model_agent", "model_cursor")

def load_settings():
    s = dict(DEFAULT_SETTINGS)
    try:
        if os.path.exists(SETTINGS_PATH):
            with open(SETTINGS_PATH, encoding="utf-8") as f:
                s.update(json.load(f))
    except Exception: pass
    changed = False
    if s.get("theme") not in THEMES:
        s["theme"] = DEFAULT_SETTINGS["theme"]
        changed = True
    # drop saved models that are no longer offered (decommissioned / retired)
    for k in _MODEL_KEYS:
        valid_local = (isinstance(s.get(k), str) and s.get(k).startswith("local:")
                       and bool(s.get("local_base_url")))
        if s.get(k) not in ALL_MODELS and not valid_local:
            print(f"[settings] {k}={s.get(k)!r} is no longer available — using {DEFAULT_SETTINGS[k]!r}")
            s[k] = DEFAULT_SETTINGS[k]
            changed = True
    if s.get("voice_model") not in SUPPORTED_STT_MODELS:
        print(f"[settings] voice_model={s.get('voice_model')!r} is no longer supported — using local Windows recognition")
        s["voice_model"] = DEFAULT_SETTINGS["voice_model"]
        changed = True
    if changed:
        try:
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(s, f, indent=2, ensure_ascii=False)
        except Exception: pass
    return s

def save_settings(s):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(s, f, indent=2, ensure_ascii=False)
            f.write("\n")
        return True
    except Exception as e: print("[settings]", e)
    return False

SETTINGS = load_settings()
configure_local(SETTINGS.get("local_base_url"), SETTINGS.get("local_model"),
                SETTINGS.get("local_api_key", "local"))

# keep the local-brain profile (e-mail etc.) and the chosen Windows voice in sync
local_brain.set_profile(SETTINGS)
voice.set_local_voice(SETTINGS.get("tts_voice_local", ""))

BUSY, STOP, HUD_SEEN = {"flag": False}, {"flag": False}, {"flag": False}
ONLINE = {"internet": None}
_SHOT_LOCK = threading.Lock()

# ── window manager ───────────────────────────────────────────────────────────
# pywebview window handle so the agent loop can hide/restore the HUD.
# Stays None in --browser mode (a browser tab can't be minimized for us).
WIN = {"win": None}
ISLAND = {"win": None}
ISLAND_STATE = {"shown": False, "last_minimized": False}
# Task-stage bookkeeping:
#   saved — windows WE minimised: [(hwnd, was_maximized, (l, t, r, b))]
#   pre   — hwnds that existed BEFORE the task (so new ones can be recognised)
#   new   — hwnds that appeared DURING the task, in order of appearance
WM = {"saved": [], "pre": set(), "new": [], "tracking": False}

def window_minimize():
    """Get the HUD out of the screenshot so the agent can actually see the desktop."""
    w = WIN["win"]
    if not w: return
    try: w.minimize()
    except Exception as e: print("[window] minimize failed:", e)

def window_restore():
    """Bring the HUD back after a task. Safe to call from any exit path."""
    w = WIN["win"]
    if not w: return
    try:
        w.restore()
    except Exception:
        try: w.show()
        except Exception: pass

def apply_on_top(flag=None):
    """Pin / unpin the HUD above all other windows (📌 PIN). pywebview first, ctypes fallback."""
    if flag is None: flag = SETTINGS.get("always_on_top", False)
    SETTINGS["always_on_top"] = bool(flag)
    w = WIN["win"]
    if w:
        try: w.on_top = bool(flag)                       # pywebview 4.x setter
        except Exception: pass
    if IS_WIN:
        hwnd = _hud_hwnd()
        if hwnd:
            try:
                _u32.SetWindowPos(hwnd, -1 if flag else -2,   # HWND_TOPMOST / HWND_NOTOPMOST
                                  0, 0, 0, 0, 0x0002 | 0x0001)  # SWP_NOMOVE | SWP_NOSIZE
            except Exception: pass

def _hud_hwnd():
    """Native handle of the HUD window (0 if unknown)."""
    w = WIN["win"]
    if w:
        try:
            native = getattr(w, "native", None)
            for attr in ("Handle", "handle", "hwnd"):
                value = getattr(native, attr, 0) if native else 0
                if value: return int(value)
        except Exception: pass
    try:
        finder = globals().get("_find_hud_window")
        return int(finder() or 0) if finder else 0
    except Exception:
        return 0

if IS_WIN:
    import ctypes
    from ctypes import wintypes

    _u32 = ctypes.windll.user32
    _RECT = wintypes.RECT
    _DWMWA_CLOAKED = 14
    _SW_MINIMIZE, _SW_RESTORE, _SW_SHOWMAXIMIZED, _SW_SHOW = 6, 9, 3, 5
    _GWL_EXSTYLE, _WS_EX_TOOLWINDOW = -20, 0x00000080
    _SKIP_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd",      # taskbars
                     "Progman", "WorkerW",                           # desktop / wallpaper
                     "Windows.UI.Core.CoreWindow",                   # Start menu / search hosts
                     "Windows.UI.Composition.DesktopWindowContentBridge"}

    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _u32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]

    def _find_hud_window():
        found = []
        def cb(hwnd, _lp):
            try:
                n = _u32.GetWindowTextLengthW(hwnd)
                if n <= 0: return True
                title = ctypes.create_unicode_buffer(n + 1)
                _u32.GetWindowTextW(hwnd, title, n + 1)
                if title.value.strip().upper() == "THURSDAY":
                    found.append(hwnd)
                    return False
            except Exception:
                pass
            return True
        _u32.EnumWindows(_WNDENUMPROC(cb), 0)
        return found[0] if found else 0

    for _f in ("IsWindowVisible", "IsIconic", "IsZoomed", "IsWindow", "BringWindowToTop",
               "SetForegroundWindow"):
        getattr(_u32, _f).argtypes = [wintypes.HWND]
        getattr(_u32, _f).restype  = wintypes.BOOL
    _u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _u32.GetWindowTextLengthW.restype  = ctypes.c_int
    _u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _u32.GetClassNameW.argtypes  = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _u32.ShowWindow.argtypes     = [wintypes.HWND, ctypes.c_int]
    _u32.GetWindowRect.argtypes  = [wintypes.HWND, ctypes.POINTER(_RECT)]
    _u32.GetWindowRect.restype   = wintypes.BOOL
    _u32.MoveWindow.argtypes     = [wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.BOOL]

    def _is_cloaked(hwnd):
        """UWP ghost windows report visible but are cloaked — skip them."""
        try:
            v = ctypes.c_int(0)
            ctypes.windll.dwmapi.DwmGetWindowAttribute(
                hwnd, _DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
            return v.value != 0
        except Exception:
            return False

    def _enum_app_windows(include_iconic=False):
        """Visible top-level real app windows: [(hwnd, title)].
        include_iconic=True also lists already-minimised windows (for the pre-task snapshot)."""
        hwnds = []
        def cb(hwnd, _lp):
            try:
                if not _u32.IsWindowVisible(hwnd): return True
                if not include_iconic and _u32.IsIconic(hwnd): return True
                if _u32.GetWindowLongW(hwnd, _GWL_EXSTYLE) & _WS_EX_TOOLWINDOW: return True
                if _is_cloaked(hwnd):              return True
                n = _u32.GetWindowTextLengthW(hwnd)
                if n <= 0:                         return True   # no title -> not a real app window
                title = ctypes.create_unicode_buffer(n + 1)
                _u32.GetWindowTextW(hwnd, title, n + 1)
                cls   = ctypes.create_unicode_buffer(64)
                _u32.GetClassNameW(hwnd, cls, 64)
                t = title.value.strip()
                if cls.value in _SKIP_CLASSES:     return True
                if not t or t == "Program Manager" or t == "THURSDAY": return True
                hwnds.append((hwnd, t))
            except Exception:
                pass
            return True
        _u32.EnumWindows(_WNDENUMPROC(cb), 0)
        return hwnds

    def _window_rect(hwnd):
        rc = _RECT()
        try:
            if _u32.GetWindowRect(hwnd, ctypes.byref(rc)):
                return (rc.left, rc.top, rc.right, rc.bottom)
        except Exception:
            pass
        return (0, 0, 0, 0)

    def window_stage_start():
        """Snapshot the desktop, then minimise every open app (the console included),
        remembering each window's maximised flag and EXACT rectangle for the restore."""
        WM["pre"] = {h for h, _t in _enum_app_windows(include_iconic=True)}
        WM["new"] = []; WM["tracking"] = True
        WM["saved"] = []
        if not SETTINGS.get("minimize_all_on_run", True): return
        hud = _hud_hwnd()
        for hwnd, title in _enum_app_windows(include_iconic=False):
            if hwnd == hud: continue
            try:
                was_max = bool(_u32.IsZoomed(hwnd))
                rect    = _window_rect(hwnd)
                _u32.ShowWindow(hwnd, _SW_MINIMIZE)
                WM["saved"].append((hwnd, was_max, rect))
                WM["pre"].add(hwnd)
            except Exception: pass
        # the console counts as an open window too
        try:
            con = ctypes.windll.kernel32.GetConsoleWindow()
            if (con and con != hud and _u32.IsWindowVisible(con)
                    and not _u32.IsIconic(con)):
                was_max = bool(_u32.IsZoomed(con))
                rect    = _window_rect(con)
                _u32.ShowWindow(con, _SW_MINIMIZE)
                WM["saved"].append((con, was_max, rect))
                WM["pre"].add(con)
        except Exception: pass
        if WM["saved"]:
            emit("log", msg=f"[window] cleared the desktop — {len(WM['saved'])} app window(s) minimised",
                 cls="l-sys")

    def wait_desktop_clear(timeout=3.0):
        """Block until every window we minimised is really iconic (or timeout), then settle.
        Vision/planning only starts after this returns."""
        if not IS_WIN:
            time.sleep(0.6); return
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if all(_u32.IsIconic(h) for h, _m, _r in WM["saved"]):
                    break
            except Exception:
                break
            time.sleep(0.15)
        time.sleep(0.5)                              # final settle before the FIRST screenshot

    def window_track_new():
        """Notice windows that appeared DURING the task (the apps the goal opened)."""
        if not IS_WIN or not WM["tracking"]: return
        hud = _hud_hwnd()
        for hwnd, title in _enum_app_windows(include_iconic=False):
            if hwnd == hud or hwnd in WM["pre"] or hwnd in WM["new"]: continue
            WM["new"].append(hwnd)
            emit("log", msg=f"[window] task opened: {title[:60]}", cls="l-sys")

    def _force_foreground(hwnd):
        """Bring a window to the top and give it focus (ALT-key trick lifts the foreground lock)."""
        try:
            _u32.keybd_event(0x12, 0, 0, 0)          # ALT down
            _u32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0002 | 0x0001)   # HWND_TOP, no move/size
            _u32.SetForegroundWindow(hwnd)
            _u32.keybd_event(0x12, 0, 2, 0)          # ALT up
        except Exception: pass

    def window_stage_end(model_id="", goal="", summary=""):
        """Restore apps, ask the model for the final foreground window, then finish the HUD.
        Called from run_agent's finally: runs on done, STOP, errors, cap and crashes."""
        WM["tracking"] = False
        saved, WM["saved"] = WM["saved"], []
        if SETTINGS.get("restore_windows_after", True):
            done = 0
            for hwnd, was_max, rect in saved:
                try:
                    if _u32.IsWindow(hwnd):                       # closed meanwhile -> skip
                        _u32.ShowWindow(hwnd, _SW_SHOWMAXIMIZED if was_max else _SW_RESTORE)
                        if not was_max and rect != (0, 0, 0, 0):
                            l, t, r, b = rect
                            _u32.MoveWindow(hwnd, l, t, r - l, b - t, True)   # exact original size
                        done += 1
                except Exception: pass
            if done:
                emit("log", msg=f"[window] restored {done} app window(s) to their original size",
                     cls="l-sys")
        candidates = _final_window_candidates()
        if not SETTINGS.get("focus_opened_window", True):
            target, reason = 0, "AI final-window choice disabled in Settings"
        else:
            target, reason = _ai_choose_final_window(model_id, goal, summary, candidates)
            if target is None:
                target = _heuristic_final_window(candidates, goal)
                reason = f"fallback: {reason}"
        target_row = next((c for c in candidates if int(c["hwnd"]) == int(target)), None)
        target_title = target_row["title"] if target_row else "THURSDAY (HUD)"
        emit("log", msg=f"[window] final foreground choice: {target_title} ({reason})", cls="l-sys")
        if target and _u32.IsWindow(target):
            # The chosen work window remains visible and above every other app.
            window_minimize()                 # keep the HUD from covering the result
            _force_foreground(target)
            if SETTINGS.get("show_island_when_minimized", True):
                island_show()
            else:
                island_hide()
        else:
            # THURSDAY is the selected final window: restore it and keep the
            # Dynamic Island hidden because it is no longer needed.
            window_restore()
            island_hide()
        WM["new"] = []; WM["pre"] = set()
else:
    def apply_on_top(flag=None): pass
    def window_stage_start():  pass
    def wait_desktop_clear(timeout=3.0): time.sleep(0.6)
    def window_track_new():    pass
    def window_stage_end(*_args): window_restore()

def island_show():
    if not SETTINGS.get("show_island_when_minimized", True):
        return
    w = ISLAND["win"]
    if w:
        try:
            w.show()
            if not ISLAND_STATE["shown"]:
                ISLAND_STATE["shown"] = True
                emit("island", state="minimized" if ISLAND_STATE["last_minimized"] else "task")
        except Exception: pass

def island_hide():
    w = ISLAND["win"]
    if w:
        try:
            w.hide()
            ISLAND_STATE["shown"] = False
        except Exception: pass

def window_state_loop():
    """Keep the island synchronized with the native HUD minimized state."""
    while True:
        try:
            hwnd = _hud_hwnd() if IS_WIN else 0
            minimized = bool(hwnd and _u32.IsIconic(hwnd))
            ISLAND_STATE["last_minimized"] = minimized
            if minimized and SETTINGS.get("show_island_when_minimized", True):
                island_show()
            elif (not minimized or not SETTINGS.get("show_island_when_minimized", True)) and not BUSY["flag"]:
                island_hide()
        except Exception:
            pass
        time.sleep(0.25)
# ─────────────────────────────────────────────────────────────────────────────

def say(text):
    if SETTINGS.get("tts", True) and text:
        voice.say(text)

def say_local(text):
    """Speak built-in lines through the same engine and voice as chat replies.
    Auto uses the selected API voice; Local uses the selected Windows voice."""
    if SETTINGS.get("tts", True) and text:
        voice.say(text, force_local=(SETTINGS.get("tts_engine", "auto") == "local"))

CURRENT = {"mode": "chat"}          # mode of the most recent user input (labels Thursday replies)

def Thursday_line(text, voice_on=True, mode=None):
    """Show a reply in the conversation AND read it aloud."""
    emit("msg", role="Thursday", mode=mode or CURRENT["mode"], text=text)
    if voice_on: say(text)

# ---------------------------------------------------------------- event bus
EVENTS, EV_LOCK, EV_ID = [], threading.Lock(), {"n": 0}
def emit(kind, **data):
    with EV_LOCK:
        EV_ID["n"] += 1
        EVENTS.append({"id": EV_ID["n"], "kind": kind, **data})
        if len(EVENTS) > 500: del EVENTS[:200]

voice.set_hooks(lambda: emit("speaking", on=True), lambda: emit("speaking", on=False))

# ---------------------------------------------------------------- API voice (OpenAI TTS)
TTS_STYLE = ("Speak as THURSDAY: a calm, precise, dry British butler. "
             "Natural pace, warm but understated, clear diction.")
_TTS = {"fails": 0, "off_until": 0.0, "warned": False}

def _tts_failed(why):
    _TTS["fails"] += 1
    if not _TTS["warned"]:                       # tell the user once per outage, not every line
        _TTS["warned"] = True
        emit("log", msg=f"[voice] API voice unavailable ({why}) — using the local voice", cls="l-err")
        emit("alert", level="warn", text="API voice unavailable — using the local voice")
    if _TTS["fails"] >= 2:                       # stop paying the timeout on every line
        _TTS["off_until"] = time.time() + 60

def api_tts(text):
    """Text -> WAV bytes via OpenAI TTS, or None so voice.py falls back to the local voice."""
    if SETTINGS.get("tts_engine", "auto") == "local": return None
    key = KEYS.get("openai")
    if not key or time.time() < _TTS["off_until"]: return None
    model = SETTINGS.get("tts_model", "gpt-4o-mini-tts")
    body = {"model": model, "voice": SETTINGS.get("tts_voice", "onyx"),
            "input": text[:4000], "response_format": "pcm"}     # raw 24 kHz 16-bit mono
    if model.startswith("gpt-4o"): body["instructions"] = TTS_STYLE
    try:
        r = requests.post("https://api.openai.com/v1/audio/speech",
                          headers={"Authorization": f"Bearer {key}"}, json=body, timeout=30)
    except Exception as e:
        _tts_failed(f"network: {str(e)[:80]}"); return None
    if r.status_code != 200:
        _tts_failed(f"HTTP {r.status_code}: {r.text[:120]}"); return None
    _TTS.update(fails=0, warned=False)
    return voice.pcm_to_wav(r.content)

voice.set_api_tts(api_tts)

def transcribe_voice_audio(wav_bytes, model_id):
    """Send captured WAV audio to the selected AI STT provider."""
    fd, path = tempfile.mkstemp(prefix="thursday_stt_", suffix=".wav")
    os.close(fd)
    try:
        with open(path, "wb") as f:
            f.write(wav_bytes)
        return transcribe_audio(path, model_id)
    finally:
        try: os.remove(path)
        except OSError: pass

voice.set_transcriber(transcribe_voice_audio)
voice.set_stt_model(SETTINGS.get("voice_model", "local:windows"))

def voice_engine_name():
    if SETTINGS.get("tts_engine", "auto") != "local" and KEYS.get("openai"):
        return f"OpenAI TTS ({SETTINGS.get('tts_voice', 'onyx')})"
    return "local Windows voice"

def voice_model_choices():
    choices = [{"id": "local:windows", "label": "Windows / local recognition"}]
    if "groq" in KEYS:
        choices.extend({"id": f"groq:{model}",
                        "label": f"Groq / {model} (fast Whisper STT)"}
                       for model in GROQ_STT_MODELS)
    if "deepseek" in KEYS:
        choices.extend({"id": f"deepseek:{model}",
                        "label": f"DeepSeek / {model} (recommended accuracy)"}
                       for model in DEEPSEEK_STT_MODELS)
    if "openai" in KEYS:
        choices.extend({"id": f"openai:{model}",
                        "label": f"OpenAI / {model} (high accuracy)"}
                       for model in OPENAI_STT_MODELS)
    # Keep a valid saved selection visible even if its key is temporarily
    # missing. This prevents the UI from silently changing it to local STT.
    saved = SETTINGS.get("voice_model")
    if saved in SUPPORTED_STT_MODELS and saved not in {c["id"] for c in choices}:
        choices.append({"id": saved, "label": f"{saved} (saved; add provider key to use)"})
    return choices

# ---------------------------------------------------------------- conversation memory
HISTORY = []                                     # [(role, text)] shared by chat AND commands

def remember(role, text):
    HISTORY.append((role, str(text)[:600]))
    del HISTORY[:-12]

def history_prompt():
    lines = [("User" if r == "user" else "Thursday") + ": " + t for r, t in HISTORY[-8:]]
    return "Conversation so far:\n" + "\n".join(lines) + "\n\nReply as Thursday to the last User message."

def shot():
    with _SHOT_LOCK: return screenshot_b64()

def _final_window_candidates():
    """Return every visible app the final selector is allowed to foreground."""
    if not IS_WIN:
        return [{"hwnd": 0, "title": "THURSDAY (HUD)"}]
    rows = [{"hwnd": 0, "title": "THURSDAY (HUD)"}]
    seen = {0}
    for hwnd, title in _enum_app_windows(include_iconic=False):
        if hwnd not in seen:
            rows.append({"hwnd": int(hwnd), "title": title})
            seen.add(hwnd)
    return rows

def _heuristic_final_window(candidates, goal=""):
    """Safe fallback when the final selector cannot reach the API."""
    by_id = {int(c["hwnd"]): c for c in candidates}
    # Prefer a window actually discovered during this task.
    for hwnd in reversed(WM.get("new", [])):
        if int(hwnd) in by_id:
            return int(hwnd)
    # If the goal names an app, match its restored title even when it was
    # already open before the task and therefore was not in WM['new'].
    words = re.findall(r"[a-z0-9]{3,}", str(goal).lower())
    for c in candidates:
        title = c["title"].lower()
        if c["hwnd"] and any(w in title for w in words):
            return int(c["hwnd"])
    return 0

def _ai_choose_final_window(model_id, goal, summary, candidates):
    """Ask the task model which restored window must finish in the foreground."""
    if not model_id or not candidates:
        return None, "no model or candidates"
    provider, _, model = model_id.partition(":")
    if provider not in KEYS:
        return None, f"{provider} key unavailable"
    choices = "\n".join(f"{c['hwnd']}: {c['title']}" for c in candidates)
    prompt = (
        "You are making the final foreground-window decision for a completed Windows desktop task.\n"
        f"User goal: {goal}\n"
        f"Agent completion summary: {summary or '(task ended without a completion summary)'}\n"
        "Restored visible window candidates (id: title):\n" + choices + "\n\n"
        "Choose exactly one candidate. Choose the app that the task used, edited, or opened. "
        "If the user said to open an app and write/create something, that app must finish on top "
        "(for example, open Notepad and write an essay => the Notepad window). "
        "Choose THURSDAY only when no task app should remain visible or the user explicitly asked "
        "to return to THURSDAY. Never choose a task indicator or an unrelated window.\n"
        "Return ONLY JSON in this form: {\"window_id\": 123, \"reason\": \"short reason\"}."
    )
    try:
        raw = chat(provider, model, KEYS[provider],
                   "Select the final foreground window. Follow the requested JSON format exactly.",
                   prompt)
        blob = re.search(r"\{.*?\}", raw or "", re.S)
        data = json.loads(blob.group(0)) if blob else {}
        selected = int(data.get("window_id")) if data.get("window_id") is not None else None
        valid = {int(c["hwnd"]) for c in candidates}
        if selected in valid:
            return selected, str(data.get("reason") or "model selection")
        # A tolerant title fallback helps with models that answer in prose.
        lower = (raw or "").lower()
        for c in candidates:
            if c["title"].lower() in lower:
                return int(c["hwnd"]), "model named the matching window"
        return None, "model returned an invalid window id"
    except Exception as e:
        return None, f"final selector failed: {str(e)[:160]}"

def _mask_hud_from_shot(raw):
    """Fallback redaction for captures taken while the HUD is still visible."""
    hwnd = _hud_hwnd()
    if not hwnd:
        return raw
    try:
        rect = _RECT()
        if not _u32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return raw
        img = Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGB")
        desktop_w = max(int(W), 1)
        desktop_h = max(int(H), 1)
        sx, sy = img.width / desktop_w, img.height / desktop_h
        box = (max(0, int(rect.left * sx)), max(0, int(rect.top * sy)),
               min(img.width, int(rect.right * sx)), min(img.height, int(rect.bottom * sy)))
        if box[2] > box[0] and box[3] > box[1]:
            ImageDraw.Draw(img).rectangle(box, fill=(3, 10, 14))
        out = io.BytesIO(); img.save(out, format="JPEG", quality=70)
        return base64.b64encode(out.getvalue()).decode()
    except Exception:
        return raw

def screen_feed_shot():
    """Capture the desktop without allowing the live feed to capture itself."""
    raw = shot()
    if not IS_WIN:
        return raw

    # pywebview does not expose a native handle consistently across its
    # WebView2 backends (and --browser has no WIN entry at all).  A missing
    # handle must not turn the feed into a permanently empty panel: use the
    # raw capture as a last-resort fallback, while masking the HUD whenever
    # Windows lets us identify it.
    return _mask_hud_from_shot(raw) if _hud_hwnd() else raw

def pick_model(role_key, role):
    """Settings model for a role, with automatic provider fallback.
    A saved model is only used if it still exists in ALL_MODELS AND its provider has a key."""
    if ONLINE["internet"] is False and "local" in KEYS:
        local_model = next((m for m in ALL_MODELS if m.startswith("local:")), None)
        if local_model:
            return local_model
    want = SETTINGS.get(role_key)
    if want and want in ALL_MODELS and want.split(":", 1)[0] in KEYS:
        return want
    dflt = pick_default_model(role)
    if dflt and dflt.split(":", 1)[0] in KEYS:
        return dflt
    for m in ALL_MODELS:
        if m.split(":", 1)[0] in KEYS:
            return m
    return None

API_SEARCH_SYSTEM = (
    "Answer the user's knowledge or web-search-style request directly using the selected API. "
    "Do not route the request to Wikipedia, cite Wikipedia, or open a Wikipedia page. "
    "Be concise, factual, and say when the answer may be out of date."
)

def api_search(query):
    """Answer local-brain knowledge lookups through Thursday's selected API."""
    if ONLINE["internet"] is False:
        return None
    model_id = pick_model("model_chat", "chat") or pick_model("model_agent", "agent")
    if not model_id:
        return None
    provider, model = model_id.split(":", 1)
    return chat(provider, model, KEYS[provider], API_SEARCH_SYSTEM, query)

local_brain.set_api_search(api_search)

# ---------------------------------------------------------------- failsafe
def refresh_internet():
    ONLINE["internet"] = local_brain.has_internet()
    if ONLINE["internet"] is False:
        emit("status", text="NO INTERNET", color="#e5c07b")
        offline_message = ("No internet connection detected, sir. Local AI and commands remain available."
                           if "local" in KEYS else
                           "No internet connection detected, sir. Local commands only.")
        voice.announce("alert", offline_message)
    return ONLINE["internet"]

def net_watchdog():
    """Failsafe loop: while Thursday is offline it keeps probing every 100 s and
    announces the moment the internet (and the AI backends) come back.
    Until then EVERY request falls back to the local brain automatically."""
    while True:
        time.sleep(100)
        try:
            up = local_brain.has_internet()
        except Exception:
            continue
        if up and ONLINE["internet"] is False:
            ONLINE["internet"] = True
            emit("status", text="READY", color="#2ed573")
            emit("log", msg="[net] internet restored — AI backends available again", cls="l-ok")
            voice.announce("done", "Internet connection restored, sir. AI backends are back online.")
        elif up and ONLINE["internet"] is None:
            ONLINE["internet"] = True
        elif not up and ONLINE["internet"] is True:
            ONLINE["internet"] = False
            emit("status", text="NO INTERNET", color="#e5c07b")

def _local_side_effects(local):
    """Local-brain replies can ask the UI for things: open panels, e-mail setup form."""
    if local.get("need_email_setup"):
        emit("email_setup")
    ui = local.get("ui")
    if ui:
        emit("ui", **ui)

def failsafe_report():
    net = refresh_internet()
    voice.chime("welcome")
    name = (SETTINGS.get("user_name") or "").strip()
    line = f"Welcome back, {name}." if name else "Welcome back."
    line += " THURSDAY two point zero is online."
    if net is False:
        line += (" No internet connection. Local AI and commands remain available, sir."
                 if "local" in KEYS else
                 " No internet connection. Local commands only, sir.")
        emit("status", text="NO INTERNET", color="#e5c07b")
    elif not KEYS:
        line += " Could not connect to API key. Simple local commands still work, sir."
        emit("status", text="NO API KEYS", color="#e5c07b")
    else:
        line += " All systems nominal — the desktop agent is standing by."
    if all(p in KEYS for p in ("groq", "gemini")):
        line += (" Specialist stack online: Groq for chat and Gemini for the desktop agent.")
    elif all(p in KEYS for p in ("groq", "openai", "deepseek")):
        line += (" Specialist stack online: Groq for chat, ChatGPT for the desktop agent, "
                 "and DeepSeek for cursor aiming.")
    if SETTINGS.get("autolisten", True):
        line += " The microphone is live — speak naturally."
    emit("sfx", name="greet")
    return line

GREETED, _GREET_LOCK = {"text": None}, threading.Lock()

def greet_once():
    """/api/ping and /api/greet both used to speak the greeting -> it played twice."""
    with _GREET_LOCK:
        if GREETED["text"] is None:
            GREETED["text"] = failsafe_report()
            # the greeting is a built-in line -> shown in the thread, spoken by the WINDOWS voice
            emit("msg", role="Thursday", mode="chat", text=GREETED["text"])
            say_local(GREETED["text"])
        return GREETED["text"]

# ---------------------------------------------------------------- microphone
MIC  = {"mode": None}          # None | 'auto' (always-on) | 'manual' (REC button)
AUTO = {"abort": False}
_VOICE_ERROR = {"text": "", "at": 0.0}

def _voice_provider_ready():
    """Check hosted STT before opening the microphone."""
    model_id = voice.stt_model()
    provider = str(model_id).split(":", 1)[0].lower()
    if provider in ("groq", "deepseek", "openai") and provider not in KEYS:
        return False, (f"No {provider.title()} API key configured for speech-to-text. "
                       "Add it in Settings → API keys, then select the STT model again.")
    return True, ""

def _voice_task_error(message):
    """Put actionable voice failures in the task panel without spam."""
    message = str(message or "Voice input failed").strip()
    now = time.time()
    if message == _VOICE_ERROR["text"] and now - _VOICE_ERROR["at"] < 8:
        return
    _VOICE_ERROR.update(text=message, at=now)
    emit("log", msg=f"[voice] {message}", cls="l-err")
    emit("alert", level="err", text=message)
    emit("ui", action="panel", state="open")

def mic_start():
    voice.stop_speaking()                        # barge-in: stop talking when you reach for the mic
    if MIC["mode"] == "auto":                    # yield the always-on window
        AUTO["abort"] = True
        t0 = time.time()
        while MIC["mode"] == "auto" and time.time() - t0 < 6:
            time.sleep(0.1)
    if MIC["mode"]:
        return "mic busy"
    ready, why = _voice_provider_ready()
    if not ready:
        _voice_task_error(why)
        emit("status", text="VOICE ERROR", color="#e06c75")
        return why
    ok, why = voice.start_listening()
    if not ok:
        _voice_task_error(why)
        say("I could not start the microphone, sir.")
        return why
    MIC["mode"] = "manual"
    emit("rec", on=True)
    emit("sfx", name="rec_on")
    emit("log", msg="[mic] listening… press ■ STOP to finish", cls="l-sys")
    emit("status", text="LISTENING", color="#98c379")
    return "ok"

def mic_stop():
    if MIC["mode"] != "manual":
        return "not recording"
    MIC["mode"] = None
    emit("rec", on=False)
    emit("sfx", name="rec_off")
    threading.Thread(target=_mic_deliver, daemon=True).start()
    return "ok"

def _mic_deliver():
    emit("status", text="TRANSCRIBING", color="#e5c07b")
    text = voice.stop_listening()
    _deliver_voice_text(text, voice.last_stt_error())

def _deliver_voice_text(text, stt_error=""):
    if stt_error:
        _voice_task_error(stt_error)
        emit("status", text="VOICE ERROR", color="#e06c75")
        return
    if not text:
        emit("alert", level="warn", text="Could not hear you — speak closer to the mic")
        emit("status", text="READY", color="#2ed573"); return
    if not _voice_text_is_meaningful(text):
        emit("log", msg=f'[mic] ignored filler/noise: "{text[:100]}"', cls="l-sys")
        emit("status", text="READY", color="#2ed573"); return
    emit("log", msg=f'[mic] heard: "{text}"', cls="l-ok")
    process_input(text, source="voice")

# ---------------------------------------------------------------- ALWAYS-ON mic
def handle_voice_command(text):
    if not _voice_text_is_meaningful(text):
        emit("log", msg=f'[mic] ignored filler/noise: "{text[:100]}"', cls="l-sys")
        emit("status", text="READY", color="#2ed573"); return
    emit("log", msg=f'[mic] heard: "{text}"', cls="l-ok")
    process_input(text, source="voice")           # every phrase is classified as chat or command

def autolisten_loop():
    """Continuous mic windows; every recognized phrase is routed immediately."""
    while True:
        text, aborted = "", False
        try:
            if voice.is_speaking():                      # never listen while Thursday is talking
                time.sleep(0.3); continue
            if (not SETTINGS.get("autolisten", True)) or MIC["mode"] or BUSY["flag"]:
                time.sleep(0.25); continue
            ready, why = _voice_provider_ready()
            if not ready:
                _voice_task_error(why)
                time.sleep(2); continue
            t0 = time.time()
            ok, why = voice.start_listening()
            if not ok:
                _voice_task_error(why)
                time.sleep(1); continue
            MIC["mode"] = "auto"
            emit("rec", on=True, auto=True)
            emit("status", text="LISTENING — speak naturally", color="#98c379")
            waited = 0.0
            while (waited < 6.0 and not AUTO["abort"]
                   and SETTINGS.get("autolisten", True) and MIC["mode"] == "auto"):
                time.sleep(0.25); waited += 0.25
            aborted = AUTO["abort"]; AUTO["abort"] = False
            text = voice.stop_listening()
            stt_error = voice.last_stt_error()
            if stt_error:
                _voice_task_error(stt_error)
                text = ""
            if text and voice.spoke_since(t0):           # window overlapped with our own voice
                emit("log", msg=f'[mic] ignored (overlapped my own voice): "{text}"', cls="l-sys")
                text = ""
        except Exception:
            text = ""
        finally:
            emit("rec", on=False, auto=True)
            if MIC["mode"] == "auto": MIC["mode"] = None
        if aborted or not SETTINGS.get("autolisten", True):
            continue
        if text:
            handle_voice_command(text)
        time.sleep(0.1)

# ---------------------------------------------------------------- agent loop
def api_error_ui(e, mode=None):
    s = str(e)
    # side-panel errors stay SILENT unless "speak errors" is switched on in settings
    if SETTINGS.get("speak_errors", False):
        _jl = lambda t: Thursday_line(t, mode=mode)
    else:
        _jl = lambda t: emit("msg", role="Thursday", mode=mode or CURRENT["mode"], text=t)
    emit("log", msg=f"API error: {s[:500]}", cls="l-err")
    emit("sfx", name="alert")
    if "429" in s:
        emit("alert", level="warn", text="429 — rate limited. Wait ~60 s and RUN again.")
        _jl("The API quota is exhausted, sir. Give me about a minute.")
    elif "401" in s or "403" in s or "api key" in s.lower():
        emit("alert", level="err", text="Key rejected (401/403). Check the key file.")
        _jl("My API key has been rejected, sir.")
    elif "404" in s or "decommission" in s.lower() or "no longer" in s.lower():
        emit("alert", level="err", text="That model was retired. Pick another in Settings.")
        _jl("That model has been retired, sir. Please choose another in settings.")
    else:
        emit("alert", level="err", text=f"API error: {s[:160]}")
        _jl("The API call failed, sir. Details are in the log.")

def agent_line(text):
    Thursday_line(text, mode="command")

def run_agent(goal):
    model = pick_model("model_agent", "agent")
    final_summary = ""
    dry   = bool(SETTINGS.get("dry", False))
    allow = bool(SETTINGS.get("allow_destructive", False))
    # steps: fixed cap, or 0 = "as many steps as the task needs"
    steps_cfg = int(SETTINGS.get("steps", 7))
    unlimited = steps_cfg <= 0
    hard_cap  = 200 if unlimited else steps_cfg       # safety cap so a confused model can't loop forever
    if not model:
        emit("alert", level="err", text="No AI provider configured")
        agent_line("I have no AI provider available, sir. Add a key in settings.")
        BUSY["flag"] = False; STOP["flag"] = False; emit("busy", on=False)
        threading.Timer(1.5, island_hide).start()
        return
    try:
        emit("status", text="RUNNING", color="#FF4D00")
        emit("log", msg=f"GOAL: {goal}", cls="l-ok")
        steps_label = f"unlimited (safety cap {hard_cap})" if unlimited else str(hard_cap)
        emit("log", msg=f"agent={model} cursor={pick_model('model_cursor', 'cursor')} "
                        f"cursor_ai={SETTINGS.get('cursor_ai')} steps={steps_label} dry={dry}", cls="l-sys")

        # ── STAGE 1 — clear the stage FIRST. Vision/planning only starts afterwards. ──
        hud_hide, apps_clear = (SETTINGS.get("minimize_on_run", True),
                                SETTINGS.get("minimize_all_on_run", True))
        if apps_clear:
            emit("log", msg="[window] sweeping the desktop before the first screenshot", cls="l-sys")
            window_stage_start()                     # snapshot + minimise every app + console
        if hud_hide:
            emit("log", msg="[window] minimising HUD during the task", cls="l-sys")
            window_minimize()
        if hud_hide or apps_clear:
            wait_desktop_clear(3.0)                  # poll until every touched window is iconic
            emit("log", msg="[window] desktop clear — vision/planning starting", cls="l-sys")
        # built-in line — uses the same selected voice engine as chat replies
        say_local("Task starting, sir.")
        # ── STAGE 2 — the FIRST screenshot / planning happens HERE, after the sweep ──
        contents = [{"role": "user", "parts": [
            {"text": f"GOAL: {goal}"},
            {"inline_data": {"mime_type": "image/jpeg", "data": shot()}}]}]

        for step in range(1, hard_cap + 1):
            if STOP["flag"]:
                emit("log", msg="STOPPED by user.", cls="l-err")
                emit("status", text="STOPPED", color="#e5c07b")
                emit("sfx", name="alert")
                agent_line("Standing down, sir."); return

            emit("step", n=step, total=hard_cap)
            emit("log", msg=f"--- step {step} ---", cls="l-sys")
            img_b64 = shot()
            emit("shot", b64=img_b64)
            try:
                content = ask_model(model, contents)
            except Exception as e:
                if not model.startswith("local:") and "local" in KEYS \
                        and not local_brain.has_internet():
                    ONLINE["internet"] = False
                    emit("status", text="NO INTERNET", color="#e5c07b")
                    model = pick_model("model_agent", "agent")
                    try:
                        content = ask_model(model, contents)
                    except Exception as local_error:
                        api_error_ui(local_error, "command"); return
                elif isinstance(e, RuntimeError):
                    api_error_ui(e, "command"); return
                else:
                    emit("alert", level="err", text=f"Unexpected error: {e}")
                    agent_line("I have hit an unexpected fault, sir."); return

            contents.append(content)
            calls, sig = [], None
            for p in content.get("parts", []):
                fc = p.get("function_call")
                if fc:
                    calls.append(fc)
                    sig = p.get("thoughtSignature") or p.get("thought_signature")
            note = " ".join(p.get("text", "") for p in content.get("parts", []) if p.get("text")).strip()
            if note:
                emit("Thursday", msg=note[:300])          # live "now doing" line
                if SETTINGS.get("narrate") and not voice.is_speaking(): say(note[:160])

            if not calls:
                emit("log", msg="NO ACTION IN RESPONSE:\n" +
                     json.dumps(LAST_RAW.get("json"), ensure_ascii=False)[:900], cls="l-err")
                emit("status", text="EMPTY RESPONSE", color="#e5c07b")
                agent_line("The model returned no action, sir. Rephrase and run again."); return

            fc = calls[0]; name = fc["name"]; fargs = dict(fc.get("args", {}))

            # ---- DeepSeek cursor refinement (off by default) -----------
            if (SETTINGS.get("cursor_ai", False)
                    and name in ("move_mouse", "click", "double_click", "right_click")):
                before = (fargs.get("x"), fargs.get("y"))
                refined = aim(name, fargs, img_b64)
                if (refined.get("x"), refined.get("y")) != before:
                    fargs = refined
                    emit("log", msg=f"[aim/deepseek] ({before[0]},{before[1]}) -> "
                                    f"({fargs.get('x')},{fargs.get('y')})", cls="l-sys")

            if name == "done":
                summary = fargs.get("summary", "")
                final_summary = summary
                emit("log", msg=f"FINISHED: {summary}", cls="l-ok")
                emit("status", text="DONE", color="#98c379")
                emit("sfx", name="done")
                remember("Thursday", f"[desktop task finished] {summary}")
                agent_line(f"Task complete, sir. {summary}"[:220]); return

            if flagged(name, fargs) and not allow:
                result = "SKIPPED (destructive — enable in Settings)"
                emit("sfx", name="alert")
                emit("log", msg=f"{name} -> {result}", cls="l-err")
            else:
                try:
                    result = str(execute(name, fargs, dry, True))
                    emit("log", msg=f"{name} -> {result}", cls="l-sys")
                    window_track_new()               # did the agent just open a window?
                except Exception as e:
                    result = f"action failed: {e}"
                    emit("log", msg=f"{name} -> {result}", cls="l-err")

            resp = {"function_response": {"name": name,
                    "response": {"outcome": "success", "result": result}}}
            if sig: resp["thoughtSignature"] = sig
            after_img = shot()
            contents.append({"role": "user", "parts": [
                resp, {"inline_data": {"mime_type": "image/jpeg", "data": after_img}}]})
            emit("shot", b64=after_img)
            time.sleep(1.0)

        if unlimited:
            emit("log", msg=f"Stopped — safety cap of {hard_cap} steps reached.", cls="l-err")
            emit("status", text="SAFETY CAP", color="#e5c07b")
            agent_line(f"I stopped at my safety limit of {hard_cap} steps, sir. "
                       "The task may be incomplete.")
        else:
            emit("log", msg=f"Stopped — hit the {hard_cap}-step cap.", cls="l-err")
            emit("status", text="CAP REACHED", color="#e5c07b")
            agent_line("I reached the step limit, sir. Raise it in settings and run again.")
    finally:
        # ── STAGE 3 — restore and let the task model choose the final window ──
        window_stage_end(model, goal, final_summary)
        BUSY["flag"] = False; STOP["flag"] = False
        emit("busy", on=False)

def idle_feed():
    while True:
        try:
            if SETTINGS.get("hud_visual", "animation") != "video":
                time.sleep(1.0)
                continue
            b64 = screen_feed_shot()
            if b64: emit("shot", b64=b64)
        except Exception: pass
        time.sleep(4.0)

def emergency_watchdog():
    import pyautogui as pg
    while True:
        try:
            if pg.position() == (0, 0) and BUSY["flag"]: STOP["flag"] = True
        except Exception: pass
        time.sleep(0.2)

# ---------------------------------------------------------------- chat handler
CHAT_PERSONA = ("You are Thursday, a witty, concise, slightly British AI assistant. "
                "Your replies are read aloud, so write plain spoken sentences: no markdown, no lists, "
                "no emojis, no web addresses. Answer in 1-5 short sentences unless detail is required. "
                "Address the user as 'king'. You can also operate the user's PC when given an order "
                "(open apps, click, type). If they seem to want that but asked as a question, say so in "
                "one sentence and suggest they phrase it as an order, for example 'open notepad'.")

def handle_chat(text):
    try:
        _handle_chat(text)
    except Exception as e:
        # chat faults are caught and displayed immediately (spoken only if speak_errors is on)
        emit("alert", level="err", text=f"Internal error: {str(e)[:160]}")
        emit("log", msg=f"[error] chat: {type(e).__name__}: {e}", cls="l-err")
        emit("status", text="ERROR", color="#e5735f")

def _handle_chat(text):
    if not HISTORY or HISTORY[-1] != ("user", text[:600]):
        remember("user", text)
    def reply_with(t):
        remember("Thursday", t); Thursday_line(t, mode="chat")
    local = local_brain.try_local(text)
    if local:
        _local_side_effects(local)
        reply_with(local["reply"]); return
    mid = pick_model("model_chat", "chat") or pick_model("model_agent", "agent")
    # A configured local model must remain usable when the internet is down.
    # The old guard ran before model selection and accidentally blocked Ollama.
    if ONLINE["internet"] is False and not (mid and mid.startswith("local:")) \
            and not local_brain.has_internet():
        Thursday_line("No internet connection, sir — I can only answer offline commands right now.", mode="chat")
        emit("status", text="NO INTERNET", color="#e5c07b"); return
    if not mid:
        Thursday_line("I would need an API key for that question, sir. "
                    "Add one in the settings screen.", mode="chat"); return
    emit("status", text="THINKING", color="#e5c07b")
    try:
        prov, model = mid.split(":", 1)
        reply_with(chat(prov, model, KEYS[prov], CHAT_PERSONA, history_prompt()))
        emit("status", text="READY", color="#2ed573")
    except Exception as e:
        if prov != "local" and "local" in KEYS and not local_brain.has_internet():
            ONLINE["internet"] = False
            emit("status", text="NO INTERNET", color="#e5c07b")
            local_mid = pick_model("model_chat", "chat") or pick_model("model_agent", "agent")
            try:
                local_provider, local_model = local_mid.split(":", 1)
                reply_with(chat(local_provider, local_model, KEYS[local_provider],
                                CHAT_PERSONA, history_prompt()))
            except Exception as local_error:
                api_error_ui(local_error, "chat")
        else:
            api_error_ui(e, "chat")
        emit("status", text="READY", color="#2ed573")

# ---------------------------------------------------------------- ONE entry point: chat or command?
_VOICE_FILLERS = {
    "uh", "um", "umm", "erm", "er", "ah", "hmm", "hm", "mm", "mmm",
    "mhm", "okay", "ok", "yeah", "yep", "yes", "right", "sure", "bye"
}
_VOICE_NOISE = {
    "background noise", "noise", "music", "inaudible", "unintelligible",
    "thanks for watching", "thank you for watching", "thank you", "thank u",
    "thanks", "thankyou", "you", "the", "i"
}
_VOICE_TARGETLESS_ACTIONS = {
    "open", "launch", "start", "run", "go", "click", "double click", "right click",
    "press", "type", "write", "search", "find", "send", "install", "download",
    "play", "show", "create", "make", "change", "edit", "set", "check"
}
_VOICE_SAFE_SINGLE_COMMANDS = {
    "stop", "cancel", "abort", "quit", "exit", "screenshot", "pause", "resume",
    "mute", "unmute", "minimize", "restore"
}

def _voice_text_is_meaningful(text):
    """Reject common microphone/ASR noise before it reaches chat or the agent."""
    raw = re.sub(r"\s+", " ", (text or "").strip()).lower()
    normalized = re.sub(r"[^a-z0-9%?' ]+", " ", raw)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if not normalized or not re.search(r"[a-z]", normalized):
        return False
    words = normalized.split()
    if normalized in _VOICE_NOISE or all(word in _VOICE_FILLERS for word in words):
        return False
    if len(words) == 1 and words[0] in _VOICE_TARGETLESS_ACTIONS:
        return False
    if len(words) > 1 and len(set(words)) == 1 and words[0] not in _VOICE_SAFE_SINGLE_COMMANDS:
        return False
    return True

def _llm_classify(text):
    """Small fast model breaks ties for ambiguous lines. None -> caller defaults to chat."""
    if not KEYS or ONLINE["internet"] is False: return None
    mid = "groq:llama-3.1-8b-instant" if "groq" in KEYS else pick_model("model_chat", "chat")
    if not mid: return None
    prov, model = mid.split(":", 1)
    return intent.parse_llm_verdict(chat(prov, model, KEYS[prov], intent.LLM_SYSTEM, text))

def process_input(text, source="typed", forced=None):
    """Typed or spoken input: every line comes through here.
    NOTHING dies silently — any fault is caught and shown in the HUD right away."""
    try:
        return _process_input(text, source, forced)
    except Exception as e:
        emit("alert", level="err", text=f"Internal error: {str(e)[:160]}")
        emit("log", msg=f"[error] {type(e).__name__}: {e}", cls="l-err")
        emit("status", text="ERROR", color="#e5735f")
        return False

def _process_input(text, source="typed", forced=None):
    text = (text or "").strip()
    if not text: return False
    if source == "voice" and not _voice_text_is_meaningful(text):
        emit("log", msg=f'[mic] ignored filler/noise: "{text[:100]}"', cls="l-sys")
        emit("status", text="READY", color="#2ed573")
        return False
    voice.stop_speaking()                        # a new instruction interrupts whatever I was saying
    v = intent.classify(text, llm=_llm_classify, forced=forced or SETTINGS.get("mode", "auto"))
    mode, clean = v["mode"], v["text"]
    if not clean:
        emit("alert", level="warn", text="Nothing after the prefix — say what you want me to do or discuss.")
        return False
    if source == "voice" and mode == intent.COMMAND:
        command_words = clean.lower().split()
        if (len(command_words) == 1
                and clean.lower() not in _VOICE_SAFE_SINGLE_COMMANDS):
            emit("log", msg=f'[mic] ignored vague command: "{clean}"', cls="l-sys")
            emit("status", text="READY", color="#2ed573")
            return False
    CURRENT["mode"] = mode
    emit("msg", role="user", mode=mode, text=clean, via=v["via"], reason=v["reason"], source=source)
    emit("log", msg=f"[intent] {mode.upper()} via {v['via']} — {v['reason']}", cls="l-sys")
    if mode == intent.COMMAND:
        remember("user", f"[command] {clean}")
        return start_agent_goal(clean)
    remember("user", clean)
    threading.Thread(target=handle_chat, args=(clean,), daemon=True).start()
    return True

# ---------------------------------------------------------------- shared goal entry
def start_agent_goal(goal):
    """Local brain first, then failsafes, then the AI agent thread."""
    local = local_brain.try_local(goal)
    if local:
        _local_side_effects(local)
        emit("log", msg=f"[local] {goal}", cls="l-ok")
        Thursday_line(local["reply"])
        emit("status", text="DONE", color="#98c379"); emit("sfx", name="done")
        return True
    if ONLINE["internet"] is False and "local" not in KEYS and not refresh_internet():
        Thursday_line("I cannot reach any AI backend — there is no internet connection, sir.")
        return False
    if not KEYS:
        Thursday_line("That task needs an AI key, sir. Add one in the settings screen.")
        return False
    if BUSY["flag"]:
        Thursday_line("I am already running a task, sir. Press STOP first.")
        return False
    BUSY["flag"] = True; STOP["flag"] = False
    island_show()
    emit("busy", on=True)
    threading.Thread(target=run_agent, args=(goal,), daemon=True).start()
    return True

# ---------------------------------------------------------------- API keys from settings.json
def _write_env_key(env_name, key):
    """Persist a key into the project-root .env (creates or replaces its line)."""
    try:
        p = os.path.join(HERE, ".env")
        lines = []
        if os.path.exists(p):
            lines = [l for l in open(p, encoding="utf-8").read().splitlines()
                     if l.strip() and not l.strip().upper().startswith(env_name + "=")]
        lines.append(f"{env_name}={key}")
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except Exception as e:
        emit("log", msg=f"[keys] could not write .env: {e}", cls="l-err")

def _apply_key_fallbacks():
    """Keys saved in settings.json fill in when .env has none — settings.json is the memory
    for ALL features, keys included."""
    for prov, d in PROVIDERS.items():
        if prov == "local":
            continue  # configure_local() enables this provider only when a model is set
        if prov not in KEYS and SETTINGS.get(f"{prov}_key"):
            KEYS[prov] = SETTINGS[f"{prov}_key"]

# ---------------------------------------------------------------- HTTP
CTYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
          ".js": "application/javascript; charset=utf-8"}

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass

    def _bytes(self, code, ctype, body):
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store"); self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._bytes(code, "application/json", json.dumps(obj).encode())

    def _file(self, name):
        p = os.path.join(UI_DIR, name)
        if not os.path.isfile(p):
            return self._bytes(404, "text/plain", f"missing ui/{name}".encode())
        self._bytes(200, CTYPES.get(os.path.splitext(name)[1], "application/octet-stream"),
                    open(p, "rb").read())

    def do_GET(self):
        parsed = urlparse(self.path); path = parsed.path
        # UI files are called Thursday.html / Thursday.css / Thursday.js (old names still served)
        if path == "/island": return self._file("island.html")
        if path == "/island.css": return self._file("island.css")
        if path == "/island.js": return self._file("island.js")
        if path in ("/", "/index.html", "/Thursday.html"): return self._file("Thursday.html")
        if path in ("/Thursday.css", "/style.css"): return self._file("Thursday.css")
        if path in ("/Thursday.js", "/app.js"):     return self._file("Thursday.js")
        if path == "/api/ping":
            if not HUD_SEEN["flag"]:
                HUD_SEEN["flag"] = True
                print("[server] HUD CONNECTED ✓")
                greet_once()
            return self._json({"ok": True, "models": ALL_MODELS, "voice": voice_engine_name(),
                               "voice_models": voice_model_choices(),
                               "providers": {p: (p in KEYS) for p in PROVIDERS},
                               "settings": SETTINGS, "internet": ONLINE["internet"],
                               "settings_path": SETTINGS_PATH, "user": os.environ.get("USERNAME", "user")})
        if path == "/api/voices":
            return self._json({"ok": True, "voices": voice.list_local_voices()})
        if path == "/api/library":
            return self._json(local_brain.library_snapshot())
        if path == "/api/poll":
            try: after = int(parse_qs(parsed.query).get("after", ["0"])[0])
            except ValueError: after = 0
            with EV_LOCK:
                if after <= 0:
                    tail = [dict(e) for e in EVENTS[-40:] if e["kind"] != "shot"]
                    last = EV_ID["n"]
                else:
                    tail = [dict(e) for e in EVENTS if e["id"] > after][:100]
                    last = tail[-1]["id"] if tail else after
            return self._json({"last": last, "events": tail})
        return self._bytes(404, "text/plain", b"not found")

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
        except Exception:
            return self._json({"ok": False, "error": "bad request body"}, 400)

        if path == "/api/run":     return self._api_run(data)
        if path == "/api/chat":    return self._api_chat(data)
        if path == "/api/say":     return self._api_say(data)
        if path == "/api/intent":
            m = data.get("mode")
            return self._json({"ok": True, **intent.preview(data.get("text", ""),
                               m if m in ("chat", "command") else SETTINGS.get("mode"))})
        if path == "/api/speak":                       # 🔊 replay button
            t = (data.get("text") or "").strip()
            voice.stop_speaking()
            if t: voice.say(t)
            return self._json({"ok": bool(t)})
        if path == "/api/speak/stop":
            voice.stop_speaking(); return self._json({"ok": True})
        if path == "/api/stop":
            STOP["flag"] = True
            voice.stop_speaking()
            emit("log", msg="STOP requested.", cls="l-err")
            return self._json({"ok": True})
        if path == "/api/greet":
            return self._json({"ok": True, "text": greet_once()})
        if path == "/api/tts":
            SETTINGS["tts"] = bool(data.get("on", True)); save_settings(SETTINGS)
            return self._json({"ok": True})
        # ── NEW ── window controls: pin on-top, minimise, focus the HUD
        if path == "/api/window/pin":
            apply_on_top(not SETTINGS.get("always_on_top", False))
            save_settings(SETTINGS)
            emit("log", msg=f"[window] always-on-top "
                            f"{'ON — pinned above everything' if SETTINGS['always_on_top'] else 'OFF — alt-tab freely'}",
                 cls="l-sys")
            return self._json({"ok": True, "settings": SETTINGS})
        if path == "/api/window/min":
            window_minimize(); return self._json({"ok": True})
        if path == "/api/window/focus":
            window_restore(); return self._json({"ok": True})
        if path == "/api/settings":
            if any(k in data for k in ("local_base_url", "local_model", "local_api_key")):
                configure_local(data.get("local_base_url", SETTINGS.get("local_base_url")),
                                data.get("local_model", SETTINGS.get("local_model")),
                                data.get("local_api_key", SETTINGS.get("local_api_key", "local")))
            new = {k: data[k] for k in DEFAULT_SETTINGS if k in data}
            if "theme" in new and new["theme"] not in THEMES:
                new["theme"] = DEFAULT_SETTINGS["theme"]
            if "steps" in new:                                 # accept 0 = unlimited
                try: new["steps"] = int(new["steps"])
                except Exception: del new["steps"]
            for k in _MODEL_KEYS:                              # refuse models that no longer exist
                if k in new and new[k] not in ALL_MODELS:
                    emit("log", msg=f"[settings] ignored unknown model {new[k]!r} for {k}", cls="l-err")
                    del new[k]
            if "voice_model" in new:
                # Validate against supported IDs, not only providers with a
                # currently loaded key. A missing key should produce the
                # voice task-panel error while preserving the user's choice.
                if new["voice_model"] not in SUPPORTED_STT_MODELS:
                    emit("log", msg=f"[settings] ignored unsupported speech model {new['voice_model']!r}", cls="l-err")
                    new["voice_model"] = "local:windows"
            SETTINGS.update(new)
            if "always_on_top" in new: apply_on_top(SETTINGS["always_on_top"])
            if "tts_voice_local" in new: voice.set_local_voice(SETTINGS.get("tts_voice_local", ""))
            if "voice_model" in new: voice.set_stt_model(SETTINGS.get("voice_model", "local:windows"))
            if "show_island_when_minimized" in new:
                if SETTINGS["show_island_when_minimized"] and (BUSY["flag"] or ISLAND_STATE["last_minimized"]):
                    island_show()
                else:
                    island_hide()
            _TTS.update(fails=0, off_until=0.0, warned=False)     # retry the API voice after a settings change
            local_brain.set_profile(SETTINGS)                    # user info -> e-mail brain
            save_settings(SETTINGS)
            emit("log", msg=f"settings saved: {SETTINGS}", cls="l-sys")
            return self._json({"ok": True, "settings": SETTINGS, "models": ALL_MODELS,
                               "voice_models": voice_model_choices(),
                               "providers": {p: (p in KEYS) for p in PROVIDERS}})
        if path == "/api/local/test":
            # Use Ollama's native model list; some Windows builds do not answer
            # the optional OpenAI-compatible /v1/models route reliably.
            base = str(SETTINGS.get("local_base_url", "")).rstrip("/")
            model = str(SETTINGS.get("local_model", "")).strip()
            if not base or not model:
                return self._json({"ok": False, "error": "Enter a local endpoint and model first."}, 400)
            try:
                if "11434" in base:
                    r = requests.get(base.split("/v1", 1)[0] + "/api/tags", timeout=8)
                else:
                    r = requests.get(base + "/models", timeout=8)
                if r.status_code != 200:
                    return self._json({"ok": False, "error": f"Local server returned HTTP {r.status_code}: {r.text[:180]}"}, 502)
                payload = r.json()
                names = ({str(x.get("name", "")) for x in payload.get("models", [])}
                         if "11434" in base else
                         {str(x.get("id", "")) for x in payload.get("data", [])})
                if names and model not in names:
                    return self._json({"ok": False, "error": f"Connected, but model '{model}' was not listed. Available: {', '.join(sorted(names))}"}, 400)
                return self._json({"ok": True, "model": model, "message": f"Connected to the local server. Using {model}."})
            except requests.RequestException as e:
                return self._json({"ok": False, "error": f"Could not reach {base}: {e}"}, 502)
            except (ValueError, KeyError) as e:
                return self._json({"ok": False, "error": f"Local server returned an unexpected response: {e}"}, 502)
        if path == "/api/mic/start":
            r = mic_start()
            return self._json({"ok": r == "ok", "error": None if r == "ok" else r})
        if path == "/api/mic/stop":
            mic_stop(); return self._json({"ok": True})
        if path == "/api/mic/auto":
            on = bool(data.get("on", True))
            SETTINGS["autolisten"] = on
            if not on:
                AUTO["abort"] = True
                voice.interrupt_listening()
                emit("status", text="MIC OFF", color="#78a8b3")
                emit("rec", on=False, auto=True)
            else:
                emit("status", text="LISTENING — speak naturally", color="#98c379")
            save_settings(SETTINGS)
            return self._json({"ok": True, "settings": SETTINGS})
        if path == "/api/browser":
            webbrowser.open(f"http://127.0.0.1:{self.server.server_address[1]}/")
            return self._json({"ok": True})
        if path == "/api/keys":
            # API key pasted in Settings (e.g. Groq) — remembered in settings.json AND .env
            prov = str(data.get("provider", "groq")).lower()
            key = str(data.get("key", "")).strip()
            if prov not in PROVIDERS:
                return self._json({"ok": False, "error": "unknown provider"}, 400)
            SETTINGS[f"{prov}_key"] = key
            if key:
                _write_env_key(PROVIDERS[prov]["env"], key)
            save_settings(SETTINGS)
            load_keys()
            _apply_key_fallbacks()
            GREETED["text"] = None                  # next ping re-reports the new key state
            emit("log", msg=f"[keys] {prov} key {'saved' if key else 'cleared'} — "
                            f"providers online: {list(KEYS) or 'none'}", cls="l-sys")
            return self._json({"ok": True, "providers": {p: (p in KEYS) for p in PROVIDERS},
                               "voice_models": voice_model_choices()})
        if path == "/api/library/scan":
            threading.Thread(target=local_brain.scan_library, daemon=True).start()
            return self._json({"ok": True})
        if path == "/api/library/open":
            r = local_brain.open_anything(str(data.get("name", "")))
            if r: Thursday_line(r)
            return self._json({"ok": bool(r), "reply": r or "I could not find that, sir."})
        return self._json({"ok": False, "error": "unknown endpoint"}, 404)

    def _api_say(self, d):
        text = (d.get("text") or "").strip()
        if not text: return self._json({"ok": False, "error": "empty"})
        mode = d.get("mode") if d.get("mode") in ("auto", "chat", "command") else None
        threading.Thread(target=process_input, args=(text, d.get("source", "typed"), mode),
                         daemon=True).start()            # classification may call the LLM -> off the request thread
        return self._json({"ok": True})

    # legacy endpoints, kept so old clients still work
    def _api_run(self, d):
        goal = (d.get("goal") or "").strip()
        if not goal: return self._json({"ok": False, "error": "no goal given"})
        ok = process_input(goal, "typed", "command")
        return self._json({"ok": True} if ok else
                          {"ok": False, "error": "could not start (busy / no keys / offline)"})

    def _api_chat(self, d):
        text = (d.get("text") or "").strip()
        if not text: return self._json({"ok": False, "error": "empty"})
        threading.Thread(target=process_input, args=(text, "typed", "chat"), daemon=True).start()
        return self._json({"ok": True})

# ---------------------------------------------------------------- main
def bind_server(preferred):
    port = preferred
    for _ in range(20):
        try:
            return http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler), port
        except OSError:
            print(f"[server] port {port} busy — trying {port + 1}"); port += 1
    sys.exit("[server] no free port found")

def minimize_console():
    if os.name != "nt": return
    try:
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd: ctypes.windll.user32.ShowWindow(hwnd, 6)
    except Exception: pass

def main():
    global PORT
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8756)
    ap.add_argument("--browser", action="store_true")
    args = ap.parse_args()

    load_keys()
    configure_local(SETTINGS.get("local_base_url"), SETTINGS.get("local_model"),
                    SETTINGS.get("local_api_key", "local"))
    _apply_key_fallbacks()          # keys remembered in settings.json (e.g. Groq pasted in Settings)
    print(f"[Thursday] providers: {list(KEYS) or 'NONE — local commands only'}")
    print(f"[Thursday] chat   -> {pick_model('model_chat', 'chat')}")
    print(f"[Thursday] agent  -> {pick_model('model_agent', 'agent')}")
    print(f"[Thursday] cursor -> {pick_model('model_cursor', 'cursor')} "
          f"({'ON' if SETTINGS.get('cursor_ai') else 'off'})")
    print(f"[Thursday] voice  -> {voice_engine_name()} "
          f"(local voice: {SETTINGS.get('tts_voice_local') or 'system default'})")
    print(f"[Thursday] always-on mic: {'ON' if SETTINGS.get('autolisten') else 'off'} (no wake word required)")
    print(f"[Thursday] stage: {SETTINGS.get('hud_visual', 'animation')} · "
          f"theme: {SETTINGS.get('theme')} · boot sound: "
          f"{'ON' if SETTINGS.get('boot_sound') else 'off'}")
    print(f"[Thursday] tasks: clear desktop = "
          f"{'ON' if SETTINGS.get('minimize_all_on_run', True) else 'off'} · "
          f"restore original sizes = "
          f"{'ON' if SETTINGS.get('restore_windows_after', True) else 'off'} · "
          f"focus opened window = "
          f"{'ON' if SETTINGS.get('focus_opened_window', True) else 'off'}")
    print(f"[Thursday] HUD pinned on top: "
          f"{'ON' if SETTINGS.get('always_on_top', False) else 'off (toggle with 📌 PIN)'}")
    print(f"[Thursday] steps cap: {SETTINGS.get('steps')} "
          f"(0 = unlimited — runs until done, safety cap 200)")
    print(f"[Thursday] memory: {SETTINGS_PATH}")
    print("[Thursday] EMERGENCY STOP: mouse to TOP-LEFT corner, or the STOP button.")

    httpd, PORT = bind_server(args.port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    threading.Thread(target=idle_feed, daemon=True).start()
    threading.Thread(target=emergency_watchdog, daemon=True).start()
    threading.Thread(target=autolisten_loop, daemon=True).start()
    threading.Thread(target=window_state_loop, daemon=True).start()
    threading.Thread(target=net_watchdog, daemon=True).start()
    if SETTINGS.get("scan_on_start", True):
        # Thursday indexes every app + file on the device the moment it opens
        threading.Thread(target=local_brain.scan_library, daemon=True).start()
    print(f"[server] listening on http://127.0.0.1:{PORT}/  (backend is LIVE)")

    if SETTINGS.get("windows_on_open", True):
        minimize_console()
    url = f"http://127.0.0.1:{PORT}/"
    if args.browser:
        webbrowser.open(url)
        try:
            while True: time.sleep(3600)
        except KeyboardInterrupt: pass
        return
    try:
        import webview
    except ImportError:
        sys.exit("[Thursday] pywebview REQUIRED:  pip install pywebview")
    try:
        win = webview.create_window("THURSDAY", url, width=1280, height=820,
                                    min_size=(980, 620),
                                    on_top=bool(SETTINGS.get("always_on_top", False)),
                                    background_color="#04080f", confirm_close=False)
        WIN["win"] = win                      # so run_agent / PIN can minimize/restore/pin it
        ISLAND["win"] = webview.create_window(
            "THURSDAY TASK", f"http://127.0.0.1:{PORT}/island",
            width=430, height=104, x=max(0, int((W - 430) / 2)), y=12,
            on_top=True, frameless=True, resizable=False, hidden=True,
            background_color="#050d12")

        def _on_hud_closed():
            STOP["flag"] = True
            voice.shutdown()
            island = ISLAND["win"]
            if island:
                try: island.destroy()
                except Exception: pass

        win.events.closed += _on_hud_closed
        webview.start()
    except Exception as e:
        print(f"[Thursday] app window failed: {e}\nInstall WebView2 Runtime, or use --browser.")
        sys.exit(1)
    finally:
        # Closing the HUD must also cut off any queued or currently playing speech.
        STOP["flag"] = True
        voice.shutdown()
        island_hide()
        try: httpd.shutdown()
        except Exception: pass
    sys.exit(0)

if __name__ =="__main__":
    main()
