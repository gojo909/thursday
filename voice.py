"""
voice.py — THURSDAY local voice stack. NO API keys.

  SPEECH  : API voice (registered by server.py, e.g. OpenAI TTS)
            -> pyttsx3 (Windows SAPI5) -> PowerShell SAPI fallback
  CHIMES  : winsound (built into Windows)
  STT     : 1) Windows WinRT speech recognition (winsdk)  — only if installed (Py <= 3.12)
            2) sounddevice recording -> SpeechRecognition -> pocketsphinx (strictly offline)
               A hosted AI model (Groq / DeepSeek / OpenAI) can be selected in Settings instead.

All optional imports are done DYNAMICALLY (importlib) so static analyzers
never complain and a missing package degrades gracefully instead of crashing.

Install for best results:   pip install pyttsx3 SpeechRecognition
Optional (offline STT):     pip install pocketsphinx
"""
import os
import io
import time
import wave
import base64
import queue
import importlib
import tempfile
import threading
import subprocess
import re

IS_WIN = os.name == "nt"
USER = os.environ.get("USERNAME", "sir")

def _try_import(name):
    """Import an optional module, or return None. Never raises, never warns."""
    try:
        return importlib.import_module(name)
    except Exception:
        return None

# ================================================================ CHIMES
CHIMES = {
    "boot":    [(392, 140), (523, 140), (659, 180)],
    "welcome": [(523, 110), (659, 110), (784, 220)],
    "start":   [(440, 100), (587, 150)],
    "done":    [(523, 110), (659, 110), (784, 130), (1047, 240)],
    "alert":   [(320, 160), (0, 60), (320, 160)],
    "listen":  [(660, 90)],
    "heard":   [(880, 90)],
}

def _beep_seq(notes):
    winsound = _try_import("winsound")
    if winsound is None:
        return
    for f, ms in notes:
        if f > 0:
            winsound.Beep(int(f), int(ms))
        else:
            time.sleep(ms / 1000)

def chime(name):
    # Chimes are intentionally disabled.  In always-on mode the listener
    # opens capture windows repeatedly, and system beeps are distracting and
    # can sound like an accidental click.  The HUD already shows every state.
    return

def _safe(fn, *a):
    try:
        fn(*a)
    except Exception:
        pass

# ================================================================ TTS (local)
_tts_q = queue.Queue()

def _sapi_powershell(text):
    b64 = base64.b64encode(text.encode("utf-8")).decode()
    ps = ("Add-Type -AssemblyName System.Speech;"
          "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
          "$s.Rate = 1; $s.Volume = 100;"
          f"$t = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64}'));"
          "$s.Speak($t);")
    flags = subprocess.CREATE_NO_WINDOW if IS_WIN else 0
    proc = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                             "-Command", ps], creationflags=flags,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with _ACTIVE_LOCK: _ACTIVE["process"] = proc
    try:
        proc.wait(timeout=120)
    finally:
        with _ACTIVE_LOCK:
            if _ACTIVE["process"] is proc: _ACTIVE["process"] = None

# ---- speaking state, so the UI can glow and the mic can ignore our own voice ----
_S = {"speaking": False, "cancel": False, "shutdown": False,
      "last_start": 0.0, "last_end": 0.0, "engine": ""}
_HOOKS = {"start": None, "end": None}
_API = {"fn": None}
_ACTIVE = {"engine": None, "process": None}
_ACTIVE_LOCK = threading.RLock()
_TRANSCRIBER = {"fn": None, "model": "local:windows"}

# ---- local Windows voice selection (Settings › Voice; wired up by server.py) ----
LOCAL_VOICE = {"id": "", "name": ""}
MIC_CFG = {"device": None}

def set_mic_device(value):
    """Select the microphone input by device index. Empty = system default."""
    try:
        MIC_CFG["device"] = int(value) if str(value).strip() not in ("", "None") else None
    except (TypeError, ValueError):
        MIC_CFG["device"] = None

def list_microphones():
    """Input-capable devices: [{"id": index, "name": ...}]."""
    sd = _try_import("sounddevice")
    if sd is None:
        return []
    try:
        return [{"id": i, "name": str(d.get("name", f"Input {i}"))}
                for i, d in enumerate(sd.query_devices())
                if int(d.get("max_input_channels", 0)) > 0]
    except Exception:
        return []

def set_local_voice(vid="", vname=""):
    """Choose the Windows SAPI voice used by the local engine. Empty = system default."""
    LOCAL_VOICE["id"], LOCAL_VOICE["name"] = str(vid or ""), str(vname or "")

def list_local_voices():
    """Installed Windows voices: [{"id":..., "name":...}] — pyttsx3 first, PowerShell fallback."""
    pyttsx3 = _try_import("pyttsx3")
    if pyttsx3 is not None:
        try:
            eng = pyttsx3.init()
            vs = [{"id": v.id, "name": v.name} for v in (eng.getProperty("voices") or [])]
            _safe(eng.stop)
            if vs:
                return vs
        except Exception:
            pass
    if IS_WIN:
        try:
            ps = ("Add-Type -AssemblyName System.Speech;"
                  "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                  "$s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }")
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                                 capture_output=True, text=True, timeout=30,
                                 creationflags=subprocess.CREATE_NO_WINDOW).stdout
            return [{"id": n.strip(), "name": n.strip()} for n in out.splitlines() if n.strip()]
        except Exception:
            pass
    return []

def _apply_local_voice(eng):
    """Point a pyttsx3 engine at the configured Windows voice. Returns True when matched."""
    try:
        voices = eng.getProperty("voices") or []
        want_id, want_name = LOCAL_VOICE["id"], LOCAL_VOICE["name"].lower()
        for v in voices:
            if want_id and (getattr(v, "id", "") == want_id
                            or getattr(v, "name", "") == want_id):
                eng.setProperty("voice", v.id); return True
        for v in voices:
            if want_name and want_name in getattr(v, "name", "").lower():
                eng.setProperty("voice", v.id); return True
    except Exception:
        pass
    return False

def set_api_tts(fn):
    """Register an API voice. fn(text) -> WAV bytes, or None to fall back to the local voice."""
    _API["fn"] = fn

def set_transcriber(fn):
    """Register an optional AI speech-to-text callback."""
    _TRANSCRIBER["fn"] = fn if callable(fn) else None

def set_stt_model(model):
    _TRANSCRIBER["model"] = str(model or "local:windows")

def stt_model():
    return _TRANSCRIBER["model"]

def local_engine_ready():
    """Can 'local' speech recognition actually run offline right now?"""
    if IS_WIN and _winsdk_ok():
        return True, "windows"
    if _try_import("pocketsphinx") is not None and _try_import("speech_recognition") is not None:
        return True, "pocketsphinx"
    return False, ("Local recognition needs the offline pocketsphinx engine. Install it "
                   "(pip install pocketsphinx) or pick a hosted speech-to-text model "
                   "in Settings → Voice.")

def last_stt_error():
    """Return the last capture/transcription error, if any."""
    return str(_L.get("stt_error") or "")

def interrupt_listening():
    """Request an active recorder to stop without waiting for its transcript."""
    _L["stop"] = True

def set_hooks(on_start=None, on_end=None):
    _HOOKS["start"], _HOOKS["end"] = on_start, on_end

def _fire(name):
    fn = _HOOKS.get(name)
    if fn:
        _safe(fn)

def is_speaking():
    """True while speaking, while lines are queued, and for a moment after (room echo)."""
    return _S["speaking"] or not _tts_q.empty() or (time.time() - _S["last_end"] < 0.6)

def spoke_since(t):
    """True if any speech was playing, or finished, after time t (used to drop echoed mic text)."""
    return _S["speaking"] or _S["last_end"] >= t

def last_engine():
    return _S["engine"]

def pcm_to_wav(pcm, rate=24000):
    """Wrap raw 16-bit mono PCM (what the API's 'pcm' format returns) in a valid WAV header."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()

def _clean_for_speech(t):
    """Strip things that sound awful when read aloud (markdown, URLs, code blocks)."""
    t = str(t or "")
    t = re.sub(r"```.*?```", " code omitted. ", t, flags=re.S)
    t = re.sub(r"https?://\S+", " link ", t)
    t = re.sub(r"[*_`#>]+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 1200:
        t = t[:1200].rsplit(". ", 1)[0].rstrip(".") + "."
    return t

def stop_speaking():
    """Drop queued lines and cut off the one playing (barge-in)."""
    _S["cancel"] = True
    try:
        while True:
            _tts_q.get_nowait()
    except queue.Empty:
        pass
    winsound = _try_import("winsound")
    if winsound is not None:
        try:
            _safe(winsound.PlaySound, None, winsound.SND_PURGE)
        except Exception:
            pass
    with _ACTIVE_LOCK:
        eng, proc = _ACTIVE["engine"], _ACTIVE["process"]
    if eng is not None:
        _safe(eng.stop)
    if proc is not None:
        try: proc.terminate()
        except Exception: pass

def shutdown():
    """Stop all speech immediately and prevent late worker messages on exit."""
    _S["shutdown"] = True
    stop_speaking()
    try: _L["stop"] = True
    except Exception: pass

def _play_wav(wav):
    """Play WAV bytes. Async file playback + a cancel check, so barge-in works. True on success."""
    winsound = _try_import("winsound")
    if winsound is None or not wav:
        return False
    try:
        with wave.open(io.BytesIO(wav), "rb") as w:
            secs = w.getnframes() / float(w.getframerate() or 24000)
        path = os.path.join(tempfile.gettempdir(), "Thursday_tts.wav")
        with open(path, "wb") as f:
            f.write(wav)
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        t_end = time.time() + secs + 0.25
        while time.time() < t_end and not _S["cancel"]:
            time.sleep(0.05)
        if _S["cancel"]:
            _safe(winsound.PlaySound, None, winsound.SND_PURGE)
        return True
    except Exception as e:
        print(f"[tts] playback failed: {e}")
        return False

def _speak_local(text):
    pyttsx3 = _try_import("pyttsx3")
    if pyttsx3 is not None:
        eng = None
        try:
            eng = pyttsx3.init()
            with _ACTIVE_LOCK: _ACTIVE["engine"] = eng
            _apply_local_voice(eng)                 # honour the voice chosen in Settings
            eng.setProperty("rate", 180)
            eng.setProperty("volume", 1.0)
            eng.say(text)
            eng.runAndWait()
            _safe(eng.stop)
            return True
        except Exception:
            pass
        finally:
            if eng is not None:
                _safe(eng.stop)
                with _ACTIVE_LOCK:
                    if _ACTIVE["engine"] is eng: _ACTIVE["engine"] = None
    if IS_WIN:
        _safe(_sapi_powershell, text)
        return True
    return False

def _speak_one(text, force_local=False):
    fn = _API["fn"]
    if fn and not force_local:                        # tier 1: selected API voice
        wav = None
        try:
            wav = fn(text)
        except Exception as e:
            print(f"[tts] API voice error: {e}")
        if wav and not _S["cancel"] and _play_wav(wav):
            _S["engine"] = "api"
            return
        if _S["cancel"]:
            return
    _S["engine"] = "local"                            # tier 2/3: pyttsx3 -> PowerShell SAPI
    _speak_local(text)

def _speaker():
    while True:
        item = _tts_q.get()
        text, force_local = item if isinstance(item, tuple) else (item, False)
        text = _clean_for_speech(text)
        if not text:
            continue
        if _S["shutdown"]: continue
        _S["cancel"] = False
        _S["speaking"] = True
        _S["last_start"] = time.time()
        _fire("start")
        try:
            _speak_one(text, force_local)
        except Exception as e:
            print(f"[tts] {e}")
        finally:
            _S["speaking"] = False
            _S["last_end"] = time.time()
            if _tts_q.empty():
                _fire("end")

threading.Thread(target=_speaker, daemon=True).start()

def say(text, force_local=False):
    """Queue a line. force_local=True speaks it with the local WINDOWS voice
    (used for built-in lines like the greeting and "Task starting")."""
    if text and not _S["shutdown"]:
        _tts_q.put((str(text).strip(), bool(force_local)))

def announce(chime_name, text):
    chime(chime_name)
    say(text)

# ================================================================ STT
_L = {"mode": None, "stop": False, "done": False,
      "text": "", "err": None, "stt_error": "", "frames": []}

def is_listening():
    return _L["mode"] is not None

# ---------- backend 1: Windows WinRT speech recognition (winsdk) ----------
def _winsdk_ok():
    return _try_import("winsdk.windows.media.speechrecognition") is not None

def _start_winsdk():
    import asyncio
    winrt = _try_import("winsdk.windows.media.speechrecognition")
    if winrt is None:
        _L["err"] = "winsdk not available"
        _L["done"] = True
        return
    SpeechRecognizer = winrt.SpeechRecognizer
    _L.update({"text": "", "err": None, "done": False, "stop": False})

    async def run():
        try:
            rec = SpeechRecognizer()
            session = rec.continuous_recognition_session
            def on_result(sender, args):
                try:
                    if args.result and args.result.text:
                        _L["text"] = (_L["text"] + " " + args.result.text).strip()
                except Exception:
                    pass
            session.result_generated += on_result
            await session.start_async()
            while not _L["stop"]:
                await asyncio.sleep(0.1)
            await session.stop_async()
        except Exception as e:
            _L["err"] = e
        finally:
            _L["done"] = True

    threading.Thread(target=lambda: asyncio.run(run()), daemon=True).start()

# ---------- backend 2: sounddevice record -> transcribe ----------
def _start_recorder():
    sd = _try_import("sounddevice")
    if sd is None:
        _L["err"] = "sounddevice not installed"
        _L["done"] = True
        return
    _L.update({"frames": [], "err": None})

    def cb(indata, frames, t, status):
        if not _L["stop"]:
            _L["frames"].append(indata.copy())

    def run():
        try:
            with sd.InputStream(samplerate=16000, channels=1, dtype="int16",
                                device=MIC_CFG["device"], callback=cb):
                while not _L["stop"]:
                    time.sleep(0.08)
        except Exception as e:
            _L["err"] = e
        finally:
            _L["done"] = True

    threading.Thread(target=run, daemon=True).start()

def _transcribe_frames(frames) -> str:
    _L["stt_error"] = ""
    if not frames:
        return ""
    np = _try_import("numpy")
    if np is None:
        print("[stt] numpy missing — run: pip install numpy")
        return ""
    pcm = np.concatenate(frames, axis=0).reshape(-1)
    if len(pcm) / 16000 < 0.4:
        return ""

    # Do not send silence or low-level room noise to a recognizer. Hosted and
    # offline STT engines often hallucinate short phrases such as "thank you"
    # when given an empty multi-second recording.
    values = pcm.astype(np.float32)
    rms = float(np.sqrt(np.mean(values * values))) if len(values) else 0.0
    p95 = float(np.percentile(np.abs(values), 95)) if len(values) else 0.0
    if rms < 120.0 and p95 < 350.0:
        print("[stt] ignored quiet microphone window")
        return ""

    # Reject isolated clicks/pops as well as steady background noise. Speech
    # normally occupies several 20 ms frames; a single transient does not.
    frame_len = 320  # 20 ms at 16 kHz
    frame_count = len(values) // frame_len
    if frame_count:
        trimmed = values[:frame_count * frame_len].reshape(frame_count, frame_len)
        frame_rms = np.sqrt(np.mean(trimmed * trimmed, axis=1))
        noise_floor = float(np.percentile(frame_rms, 20))
        active_threshold = max(180.0, noise_floor * 2.5)
        active = int(np.count_nonzero(frame_rms > active_threshold))
        if active < max(3, int(frame_count * 0.01)):
            print("[stt] ignored non-speech microphone window")
            return ""

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(pcm.tobytes())
    wav_bytes = buf.getvalue()
    transcriber = _TRANSCRIBER["fn"]
    model = _TRANSCRIBER["model"]
    if model.startswith(("groq:", "openai:", "deepseek:")):
        # Never fall back to a second recognizer after hosted-STT failure:
        # that fallback is a common source of confident silence hallucinations.
        if not transcriber:
            _L["stt_error"] = "Selected hosted speech provider is not configured"
            print("[stt] hosted transcription is not configured")
            return ""
        try:
            return (transcriber(wav_bytes, model) or "").strip()
        except Exception as e:
            _L["stt_error"] = str(e)
            print(f"[stt] AI transcription failed: {e}")
            return ""
    sr = _try_import("speech_recognition")
    if sr is None:
        _L["stt_error"] = "SpeechRecognition is not installed"
        print("[stt] SpeechRecognition missing — run: pip install SpeechRecognition")
        return ""
    try:
        r = sr.Recognizer()
        src = sr.AudioFile(io.BytesIO(wav_bytes))     # no temp file needed
        with src as audio:
            r.energy_threshold = 200
            r.dynamic_energy_threshold = True
            audio = r.record(audio)
        # Local mode stays strictly offline: pocketsphinx only.  Never fall
        # back to Google Web Speech silently - that would upload microphone
        # audio to a cloud service the user did not choose.
        if _try_import("pocketsphinx") is None:
            _L["stt_error"] = ("Local recognition needs the offline pocketsphinx engine. "
                               "Install it (pip install pocketsphinx) or pick a hosted "
                               "speech-to-text model in Settings → Voice.")
            print("[stt] pocketsphinx missing - refusing to fall back to an online recognizer")
            return ""
        return r.recognize_sphinx(audio).strip()
    except Exception as e:
        _L["stt_error"] = f"local speech recognition failed: {e}"
        print(f"[stt] {e}")
    return ""

# ---------- public STT API ----------
def start_listening():
    """Begin capturing speech. Returns (ok: bool, reason: str)."""
    if _L["mode"]:
        return False, "already listening"
    # Always-on listening opens a short capture window repeatedly.  A chime
    # here becomes an intrusive beep every few seconds, so microphone state
    # is communicated by the HUD instead of playing a system sound.

    # backend 1: WinRT (only exists on Py <= 3.12 with winsdk installed)
    # AI transcription needs the raw PCM frames collected by sounddevice.
    # WinRT returns its own Windows transcript, so bypass it when an AI STT
    # model is selected.
    hosted = _TRANSCRIBER["model"].startswith(("groq:", "openai:", "deepseek:"))
    if IS_WIN and _winsdk_ok() and not hosted:
        try:
            _start_winsdk()
            if not _L["err"]:
                _L["mode"] = "winsdk"
                return True, "windows"
            print("[stt] winsdk failed:", _L["err"])
        except Exception as e:
            print("[stt] winsdk failed:", e)

    # backend 2: sounddevice + SpeechRecognition
    if _try_import("sounddevice") is None:
        return False, ("no speech backend — run:  "
                       "pip install sounddevice SpeechRecognition")
    if (not _TRANSCRIBER["model"].startswith("groq:")
            and not _TRANSCRIBER["model"].startswith(("openai:", "deepseek:"))
            and _try_import("speech_recognition") is None):
        return False, ("transcriber missing — run:  "
                       "pip install SpeechRecognition")
    _start_recorder()
    for _ in range(10):                     # give the stream a moment without a long startup pause
        if _L["done"] or _L["err"]:
            break
        time.sleep(0.05)
    if _L["err"]:
        reason = str(_L["err"])
        _L["stt_error"] = f"microphone could not start: {reason}"
        _L.update({"mode": None, "err": None})
        return False, f"microphone could not start: {reason}"
    _L["mode"] = "sd"
    return True, "recorder"

def stop_listening() -> str:
    """Stop capturing and return the transcript (blocks up to ~5 s)."""
    if not _L["mode"]:
        return ""
    _L["stop"] = True
    mode = _L["mode"]
    text = ""
    if mode == "winsdk":
        for _ in range(50):
            if _L["done"] or _L["err"]:
                break
            time.sleep(0.1)
        text = (_L["text"] or "").strip()
        if _L["err"]:
            print("[stt] winsdk error:", _L["err"])
    else:
        for _ in range(50):                 # wait for the stream thread to finish
            if _L["done"]:
                break
            time.sleep(0.1)
        if _L["err"]:
            _L["stt_error"] = f"microphone recorder error: {_L['err']}"
            print("[stt] recorder error:", _L["err"])
        else:
            time.sleep(0.05)                # grab the tail of the audio promptly
            text = _transcribe_frames(_L.get("frames", []))
    _L.update({"mode": None, "stop": False, "done": False,
               "text": "", "frames": [], "err": None})
    # Do not beep when speech is recognized either; this is especially noisy
    # with the always-on listener and can be mistaken for a new input prompt.
    return text

# quick self-test:  python voice.py
if __name__ == "__main__":
    print("backend availability:")
    print("  winsdk (WinRT)          :", "YES" if _winsdk_ok() else "no")
    print("  sounddevice             :", "YES" if _try_import("sounddevice") else "no  -> pip install sounddevice")
    print("  SpeechRecognition       :", "YES" if _try_import("speech_recognition") else "no  -> pip install SpeechRecognition")
    print("  pocketsphinx (offline)  :", "YES" if _try_import("pocketsphinx") else "no  -> pip install pocketsphinx (optional)")

    chime("boot");    time.sleep(0.8)
    announce("welcome", f"Welcome back, {USER}. THURSDAY is online.")
    time.sleep(3)
    print("\nSay something, then press Enter to stop...")
    ok, why = start_listening()
    print("listening:", ok, "| backend:", why)
    input()
    print("YOU SAID:", stop_listening())
