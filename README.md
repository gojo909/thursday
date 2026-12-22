# THURSDAY 

THURSDAY is a Windows desktop AI assistant with voice input, chat, local commands, a screenshot-based desktop agent, a themed HUD, and a Dynamic Island task indicator.

## Features

### Conversation and command routing

- One chat box for questions, conversation, and desktop commands.
- Automatic CHAT vs COMMAND classification with offline rules first and an optional small-model tie-break.
- Explicit prefixes: `chat: ...`, `ask: ...`, `do: ...`, `cmd: ...`.
- The selected command/chat mode can be forced from the composer.
- Chat messages have copy buttons.
- Voice input does not require a wake word. Speak naturally when listening is enabled.
- Empty audio, common filler sounds, ASR noise phrases, and vague one-word actions are ignored before they can start a task.

### Voice

- Always-on listening is enabled by default for new installations.
- The main `LISTEN / OFF` button changes the microphone state immediately.
- The Dynamic Island has its own immediate `MIC ON / MIC OFF` control.
- Voice recognition can use local Windows recognition or an AI speech-to-text model.
- Local recognition is strictly offline: it never silently uploads microphone audio to a web recognizer. If the offline engine (pocketsphinx / Windows WinRT) is unavailable, Thursday says so in the task panel instead of falling back to an online service.
- Available AI speech-to-text models are shown in Settings → Voice when the provider key is available:
  - Groq `whisper-large-v3`
  - Groq `whisper-large-v3-turbo`
  - DeepSeek `deepseek-asr`
  - OpenAI `gpt-transcribe`
- DeepSeek ASR is the recommended accuracy option; Groq Whisper is usually the fastest. Voice API failures and missing keys are written to and open the task panel with the provider/HTTP reason.
- AI transcription receives raw microphone audio, then the transcript is sent through the normal local-brain and chat/command routing pipeline.
- Text-to-speech uses OpenAI TTS in Auto mode when available, with Windows SAPI as the fallback. Local mode uses the selected Windows voice.
- Closing Thursday or stopping speech clears queued/current speech.

### Local brain

The local brain handles many actions without an AI call, including:

- Time, date, weather, battery, system information, IP/Wi-Fi information, and volume control.
- Timers, reminders, dice/coin/random-number utilities, password generation, and clipboard actions.
- Opening applications, files, folders, and websites.
- Browser, YouTube, Google, Spotify, and e-mail workflows.
- Task panel, Settings, Library, screenshot, and window controls.
- Device app/file indexing and the App & file Library.
- E-mail setup and sending through Formspree.
- Web-search-style knowledge requests routed through the configured API instead of Wikipedia.

### Desktop agent

- Takes screenshots and uses a vision-capable model to plan desktop actions.
- Can open apps, click, type, scroll, drag, switch windows, browse, and control media.
- Optional DeepSeek cursor refinement can improve click targeting.
- Dry run mode previews actions without performing them.
- Destructive actions are blocked unless `Allow destructive actions` is enabled.
- STOP button, emergency mouse-to-top-left failsafe, and task stop handling are included.
- The task panel shows steps, logs, screenshots, and progress.

### Windows and Dynamic Island

- Thursday can rearrange windows on startup if enabled.
- During tasks it can minimize Thursday and all other open apps for a clean desktop screenshot.
- Original window positions and sizes are restored after the task.
- At task completion, the agent model chooses which restored visible window should finish on top. It can select a reused window such as an already-open Notepad, not only a newly created window.
- The Dynamic Island is a hidden top-centre notch popup. It stays hidden until you hover the top-centre edge of the screen, then unfolds into a small quick-assistant popup. Moving the pointer out of the popup folds it back away.
  - Clicking inside the popup activates it; close it at any time with Escape or the × button.
  - The pin button keeps it open after the pointer leaves; `Ctrl+Alt+Space` toggles it globally from any app.
  - The popup is a quick assistant: ask questions or give desktop commands with the same AI backend, models, tools and conversation memory as the main HUD. Enter sends, Shift+Enter adds a line, and the clear button resets the conversation.
  - It shows task progress, the microphone on/off control, and the current status.
- The island floats above ordinary windows only while it is hovered, pinned, or showing a task; a finished task lingers briefly before tucking itself away.
- `Show Dynamic Island when Thursday is minimized` is enabled by default and can be changed in Settings → Windows. It is the master switch for the hover hotspot; when off, the island only appears for running tasks, pinning, or the global shortcut.
- The pin button can keep Thursday above other windows; pinning is off by default.

### Appearance

- Themes: Arc Reactor, Carbon, Iron, Stealth, War Machine, Hologram, and Ember.
- Dotted thinking orb with nine hand-tuned states (idle, working, listening, speaking, searching…).
- Optional live screen-feed stage.
- Responsive hover, focus, active, loading, speaking, listening, and task animations.
- Boot/loading animation and optional robotic sounds.

## Project files

| File | Purpose |
|---|---|
| `server.py` | HTTP backend, event bus, settings, voice routing, Dynamic Island, windows, and agent lifecycle |
| `agent.py` | Provider integrations, model lists, screenshots, desktop tools, chat, and hosted speech-to-text |
| `intent.py` | CHAT vs COMMAND classification |
| `local_brain.py` | Offline/local commands, browser workflows, library, weather, e-mail, reminders, and API search callback |
| `voice.py` | Microphone capture, local Windows voice, TTS queue, chimes, and STT integration |
| `secret_store.py` | DPAPI encryption of API keys, secret masking, atomic JSON writes |
| `thursday_log.py` | Rotating file log (`%LOCALAPPDATA%\\Thursday\\logs`) |
| `ui/Thursday.html` | Main HUD markup |
| `ui/Thursday.css` | Main HUD themes and animations |
| `ui/Thursday.js` | Main HUD behavior and API client |
| `ui/orb.js` | Thinking-orb controller: state mapping, theme tint, resize, and motion prefs |
| `ui/orb-engine.js` | Vendored thinking-orbs 0.3.2 engine (MIT, see `ui/LICENSE-thinking-orbs.txt`) |
| `ui/island.html` | Dynamic Island markup |
| `ui/island.css` | Dynamic Island styling and animation |
| `ui/island.js` | Dynamic Island polling, progress, and microphone control |
| `settings.json` | Persisted user settings (API keys DPAPI-encrypted) |
| `.env` | Optional API keys and provider configuration (never written by Settings) |
| `requirements.txt` | Pinned Python dependencies |
| `requirements-dev.txt` | Test dependencies (`pytest`) |
| `tests/` | Offline pytest suite for intent, local brain, secrets, providers, and the HTTP API |
| `run_thursday.bat` | Dependency check and launcher (uses `.venv` when present) |
| `build_exe.py` / `Thursday.spec` | PyInstaller build support |
| `assets/Thursday_logo.png` / `Thursday_icon.ico` | Application artwork and executable icon |

## Requirements

- Windows 10 or Windows 11.
- Python 3.11 or 3.12 recommended.
- A working microphone for voice input.
- WebView2 Runtime for the native app window. If WebView2 is unavailable, use `--browser`.
- Internet access for hosted API providers, web search, weather, and hosted speech-to-text.
- An API key is not required for local-brain commands, local Windows voice, or a configured local model.

## Install dependencies

### Recommended: virtual environment

From PowerShell in this folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
```

The required libraries are pinned in `requirements.txt`:

```text
requests pyautogui Pillow numpy sounddevice pywebview pyttsx3
SpeechRecognition pocketsphinx python-dotenv
```

`pocketsphinx` powers fully offline speech recognition. The launcher and `server.py` install missing packages automatically when possible.

### Quick launcher

Double-click `run_thursday.bat`, or run:

```powershell
.\run_thursday.bat
```

## API keys

Create a file named `.env` beside `server.py`:

```dotenv
GROQ_API_KEY=your_groq_key
OPENAI_API_KEY=your_openai_key
DEEPSEEK_API_KEY=your_deepseek_key
GEMINI_API_KEY=your_gemini_key
XAI_API_KEY=your_xai_key
```

Only add the providers you use. Never commit `.env` or share it publicly.

Provider roles are:

| Provider | Used for |
|---|---|
| Groq | Fast chat, intent tie-break, and Whisper speech-to-text |
| OpenAI | Chat/agent fallback, `gpt-transcribe` speech-to-text, and OpenAI TTS |
| Gemini | Vision desktop-agent models when available |
| DeepSeek | Cursor refinement and optional chat/agent fallback |
| xAI Grok | Optional chat/agent provider |
| Local | Ollama or LM Studio through an OpenAI-compatible endpoint |

Keys can also be entered in Settings → Models → API keys. Keys entered there are stored **DPAPI-encrypted** in `settings.json` (bound to your Windows user account) and are never returned to the UI or written to logs. `.env` is only read at startup; Settings no longer rewrites it. If you copy `settings.json` to another machine or user account, re-enter the keys there.

### Connect Thursday to Ollama

Thursday can connect to any model installed in Ollama. The model name must match `ollama list` exactly. It uses Ollama's native local API for chat and command tool calls, so an internet connection or API key is not required.

1. Install Ollama for Windows and start it. Ollama normally listens on `127.0.0.1:11434`. If `ollama server` reports “address already in use”, Ollama is already running; do not start a second server.
2. In PowerShell, download one or more models:

```powershell
ollama pull qwen3.5:4b
# Optional examples — choose models that your PC can run:
ollama pull llama3.2:3b
ollama pull mistral:7b
ollama pull qwen2.5:7b
```

3. Confirm the server and installed names:

```powershell
ollama list
Invoke-WebRequest http://127.0.0.1:11434/api/tags -UseBasicParsing
```

The second command should return HTTP 200 and JSON containing your models.

4. Start Thursday and open Settings → AI models.
5. Enter `http://127.0.0.1:11434/v1` as the endpoint, the exact model name (for example `qwen3.5:4b`) as the local model, and `local` as the API key.
6. Click **Test local AI** and save. Thursday automatically uses the configured local model for chat and commands when internet is unavailable; setting Chat model and Agent model to `local:<model-name>` keeps it selected even while online.
7. Send a normal question. For a desktop command, use direct wording such as `open Notepad and type hello` or force Command mode with `do:`.

At startup Thursday queries Ollama's `/api/tags`, so every model installed on the machine appears in the model dropdowns (not only the one configured as the local model). Local chat and agent calls use Ollama's native `/api/chat` endpoint with an 8k context window for agent work and a 4k window for chat.

Model compatibility:

| Ollama model type | Chat | Desktop commands | Screenshot/vision tasks |
|---|---:|---:|---:|
| Small instruction/tool-capable models, such as `qwen3.5:4b` | Yes | Usually | Only if the model supports vision |
| General text models, such as `llama3.2:3b`, `mistral:7b`, `qwen2.5:7b` | Yes | Depends on tool-calling support | No |
| Vision models installed in Ollama | Yes | Depends on tool-calling support | Yes, if the model accepts images |

Thursday sends desktop actions as tools (`click`, `type_text`, `open_app`, `browser_search`, and others). A model that only returns prose may answer a command without executing it; use a tool-capable model and keep **Agent model** set to the same local model. Local commands handled by Thursday's built-in brain—opening known apps, time, volume, and similar actions—do not need model tool calling.

If chat works but commands do not, check both **Chat model** and **Agent model**, then try `do: open Notepad`. If Ollama is installed but not running, launch it from the Start menu or run `ollama serve` in a separate PowerShell window and leave that window open.

For AI voice transcription, add a valid `GROQ_API_KEY`, `DEEPSEEK_API_KEY`, or `OPENAI_API_KEY`, restart or reload the app, then choose a hosted model in Settings → Voice → Speech-to-text model. DeepSeek `deepseek-asr` is the recommended accuracy option; Groq Whisper is usually fastest. GPT-4/GPT-4o transcription models are not offered by this build.

## Run

```powershell
# Native Thursday window
python server.py

# Browser fallback
python server.py --browser

# Optional custom port
python server.py --port 8756
```

The backend serves the HUD on `http://127.0.0.1:<port>/`.

## Tests

The offline test suite covers intent routing, local-brain priority, secret handling, provider retry logic, and the HTTP API security checks:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

No network, API key, or desktop interaction is needed.

## Build `Thursday.exe`

The build script checks for Groq, OpenAI, and DeepSeek keys by default because the packaged configuration is designed for the specialist provider stack.

```powershell
python -m pip install pyinstaller
python build_exe.py
```

If you intentionally want to build without all specialist keys:

```powershell
python build_exe.py --force
```

The script:

1. Generates the multi-size `Thursday_icon.ico` from `assets/Thursday_logo.png`.
2. Builds `dist/Thursday.exe` with PyInstaller.
3. Copies the executable and `settings.json` to the Desktop (never `.env`).
4. Leaves only one desktop launcher: `Thursday.exe`. Older `THURSDAY.lnk` shortcuts created by previous builds are removed.

Keys entered in Settings travel with `settings.json` (DPAPI-encrypted). If you keep keys in `.env` instead, copy it next to the executable yourself.

## Important settings

Settings are persisted in `settings.json` and can be changed in the HUD.

- `autolisten`: microphone listening on/off; enabled by default for new installs.
- `voice_model`: `local:windows`, `groq:whisper-large-v3(-turbo)`, `deepseek:deepseek-asr`, or `openai:gpt-transcribe`. A valid selection remains saved in `settings.json` even when its provider key is unavailable; the task panel then explains the missing key.
- `show_island_when_minimized`: Dynamic Island visibility; enabled by default. When a task window finishes on top, the island is shown only if this setting is enabled.
- `island_pinned`: keep the pull-down island expanded until it is closed (toggled by the pin button or `Ctrl+Alt+Space`).
- `tts`: speak replies on/off.
- `tts_engine`: `auto` or `local`.
- `mode`: `auto`, `chat`, or `command`.
- `steps`: agent step limit; `0` means unlimited until the safety cap.
- `dry`: preview agent actions without executing them.
- `allow_destructive`: allow actions such as delete, payment, or sending.
- `minimize_on_run`: minimize Thursday during an agent task.
- `minimize_all_on_run`: minimize other visible apps before screenshots.
- `restore_windows_after`: restore saved window positions and sizes.
- `always_on_top`: keep Thursday above other windows; off by default.
- `focus_opened_window`: let the task model choose the final foreground window; when off, Thursday remains on top.
- `theme`: current visual theme.
- `hud_visual`: `animation` or `video` screen-feed stage.
- `persist_history`: keep the last conversation turns across restarts (default on).

## Troubleshooting

### Voice does not transcribe

1. Confirm Windows has a microphone input selected and permission is enabled.
2. Confirm `sounddevice`, `numpy`, and `SpeechRecognition` are installed.
3. For AI transcription, add the matching `GROQ_API_KEY`, `DEEPSEEK_API_KEY`, or `OPENAI_API_KEY`, then select its model in Settings → Voice. DeepSeek ASR is recommended for accuracy; Groq Whisper is recommended for lowest latency.
4. For local recognition, select `Windows / local recognition` and install `pocketsphinx` if it is not already present (the pinned `requirements.txt` includes it). Offline mode intentionally never falls back to an online recognizer.
5. Run `python voice.py` for a basic backend availability check.

### The native window does not open

Install WebView2 Runtime, then run:

```powershell
python server.py --browser
```

### API errors

Check the provider key name, provider quota, internet connection, and selected model. The HUD reports offline, missing-key, rate-limit, and rejected-key states.

### Thursday responds to background noise

The voice router ignores empty transcripts, filler sounds, common ASR noise phrases, repeated single-word noise, and targetless one-word actions. If a phrase is still misrecognized, select a stronger AI speech-to-text model or turn listening off with the main `LISTEN` button or Dynamic Island `MIC` button.

## Safety

Use `dry` mode while testing. Keep `allow_destructive` off unless required. Do not place real API keys in source files, screenshots, chat messages, or version control. Use the STOP button or move the mouse to the top-left corner to interrupt a running desktop task.

The local HTTP API is bound to `127.0.0.1` and additionally requires a per-run bearer token that is only injected into pages Thursday itself serves. Cross-origin requests, non-JSON POST bodies, foreign `Host` headers, and oversized bodies are rejected. Destructive actions handled by the local brain (shutdown, restart, emptying the recycle bin, revealing Wi-Fi passwords, sending e-mail) ask for confirmation unless `allow_destructive` is enabled.
