"""local_brain.py — handles instructions that do NOT need an AI API.
Zero pip dependencies: system control via ctypes/PowerShell/netsh,
  web lookups via free keyless APIs (wttr.in, dictionaryapi.dev,
frankfurter.app, MyMemory, Google News RSS, ipify).
"""
import ctypes, datetime, html, json, math, os, platform, random, re, socket, string
import subprocess, threading, time, urllib.parse, urllib.request, webbrowser

from thursday_log import get_logger

LOG = get_logger("local_brain")

APPS = {
    "notepad": "notepad", "calculator": "calc", "calc": "calc", "paint": "mspaint",
    "cmd": "cmd", "terminal": "cmd", "explorer": "explorer", "file explorer": "explorer",
    "task manager": "taskmgr", "settings": "start ms-settings:", "word": "start winword",
    "excel": "start excel", "spotify": "spotify", "vscode": "code", "vs code": "code",
    "powerpoint": "start powerpnt", "wordpad": "write", "control panel": "control",
    "snipping tool": "snippingtool", "camera": "start microsoft.windows.camera:",
    "edge": "start microsoft-edge:", "bluetooth settings": "start ms-settings:bluetooth",
    "wifi settings": "start ms-settings:network-wifi", "display settings": "start ms-settings:display",
}
SITES = {
    "google": "https://www.google.com", "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com", "github": "https://github.com",
    "whatsapp": "https://web.whatsapp.com",
    "netflix": "https://www.netflix.com", "twitter": "https://twitter.com",
    "x": "https://twitter.com", "instagram": "https://instagram.com",
    "reddit": "https://reddit.com", "amazon": "https://amazon.com",
    "chatgpt": "https://chat.openai.com", "stack overflow": "https://stackoverflow.com",
    "maps": "https://maps.google.com",
}
FOLDERS = {n: os.path.join(os.path.expanduser("~"), n.capitalize())
           for n in ("downloads", "documents", "desktop", "pictures", "music", "videos")}
NOTES_FILE = os.path.join(os.path.expanduser("~"), "Documents", "Thursday_notes.txt")

JOKES = [
    # Original Jokes
    "Why did the computer show up late to work? It had a hard drive.",
    "I would tell you a UDP joke, but you might not get it.",
    "There are 10 kinds of people: those who understand binary and those who don't.",
    # Additional Tech & Geek Jokes
    "There's no place like 127.0.0.1.",
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "A SQL query walks into a bar, walks up to two tables, and asks, 'Can I join you?'",
    "Why do Java developers wear glasses? Because they don't C#.",
    "There are two hard things in computer science: cache invalidation, naming things, and off-by-one errors.",
    "An optimist says the glass is half full. A pessimist says it's half empty. A programmer says the glass is twice as large as necessary.",
    "Why was the JavaScript developer sad? Because he didn't Know how to 'null' his feelings.",
    "How many programmers does it take to change a lightbulb? None, that's a hardware problem.",
    "A computer scientist's last words: 'I'll just try this one minor tweak...'",
    "Why did the developer go broke? Because he used up all his cache.",
    "Software developers love nature because it has so many bugs to fix.",
    "Why do Python programmers have bad vision? Because they can't C.",
    "Hardware: The part of a computer that you can kick when the software crashes.",
    "Why was the cell phone wearing glasses? It lost its contacts.",
    "What do you call a programmer from Finland? Nerdic.",
    "Real programmers count from 0.",
    "What is an algorithm? A word used by programmers when they don't want to explain what they did.",
    "Why did the router go to therapy? It had too many lost connections.",
    # Science & General Wit
    "Why can't you trust an atom? They make up everything.",
    "I told my wife she was drawing her eyebrows too high. She looked surprised.",
    "Parallel lines have so much in common. It's a shame they'll never meet.",
    "Why did the scarecrow win an award? Because he was outstanding in his field.",
    "I asked my smartphone to tell me a joke, and it opened my bank account app.",
    "Why do scientists trust atoms? Because they make up everything!",
    "I'm reading a book on anti-gravity. I just can't put it down.",
    "What did one wall say to the other? I'll meet you at the corner.",
    "Why don't skeletons fight each other? They don't have the guts.",
    "What do you call fake spaghetti? An impasta.",
    "Why did the bicycle fall over? Because it was two tired.",
    "What do you call a factory that makes okay products? A satisfactory.",
    "What did the janitor say when he jumped out of the closet? 'Supplies!'",
    "What do you get when you cross a snowman and a vampire? Frostbite.",
    "Why don't eggs tell jokes? They'd crack each other up.",
    "I tried to catch fog yesterday. Mist.",
    "What do you call cheese that isn't yours? Nacho cheese.",
    "Why did the stadium get hot after the game? All the fans left.",
    "What kind of tea is hard to swallow? Reality.",
    "Why was the belt arrested? For holding up a pair of pants.",
    "What do you call a bear with no teeth? A gummy bear.",
    "Why did the math book look sad? Because it had too many problems.",
    "Why do mushrooms get invited to every party? Because they're a fungi.",
    "What do you call a fish without eyes? A fsh.",
    "Why did the golfer bring two pairs of pants? In case he got a hole in one.",
    "What did the ocean say to the beach? Nothing, it just waved.",
    "Why don't secret agents take naps? They don't want to be caught off guard.",
    "What's orange and sounds like a parrot? A carrot.",
    "Why did the tomato turn red? Because it saw the salad dressing.",
    "I would tell you a time travel joke, but you didn't like it."
]

QUOTES = [
    # Original Quotes
    "“The best way to predict the future is to invent it.” — Alan Kay",
    "“Simplicity is the ultimate sophistication.” — Leonardo da Vinci",
    "“Whether you think you can, or you think you can't — you're right.” — Henry Ford",
    "“It always seems impossible until it is done.” — Nelson Mandela",
    "“Discipline equals freedom.”",
    # Additional Wisdom, Tech & Philosophy
    "“First, solve the problem. Then, write the code.” — John Johnson",
    "“Talk is cheap. Show me the code.” — Linus Torvalds",
    "“Any fool can write code that a computer can understand. Good programmers write code that humans can understand.” — Martin Fowler",
    "“Experience is the name everyone gives to their mistakes.” — Oscar Wilde",
    "“Knowledge is power.” — Francis Bacon",
    "“Stay hungry, stay foolish.” — Steve Jobs",
    "“In the middle of difficulty lies opportunity.” — Albert Einstein",
    "“Do or do not. There is no try.” — Yoda",
    "“The only way to do great work is to love what you do.” — Steve Jobs",
    "“Life is what happens when you're busy making other plans.” — John Lennon",
    "“The journey of a thousand miles begins with one step.” — Lao Tzu",
    "“Be the change that you wish to see in the world.” — Mahatma Gandhi",
    "“An unexamined life is not worth living.” — Socrates",
    "“To be yourself in a world that is constantly trying to make you something else is the greatest accomplishment.” — Ralph Waldo Emerson",
    "“Happiness depends upon ourselves.” — Aristotle",
    "“In three words I can sum up everything I've learned about life: it goes on.” — Robert Frost",
    "“It is during our darkest moments that we must focus to see the light.” — Aristotle",
    "“The mind is everything. What you think you become.” — Buddha",
    "“Everything you've ever wanted is on the other side of fear.” — George Addair",
    "“Success is not final, failure is not fatal: it is the courage to continue that counts.” — Winston Churchill",
    "“Your time is limited, so don't waste it living someone else's life.” — Steve Jobs",
    "“Not all those who wander are lost.” — J.R.R. Tolkien",
    "“What we achieve inwardly will change outer reality.” — Plutarch",
    "“If you want to lift yourself up, lift up someone else.” — Booker T. Washington",
    "“The unexamined life is not worth living.” — Socrates",
    "“Believe you can and you're halfway there.” — Theodore Roosevelt",
    "“Strive not to be a success, but rather to be of value.” — Albert Einstein",
    "“You miss 100% of the shots you don't take.” — Wayne Gretzky",
    "“The only limit to our realization of tomorrow will be our doubts of today.” — Franklin D. Roosevelt",
    "“Action is the foundational key to all success.” — Pablo Picasso",
    "“Do what you can, with what you have, where you are.” — Theodore Roosevelt",
    "“It is never too late to be what you might have been.” — George Eliot",
    "“We are what we repeatedly do. Excellence, then, is not an act, but a habit.” — Will Durant",
    "“Turn your wounds into wisdom.” — Oprah Winfrey",
    "“The only true wisdom is in knowing you know nothing.” — Socrates",
    "“Whatever you are, be a good one.” — Abraham Lincoln",
    "“If you're going through hell, keep going.” — Winston Churchill",
    "“You must be the change you wish to see in the world.” — Mahatma Gandhi",
    "“The best revenge is massive success.” — Frank Sinatra",
    "“The function of leadership is to produce more leaders, not more followers.” — Ralph Nader",
    "“Quality is not an act, it is a habit.” — Aristotle",
    "“Don't watch the clock; do what it does. Keep going.” — Sam Levenson",
    "“Opportunities don't happen. You create them.” — Chris Grosser",
    "“Great minds discuss ideas; average minds discuss events; small minds discuss people.” — Eleanor Roosevelt",
    "“Life isn't about finding yourself. Life is about creating yourself.” — George Bernard Shaw"
]
EIGHT_BALL = ["It is certain", "Without a doubt", "Most likely", "Signs point to yes",
              "Reply hazy — ask again", "Better not tell you now", "Concentrate and ask again",
              "Do not count on it", "My reply is no", "Very doubtful", "Ask again later"]
LANGS = {"french": "fr", "spanish": "es", "german": "de", "italian": "it", "portuguese": "pt",
         "hindi": "hi", "urdu": "ur", "bengali": "bn", "tamil": "ta", "telugu": "te",
         "japanese": "ja", "korean": "ko", "chinese": "zh", "russian": "ru", "arabic": "ar",
         "turkish": "tr", "dutch": "nl", "greek": "el", "hebrew": "he", "polish": "pl",
         "swedish": "sv", "vietnamese": "vi", "thai": "th", "indonesian": "id", "punjabi": "pa",
         "gujarati": "gu", "kannada": "kn", "malayalam": "ml", "nepali": "ne", "sinhala": "si"}
_CURRENCY_ALIAS = {"dollars": "usd", "dollar": "usd", "euros": "eur", "euro": "eur",
                   "pounds": "gbp", "rupees": "inr", "rupee": "inr", "yen": "jpy",
                   "yuan": "cny", "dirhams": "aed", "riyals": "sar"}

_LEN = {"mm": 0.001, "cm": 0.01, "m": 1.0, "meter": 1.0, "meters": 1.0,
        "km": 1000.0, "kilometer": 1000.0, "kilometers": 1000.0,
        "mi": 1609.344, "mile": 1609.344, "miles": 1609.344,
        "yd": 0.9144, "yard": 0.9144, "yards": 0.9144,
        "ft": 0.3048, "foot": 0.3048, "feet": 0.3048,
        "in": 0.0254, "inch": 0.0254, "inches": 0.0254,
        "nautical mile": 1852.0, "nautical miles": 1852.0}
_MASS = {"mg": 1e-6, "g": 0.001, "gram": 0.001, "grams": 0.001,
         "kg": 1.0, "kilo": 1.0, "kilos": 1.0, "kilogram": 1.0, "kilograms": 1.0,
         "ton": 1000.0, "tons": 1000.0, "tonne": 1000.0, "tonnes": 1000.0,
         "oz": 0.0283495, "ounce": 0.0283495, "ounces": 0.0283495,
         "lb": 0.45359237, "lbs": 0.45359237, "pound": 0.45359237, "pounds": 0.45359237,
         "stone": 6.35029, "stones": 6.35029}
_VOL = {"ml": 0.001, "l": 1.0, "liter": 1.0, "liters": 1.0, "litre": 1.0, "litres": 1.0,
        "gal": 3.785411784, "gallon": 3.785411784, "gallons": 3.785411784,
        "quart": 0.946352946, "quarts": 0.946352946,
        "pint": 0.473176473, "pints": 0.473176473,
        "cup": 0.2365882365, "cups": 0.2365882365,
        "fl oz": 0.0295735296, "floz": 0.0295735296}
_TEMP = {"c", "celsius", "centigrade", "f", "fahrenheit", "k", "kelvin"}


def has_internet(timeout=2.5):
    try:
        urllib.request.urlopen("https://www.google.com/generate_204", timeout=timeout)
        return True
    except Exception:
        return False

# The server registers the currently selected chat API here. Keeping the
# callback optional preserves offline/local-brain behavior when no provider is
# configured, while preventing knowledge lookups from being hard-wired to a
# particular website.
_API_SEARCH = None

def set_api_search(callback):
    global _API_SEARCH
    _API_SEARCH = callback if callable(callback) else None

def _api_lookup(query):
    if not _API_SEARCH:
        return None
    try:
        return _API_SEARCH(query)
    except Exception:
        return None

def _launch(app):
    if app.startswith("start "):
        subprocess.Popen(app, shell=True)
    else:
        try:
            os.startfile(app)
        except OSError:
            subprocess.Popen(f"start {app}", shell=True)

def _weather(place):
    if not has_internet():
        return {"reply": "I cannot check the weather — there is no internet connection, sir."}
    try:
        loc = "" if place in ("auto", "", "here") else "/" + place.replace(" ", "%20")
        url = f"https://wttr.in{loc}?format=j1"
        with urllib.request.urlopen(url, timeout=10) as r:
            j = json.load(r)
        cur = j["current_condition"][0]
        area = j["nearest_area"][0]["areaName"][0]["value"]
        return {"reply": (f"Currently {cur['temp_C']} degrees Celsius with "
                          f"{cur['weatherDesc'][0]['value'].lower()} in {area}, sir. "
                          f"Feels like {cur['FeelsLikeC']} degrees.")}
    except Exception:
        return {"reply": "The weather service is not responding right now, sir."}

# ===================== new helpers =====================

def _ps(script, timeout=20):
    """Run a PowerShell snippet, hidden window, return CompletedProcess."""
    return subprocess.run(["powershell", "-NoProfile", "-Command", script],
                          capture_output=True, text=True, timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW)

def _press_vk(vk, times=1):
    """Send virtual key presses (used for volume keys — no dependencies)."""
    for _ in range(times):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)   # key down
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)   # key up

def _screenshot():
    folder = os.path.join(os.path.expanduser("~"), "Pictures")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"screenshot_{datetime.datetime.now():%Y%m%d_%H%M%S}.png")
    ps = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
          "$b=[System.Windows.Forms.SystemInformation]::VirtualScreen;"
          "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height;"
          "$g=[System.Drawing.Graphics]::FromImage($bmp);"
          "$g.CopyFromScreen($b.Left,$b.Top,0,0,$bmp.Size);"
          f"$bmp.Save('{path}');"
          "$g.Dispose();$bmp.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True,
                   capture_output=True, timeout=25,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    return path

def _get_brightness():
    try:
        return int(_ps("(Get-WmiObject -Namespace root/WMI "
                       "-Class WmiMonitorBrightness).CurrentBrightness").stdout.strip())
    except Exception:
        return None

def _set_brightness(level):
    _ps(f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
        f".WmiSetBrightness(1, {max(0, min(100, level))})")

def _battery():
    try:
        out = _ps("Get-CimInstance Win32_Battery | Select-Object "
                  "EstimatedChargeRemaining, BatteryStatus | ConvertTo-Json").stdout
        j = json.loads(out)
        if isinstance(j, list):
            j = j[0]
        pct, status = int(j["EstimatedChargeRemaining"]), int(j["BatteryStatus"])
        state = {1: "on battery", 2: "on AC power", 3: "fully charged"}.get(
            status, "charging" if status >= 6 else "on battery")
        return f"The battery is at {pct} percent, sir — {state}."
    except Exception:
        return "I could not read the battery, sir — this machine may not have one."

class _MemStat(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

def _sysinfo():
    m = _MemStat(); m.dwLength = ctypes.sizeof(_MemStat)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return "I could not read the system status, sir."
    total, free = m.ullTotalPhys / 1024 ** 3, m.ullAvailPhys / 1024 ** 3
    return (f"{platform.system()} {platform.release()} on {platform.machine()}. "
            f"CPU: {os.cpu_count()} logical cores. RAM: {total:.1f} GB total, "
            f"{free:.1f} GB free ({m.dwMemoryLoad}% in use), sir.")

def _ip():
    local = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    public = "unavailable"
    try:
        public = urllib.request.urlopen("https://api.ipify.org", timeout=5).read().decode()
    except Exception:
        pass
    return local, public

def _wifi_passwords():
    """netsh output parsing assumes English Windows."""
    try:
        out = subprocess.check_output(["netsh", "wlan", "show", "profiles"],
                                      text=True, encoding="utf-8", errors="ignore")
        profiles = [p.strip() for p in re.findall(r"All User Profile\s*:\s*(.+)", out)]
        if not profiles:
            return "No saved Wi-Fi profiles found, sir."
        found = []
        for name in profiles[:10]:
            try:
                detail = subprocess.check_output(
                    ["netsh", "wlan", "show", "profile", f"name={name}", "key=clear"],
                    text=True, encoding="utf-8", errors="ignore")
                k = re.search(r"Key Content\s*:\s*(.+)", detail)
                found.append(f"{name} → {k.group(1).strip() if k else '(open network)'}")
            except Exception:
                found.append(f"{name} → unavailable")
        return "Saved Wi-Fi credentials, sir:  " + "  |  ".join(found)
    except Exception:
        return "I could not read the Wi-Fi profiles, sir."

def _do_shutdown():
    subprocess.Popen(["shutdown", "/s", "/t", "60"])
    return {"reply": "Shutting down in 60 seconds, sir. Say “cancel shutdown” to abort."}

def _do_restart():
    subprocess.Popen(["shutdown", "/r", "/t", "60"])
    return {"reply": "Restarting in 60 seconds, sir. Say “cancel shutdown” to abort."}

def _do_empty_bin():
    try:
        _ps("Clear-RecycleBin -Force -ErrorAction SilentlyContinue")
        return {"reply": "The recycle bin has been emptied, sir."}
    except Exception:
        return {"reply": "I could not empty the recycle bin, sir."}

def _to_seconds(n, unit):
    u = unit.lower()
    if u.startswith("h"):
        return n * 3600
    if u.startswith("min") or u == "m":
        return n * 60
    return n

# ===================== persistent reminders =====================
# Reminders survive restarts: they are stored in %LOCALAPPDATA%\Thursday\reminders.json
# and rescheduled by start_reminder_service() when the app starts.
_REM_DIR = os.path.join(os.environ.get("LOCALAPPDATA")
                        or os.path.join(os.path.expanduser("~"), ".thursday"), "Thursday")
REMINDERS_FILE = os.path.join(_REM_DIR, "reminders.json")
_REM = {"items": [], "timers": {}, "lock": threading.Lock(), "loaded": False}

def _rem_key(item):
    return item["due"].isoformat(timespec="seconds") + "|" + item["label"]

def _rem_save():
    with _REM["lock"]:
        rows = [{"due": it["due"].isoformat(timespec="seconds"), "label": it["label"]}
                for it in _REM["items"]]
    try:
        os.makedirs(_REM_DIR, exist_ok=True)
        tmp = REMINDERS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2)
        os.replace(tmp, REMINDERS_FILE)
    except Exception:
        pass

def _rem_ring(label):
    try:
        import winsound
        for _ in range(3):
            winsound.Beep(1200, 350); winsound.Beep(900, 350)
    except Exception:
        pass
    try:
        ctypes.windll.user32.MessageBoxW(
            0, "Time is up, sir." + (f"  ({label})" if label else ""), "THURSDAY", 0x40)
    except Exception:
        pass

def _rem_fire(key, label):
    with _REM["lock"]:
        _REM["timers"].pop(key, None)
        _REM["items"] = [it for it in _REM["items"] if _rem_key(it) != key]
    _rem_save()
    _rem_ring(label)

def _rem_schedule(item):
    key = _rem_key(item)
    delay = max(0.0, (item["due"] - datetime.datetime.now()).total_seconds())
    with _REM["lock"]:
        if key in _REM["timers"]:
            return
        if not any(_rem_key(x) == key for x in _REM["items"]):
            _REM["items"].append(item)
        timer = threading.Timer(delay, _rem_fire, args=(key, item["label"]))
        timer.daemon = True
        _REM["timers"][key] = timer
    timer.start()

def add_reminder(when, label=""):
    """Schedule + persist one reminder. Returns the stored item."""
    item = {"due": when.replace(microsecond=0), "label": (label or "").strip()}
    _rem_schedule(item)
    _rem_save()
    return item

def start_reminder_service():
    """Reload saved reminders (called once at app startup, never on import)."""
    with _REM["lock"]:
        if _REM["loaded"]:
            return
        _REM["loaded"] = True
    try:
        with open(REMINDERS_FILE, encoding="utf-8") as f:
            saved = json.load(f)
    except (FileNotFoundError, ValueError):
        return
    for row in saved if isinstance(saved, list) else []:
        try:
            _rem_schedule({"due": datetime.datetime.fromisoformat(row["due"]),
                           "label": str(row.get("label", ""))})
        except (KeyError, TypeError, ValueError):
            continue

def _parse_when(t, now=None):
    """Understand 'in 10 minutes', 'at 9', 'at 6:30 pm', 'tomorrow at 9', 'on friday at 10'."""
    now = now or datetime.datetime.now()
    m = re.search(r"\bin\s+(\d+)\s*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b", t)
    if m:
        return now + datetime.timedelta(seconds=_to_seconds(int(m.group(1)), m.group(2)))
    m = (re.search(r"\b(?:at|by)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", t)
         or re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", t))
    if m:
        hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
        if ampm == "pm" and hour < 12:
            hour += 12
        if ampm == "am" and hour == 12:
            hour = 0
        if not (0 <= hour < 24 and 0 <= minute < 60):
            return None
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if re.search(r"\btomorrow\b", t):
            target += datetime.timedelta(days=1)
        else:
            wd = re.search(r"\b(?:on|next)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", t)
            if wd:
                names = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
                ahead = (names.index(wd.group(1)) - now.weekday()) % 7 or 7
                target += datetime.timedelta(days=ahead)
            elif target <= now:
                target += datetime.timedelta(days=1)
        return target
    if re.search(r"\btomorrow\b", t):
        return datetime.datetime.combine(now.date() + datetime.timedelta(days=1),
                                         datetime.time(9, 0))
    return None

def _timer(seconds, label=""):
    add_reminder(datetime.datetime.now() + datetime.timedelta(seconds=seconds), label)

def _define(word):
    if not has_internet():
        return "I cannot reach the dictionary — there is no internet connection, sir."
    try:
        url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{urllib.parse.quote(word)}"
        j = json.load(urllib.request.urlopen(url, timeout=8))[0]
        parts = [f"As a {m['partOfSpeech']}: {m['definitions'][0]['definition']}"
                 for m in j.get("meanings", [])[:2]]
        return f"“{j['word']}” — " + " ".join(parts)
    except Exception:
        return f"I could not find a definition for “{word}”, sir."

def _news():
    if not has_internet():
        return "I cannot fetch the news — there is no internet connection, sir."
    try:
        xml = urllib.request.urlopen("https://news.google.com/rss", timeout=8).read()
        titles = [html.unescape(t) for t in re.findall(r"<title>(.*?)</title>",
                                                       xml.decode("utf-8", "ignore"))][1:6]
        return "Top headlines, sir: " + " • ".join(titles) + "."
    except Exception:
        return "I could not fetch the news right now, sir."

def _currency(amount, cur_from, cur_to):
    if not has_internet():
        return "Currency conversion needs an internet connection, sir."
    try:
        url = (f"https://api.frankfurter.app/latest?amount={amount}"
               f"&from={cur_from.upper()}&to={cur_to.upper()}")
        j = json.load(urllib.request.urlopen(url, timeout=8))
        val = j["rates"][cur_to.upper()]
        return f"{amount:g} {cur_from.upper()} is about {val:g} {cur_to.upper()}, sir."
    except Exception:
        return f"I could not convert {cur_from.upper()} to {cur_to.upper()}, sir."

def _convert(value, u_from, u_to):
    for table in (_LEN, _MASS, _VOL):
        if u_from in table and u_to in table:
            return value * table[u_from] / table[u_to]
    if u_from in _TEMP and u_to in _TEMP:
        c = {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[u_from[0]]
        return {"c": c, "f": c * 9 / 5 + 32, "k": c + 273.15}[u_to[0]]
    return None


# ===================== user profile (synced from settings.json by server.py) =====================
PROFILE = {"user_name": "", "user_email": "", "user_phone": "", "formspree_id": ""}
PERMS = {"allow_destructive": False}

def set_profile(s):
    """server.py keeps this in sync with settings.json — the memory for ALL user info.
    Unconditional: clearing a field in Settings must also clear it in the brain."""
    for k in PROFILE:
        PROFILE[k] = str(s.get(k) or "").strip()
    PERMS["allow_destructive"] = bool(s.get("allow_destructive", False))

# ---- one confirmation gate for every destructive local action ----
_CONFIRM = {"action": None, "label": "", "until": 0.0}

def _needs_confirm(label, action):
    """Ask before shutdown / delete / send / credential disclosure, unless the
    user enabled 'Allow destructive actions' in Settings."""
    if PERMS["allow_destructive"]:
        return action()
    _CONFIRM.update(action=action, label=label, until=time.time() + 90)
    return {"reply": f"{label}, sir. Say “confirm” to proceed, or “cancel”."}

def _take_confirm(t):
    """Consume a yes/no answer for a pending action. None = handle the line normally."""
    if not _CONFIRM["action"]:
        return None
    if time.time() > _CONFIRM["until"]:
        _CONFIRM.update(action=None, label="", until=0.0)
        return {"reply": "That request expired, sir. Ask me again."} \
            if re.match(r"^(?:yes|confirm|do it|go ahead|proceed|yep|yeah)\b", t) else None
    if re.match(r"^(?:yes|confirm|do it|go ahead|proceed|yep|yeah)\b", t):
        action = _CONFIRM["action"]
        _CONFIRM.update(action=None, label="", until=0.0)
        return action()
    if re.match(r"^(?:no|cancel|stop|abort|never\s?mind)\b", t):
        _CONFIRM.update(action=None, label="", until=0.0)
        return {"reply": "Cancelled, sir."}
    _CONFIRM.update(action=None, label="", until=0.0)   # subject changed: drop it
    return None

def _browserish(t):
    """True when the line is clearly a web/search command — Q&A handlers step aside
    so 'open google and search weather today' reaches the browser, not the weather brain."""
    return bool(re.search(r"\b(?:search|look\s?up|youtube|google|browser)\b", t))

_CHAIN_ACTION = re.compile(
    r"\b(?:and|then|,)\s*(?:then\s+)?(?:open|type|write|click|press|search|play|close|"
    r"switch|go\s+to|navigate|send|copy|paste)\b", re.I)
_LEAD_ACTION = re.compile(
    r"^(?:type|write|click|double[- ]?click|right[- ]?click|press|scroll|drag)\b", re.I)

def _actionful(t):
    """True when the line is (part of) a desktop action chain.  Informational
    rules must then step aside: 'open notepad and type the time' is a command,
    not a request for the clock."""
    return bool(_CHAIN_ACTION.search(t) or _LEAD_ACTION.match(t))

# ===================== device library: every app + file Thursday knows =====================
# Scanned in a background thread the moment Thursday opens, and on demand.
LIB = {"apps": {}, "files": {}, "scanned": False, "scanning": False, "when": ""}
_LIB_LOCK = threading.Lock()

def _open_path(p):
    if os.name == "nt":
        os.startfile(p)                                   # noqa: shell-launch of shortcuts/files
    else:
        try:
            subprocess.Popen(["xdg-open", p],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            webbrowser.open("file://" + urllib.parse.quote(p))

def _lnk_targets(roots):
    """All .lnk / .url shortcuts under the given roots: {lowercased name: path}."""
    found = {}
    for root in roots:
        if root and os.path.isdir(root):
            for base, _dirs, files in os.walk(root):
                for f in files:
                    stem, ext = os.path.splitext(f)
                    if ext.lower() in (".lnk", ".url") and stem:
                        found.setdefault(stem.lower(), os.path.join(base, f))
    return found

def scan_library():
    """Index installed apps (Start Menu + Desktop shortcuts) and the user's files
    (Desktop, Downloads, Documents, Pictures, Music, Videos — two levels deep)."""
    if LIB.get("scanning"):
        return
    with _LIB_LOCK:
        if LIB["scanning"]:
            return
        LIB["scanning"] = True
    apps, files = {}, {}
    try:
        if os.name == "nt":
            start_menus = [
                os.path.join(os.environ.get("ProgramData", ""), r"Microsoft\Windows\Start Menu\Programs"),
                os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
                os.path.join(os.path.expanduser("~"), "Desktop"),
            ]
            apps = _lnk_targets(start_menus)
            tops = [FOLDERS["downloads"], FOLDERS["documents"], FOLDERS["pictures"],
                    FOLDERS["music"], FOLDERS["videos"],
                    os.path.join(os.path.expanduser("~"), "Desktop")]
            for top in tops:
                if not os.path.isdir(top) or len(files) >= 800:
                    continue
                for base, dirs, fs in os.walk(top):
                    if base.count(os.sep) - top.count(os.sep) >= 2:   # two levels deep is plenty
                        dirs[:] = []
                        continue
                    for f in fs:
                        if base == top and f.lower().endswith((".lnk", ".url")):
                            continue                                  # already indexed as an app
                        files.setdefault(os.path.splitext(f)[0].lower(), os.path.join(base, f))
                    if len(files) >= 800:
                        break
        else:
            for path in FOLDERS.values():                             # dev / non-Windows fallback
                if os.path.isdir(path):
                    for f in sorted(os.listdir(path))[:200]:
                        p = os.path.join(path, f)
                        if os.path.isfile(p):
                            files.setdefault(os.path.splitext(f)[0].lower(), p)
    except Exception:
        LOG.exception("library scan failed")
    with _LIB_LOCK:
        LIB["apps"], LIB["files"] = apps, files
        LIB["scanned"], LIB["scanning"] = True, False
        LIB["when"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

def library_snapshot():
    with _LIB_LOCK:
        return {"ok": True, "scanning": LIB["scanning"], "scanned": LIB["scanned"],
                "when": LIB["when"], "apps": sorted(LIB["apps"]), "files": sorted(LIB["files"])[:800]}

def open_anything(name):
    """Open an app / site / folder / indexed file by loose name. Returns a reply or ''."""
    t = " ".join(str(name).lower().split()).strip(" .")
    if not t:
        return ""
    if t in APPS:
        _launch(APPS[t]); return f"Opening {t} for you, sir."
    if t in SITES:
        webbrowser.open(SITES[t]); return f"Opening {t}, sir."
    if t in FOLDERS and os.path.isdir(FOLDERS[t]):
        _open_path(FOLDERS[t]); return f"Opening your {t} folder, sir."
    p = None
    with _LIB_LOCK:
        p = LIB["apps"].get(t) or LIB["files"].get(t)
        if not p:                                     # substring match as a second chance
            for pool in (LIB["apps"], LIB["files"]):
                hit = next((k for k in pool if t in k), None)
                if hit:
                    p = pool[hit]; break
    if p:
        try:
            _open_path(p)
            return f"Opening {os.path.splitext(os.path.basename(p))[0]} for you, sir."
        except Exception:
            return ""
    return ""

# ===================== e-mail (Formspree — no SMTP credentials needed) =====================
def _send_email(to, subject, body):
    """Send through the user's Formspree endpoint (Settings › E-mail / the setup form).
    Formspree transfers the message to the gmail the user registered the first time."""
    fid = PROFILE.get("formspree_id", "")
    if not fid:
        return {"need_email_setup": True,
                "reply": "I need your e-mail details first, sir — I have opened the setup form for you."}
    if not to or "@" not in to:
        return {"reply": "Give me the recipient's e-mail address, sir, and I will send it right away."}
    if not has_internet():
        return {"reply": "I cannot send e-mail — there is no internet connection, sir."}
    payload = {"email": PROFILE.get("user_email", ""), "_replyto": PROFILE.get("user_email", ""),
               "to": to, "subject": (subject or "A message from Thursday")[:150],
               "message": body[:4000], "sender_name": PROFILE.get("user_name", "")}
    req = urllib.request.Request(
        f"https://formspree.io/f/{fid}", data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            ok = 200 <= getattr(r, "status", 200) < 300
        return {"reply": ("Your e-mail to " + to + " has been sent, sir." if ok else
                          "Formspree refused the message, sir — check the form code in settings.")}
    except Exception as e:
        return {"reply": f"The e-mail could not go out, sir ({str(e)[:80]})."}


def try_local(text):
    """Returns {'reply': str} if handled without the AI API, else None (send to AI)."""
    t = " ".join(text.lower().split()).strip(" ?.!")
    confirmed = _take_confirm(t)
    if confirmed is not None:
        return confirmed

    # ---------- identity & small talk ----------
    if re.fullmatch(r"(hello|hi|hey|yo|hiya|good (morning|afternoon|evening))( Thursday)?", t):
        return {"reply": random.choice([
            "Hello, sir. How may I be of service?",
            "At your service, sir. What are we working on?",
            "Good to hear from you, sir. All systems are standing by."])}
    if "who are you" in t or "your name" in t:
        return {"reply": "I am THURSDAY, your personal desktop assistant. I can open apps, "
                         "browse the web, answer questions, and run complex tasks on this machine."}
    if "who made you" in t or "who created you" in t or "your creator" in t:
        return {"reply": "You did, sir. Every line of me lives on this machine."}
    if "how are you" in t:
        return {"reply": "All systems are nominal, sir. Thank you for asking."}
    if "thank" in t:
        return {"reply": random.choice(["Always a pleasure, sir.", "My pleasure, sir."])}
    if "joke" in t:
        return {"reply": random.choice(JOKES)}
    if re.search(r"\b(quote|inspir|motivat)\w*", t):
        return {"reply": random.choice(QUOTES)}

    # ---------- reminders / timers (persisted across restarts) ----------
    if re.match(r"^(?:remind me|set a reminder|reminder|remember to)\b", t):
        when = _parse_when(t)
        if when:
            rest = re.sub(r"^(?:remind me|set a reminder|reminder|remember to)\b", "", t)
            rest = re.sub(r"^(?:to|that|about)\s+", "", rest.strip())
            label = re.sub(r"\b(?:in\s+\d+\s*\w+|at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?|"
                           r"tomorrow|on\s+\w+day|by\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b.*$",
                           "", rest).strip(" ,.")
            add_reminder(when, label)
            nice = when.strftime("%A at %H:%M")
            return {"reply": (f"Very well, sir — I will remind you to {label} on {nice}."
                              if label else f"Reminder set for {nice}, sir.")}
        return {"reply": "When shall I remind you, sir? For example: “remind me to call mum in 10 minutes”."}
    m = re.search(r"(?:set a timer for|timer(?: for)?|remind me in)\s+(\d+)\s*"
                  r"(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b"
                  r"(?:\s+(?:to|that|for)\s+(.+))?", t)
    if m:
        secs = _to_seconds(int(m.group(1)), m.group(2))
        label = (m.group(3) or "").strip()
        _timer(secs, label)
        span = f"{m.group(1)} {m.group(2)}"
        return {"reply": (f"Very well, sir — I will remind you to {label} in {span}."
                          if label else f"Timer set for {span}, sir. I will chime.")}

    # ---------- time / date ----------
    if re.search(r"\btime\b", t) and "timer" not in t and not _browserish(t) and not _actionful(t):
        return {"reply": f"It is {datetime.datetime.now().strftime('%I:%M %p')}, sir."}
    if re.search(r"\b(date|what day)\b", t) and not _browserish(t) and not _actionful(t):
        return {"reply": f"Today is {datetime.datetime.now().strftime('%A, %d %B %Y')}, sir."}

    # ---------- weather ----------
    if "weather" in t and not _browserish(t) and not _actionful(t):
        m = re.search(r"weather(?:\s+(?:in|for|at)\s+(.+))?", t)
        return _weather((m.group(1) or "auto").strip(" ?."))

    # ---------- volume / mute ----------
    if re.search(r"\b(?:volume|mute|unmute|louder|quieter)\b", t):
        if "unmute" in t:
            _press_vk(0xAD); return {"reply": "Sound restored, sir."}
        if re.search(r"\b(?:mute|silent)\b", t):
            _press_vk(0xAD); return {"reply": "Muted, sir."}
        if re.search(r"\b(?:max|full|100)\b", t):
            _press_vk(0xAF, 50); return {"reply": "Maximum volume, sir."}
        if re.search(r"\b(?:up|louder|raise|increase)\b", t) or t == "volume":
            _press_vk(0xAF, 10); return {"reply": "Raising the volume, sir."}
        if re.search(r"\b(?:down|quieter|lower|decrease|reduce)\b", t):
            _press_vk(0xAE, 10); return {"reply": "Lowering the volume, sir."}
        return {"reply": "Up, down, or mute, sir?"}

    # ---------- brightness ----------
    if "brightness" in t:
        cur = _get_brightness()
        if cur is None:
            return {"reply": "This machine does not expose brightness controls, sir."}
        n = re.search(r"(\d+)\s*%?", t)
        if n:
            level = int(n.group(1))
        elif "up" in t:
            level = cur + 15
        elif "down" in t:
            level = cur - 15
        else:
            return {"reply": "To what level shall I set the brightness, sir?"}
        try:
            _set_brightness(level)
            return {"reply": f"Brightness set to {max(0, min(100, level))} percent, sir."}
        except Exception:
            return {"reply": "I could not change the brightness, sir."}

    # ---------- screenshot ----------
    if "screenshot" in t and not _actionful(t):
        try:
            return {"reply": f"Screenshot saved to {_screenshot()}, sir."}
        except Exception:
            return {"reply": "I am afraid the screenshot failed, sir."}

    # ---------- battery / system info / IP / Wi-Fi ----------
    if re.search(r"\bbattery\b", t) and not _browserish(t) and not _actionful(t):
        return {"reply": _battery()}
    if (re.search(r"\b(specs?|system info|memory usage)\b", t) or "how much ram" in t) \
            and not _actionful(t):
        return {"reply": _sysinfo()}
    if re.search(r"\bip\b", t) and not _actionful(t):
        local, public = _ip()
        return {"reply": f"Local IP {local}, public IP {public}, sir."}
    if re.search(r"wi[\s-]*fi.{0,25}\b(?:password|passkey|pass|key)\b", t):
        return _needs_confirm("I am about to reveal your saved Wi-Fi passwords",
                              lambda: {"reply": _wifi_passwords()})

    # ---------- clipboard / recycle bin / speed test ----------
    if re.search(r"(?:read|check|show|what'?s in|paste)\b.{0,20}\bclipboard\b", t):
        try:
            content = _ps("Get-Clipboard").stdout.strip()
        except Exception:
            content = ""
        return {"reply": (f"The clipboard reads: “{content[:280]}”, sir."
                          if content else "The clipboard is empty, sir.")}
    if re.search(r"\b(?:empty|clear|clean|purge)\b", t) and re.search(r"\b(?:recycle ?bin|trash|garbage)\b", t):
        return _needs_confirm("I am about to empty the recycle bin", _do_empty_bin)
    if re.search(r"speed\s?test", t):
        webbrowser.open("https://fast.com")
        return {"reply": "Running a speed test in your browser, sir."}

    # ---------- power ----------
    if re.search(r"\b(?:cancel|abort|stop)\b.{0,10}\b(?:shut ?down|restart|reboot)\b", t):
        subprocess.run(["shutdown", "/a"])
        return {"reply": "Shutdown aborted, sir."}
    if (re.search(r"\bshut ?down\b|\bpower off\b|"
                  r"(?:power|turn|shut) (?:off|down) (?:the )?(?:pc|computer|system|laptop|machine|windows)", t)):
        return _needs_confirm("I am about to shut down this PC in 60 seconds", _do_shutdown)
    if re.search(r"\b(?:restart|reboot)\b", t) and "explorer" not in t:
        return _needs_confirm("I am about to restart this PC in 60 seconds", _do_restart)
    if re.fullmatch(r"(?:go to |goto )?sleep(?: now| mode)?", t) or \
            re.search(r"put (?:the )?(?:pc|computer|machine) to sleep", t):
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        return {"reply": "Entering sleep mode, sir. Goodnight."}
    if re.fullmatch(r"lock(?:\s+(?:my|the|this))?(?:\s+(?:pc|computer|windows|workstation|machine))?(?:\s+now)?", t):
        subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
        return {"reply": "Locking the workstation, sir."}

    # ---------- notes ----------
    if re.fullmatch(r"(?:read|show|open|list)(?: my| the)? notes", t):
        try:
            with open(NOTES_FILE, encoding="utf-8") as f:
                lines = [l.strip() for l in f if l.strip()]
            if not lines:
                return {"reply": "Your notes file is empty, sir."}
            return {"reply": f"You have {len(lines)} note(s), sir. Latest: " + " | ".join(lines[-3:])}
        except FileNotFoundError:
            return {"reply": "You have no notes yet, sir."}
    m = (re.match(r"(?:make|take|write|create)\s+(?:a\s+)?note\s+(?:that\s+|saying\s+|down\s+|:)?(.+)", t)
         or re.match(r"note\s+(?:that\s+|down\s+|:)?(.+)", t))
    if m:
        note = m.group(1).strip()
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        try:
            with open(NOTES_FILE, "a", encoding="utf-8") as f:
                f.write(f"[{stamp}] {note}\n")
            return {"reply": f"Noted, sir: “{note}”."}
        except Exception:
            return {"reply": "I could not write to the notes file, sir."}

    # ---------- fun & games ----------
    if re.search(r"\bcoin\b", t) and re.search(r"flip|toss", t):
        return {"reply": f"{random.choice(['Heads', 'Tails'])}, sir."}
    m = re.search(r"\broll\s+(?:a\s+|the\s+)?(?:(\d*)\s*d\s*(\d+)|(dice|die))", t)
    if m:
        count, sides = ((int(m.group(1) or 1), int(m.group(2)))
                        if m.group(2) else (1, 6))
        rolls = [random.randint(1, sides) for _ in range(count)]
        detail = f" ({', '.join(map(str, rolls))})" if count > 1 else ""
        return {"reply": f"You rolled {sum(rolls)}{detail}, sir."}
    m = re.search(r"random number(?: between (\d+) (?:and|to) (\d+))?", t)
    if m:
        lo, hi = int(m.group(1) or 1), int(m.group(2) or 100)
        if lo > hi:
            lo, hi = hi, lo
        return {"reply": f"{random.randint(lo, hi)}, sir."}
    if "password" in t and re.search(r"\b(?:generate|make|create|new|give|suggest|random)\b", t):
        n = re.search(r"(\d+)", t)
        n = max(8, min(64, int(n.group(1)))) if n else 16
        pool = string.ascii_letters + string.digits + "!@#$%^&*()-_=+?"
        pwd = "".join(random.SystemRandom().choice(pool) for _ in range(n))
        return {"reply": f"A {n}-character password, sir:  {pwd}"}
    if "rock paper scissors" in t:
        return {"reply": "Very well, sir — say “rock”, “paper”, or “scissors”."}
    if t in ("rock", "paper", "scissors"):
        beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
        mine = random.choice(list(beats))
        verdict = ("A draw, sir." if mine == t else
                   "I win, sir." if beats[mine] == t else "You win this round, sir.")
        return {"reply": f"I choose {mine}. {verdict}"}
    m = re.match(r"(?:ask the )?(?:magic )?8[\s-]?ball[:,]?\s*(.*)", t)
    if m:
        if not m.group(1):
            return {"reply": "Ask your question, sir, and the 8-ball shall answer."}
        return {"reply": f"{random.choice(EIGHT_BALL)}, sir."}

    # ---------- browser control: catches MANY phrasings, all local, zero API calls ----------
    m = (re.search(r"(?:open|launch|go\s+to|visit|take\s+me\s+to)\s+youtube\s+(?:and\s+)?"
                   r"(?:search|look\s?up|find|play|type|put)\s+(?:for\s+)?(.+)", t)
         or re.search(r"(?:search|look\s?up|find)\s+(.+?)\s+(?:on|in)\s+youtube", t)
         or re.search(r"play\s+(.+?)\s+on\s+youtube", t)
         or re.search(r"youtube\s+(?:and\s+)?(?:search|look\s?up|find)\s+(?:for\s+)?(.+)", t))
    if m:
        q = m.group(1).strip(" ?.")
        webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q))
        return {"reply": f"Searching YouTube for {q}, sir."}
    m = (re.search(r"(?:open|launch|go\s+to)\s+google\s+(?:and\s+)?(?:search|look\s?up|find)\s+(?:for\s+)?(.+)", t)
         or re.search(r"(?:search|look\s?up|find)\s+(.+?)\s+on\s+google", t)
         or re.search(r"^google\s+(.+)$", t))
    if m:
        q = m.group(1).strip(" ?.")
        reply = _api_lookup(f"Search the web for: {q}")
        if reply:
            return {"reply": reply}
        return None
    m = re.search(r"(?:open|launch|go\s+to)\s+spotify\s+(?:and\s+)?(?:search|play|find)\s+(?:for\s+)?(.+)", t)
    if m:
        q = m.group(1).strip(" ?.")
        webbrowser.open("https://open.spotify.com/search/" + urllib.parse.quote_plus(q))
        return {"reply": f"Searching Spotify for {q}, sir."}
    m = re.search(r"(?:open|launch|go\s+to)\s+([\w ]+?)\s+(?:and|then)\s+(?:search|look\s?up|find)\s+(?:for\s+)?(.+)", t)
    if m:
        site = m.group(1).strip()
        key = next((k for k in SITES if k == site or k in site), None)
        if key:
            q = m.group(2).strip(" ?.")
            reply = _api_lookup(f"Search the web for {q} on {key} ({SITES[key]})")
            if reply:
                return {"reply": reply}
            return None

    # ---------- e-mail (Formspree; asks for the user's gmail the FIRST time) ----------
    m = (re.search(r"e-?mail\s+(?:to\s+)?([\w\.\-\+]+@[\w\.\-]+)\s*[:,-]?\s*"
                   r"(?:saying|about|regarding|that\s+says|with|:|-)?\s*(.*)", t)
         or re.search(r"(?:send|write|draft|compose)\s+(?:an?\s+)?e-?mail\s+(?:to\s+)?(.+?)\s+"
                      r"(?:saying|about|regarding|that\s+says|with)\s+(.+)", t))
    if m and "@" in t:
        to = m.group(1).strip(" .")
        rest = (m.group(2) or "").strip()
        if "@" not in to:
            return {"reply": f"I need {to}'s e-mail address, sir — say "
                             f"“send email to name@address saying …”."}
        if not rest:
            return {"reply": "What shall the e-mail say, sir?"}
        if PROFILE.get("formspree_id"):
            return _needs_confirm(f"I am about to send that e-mail to {to}",
                                  lambda: _send_email(to, rest[:120], rest))
        return _send_email(to, rest[:120], rest)
    if re.fullmatch(r"(?:set\s?up|configure|change|update)\s+(?:my\s+)?e-?mail(?:\s+settings)?", t):
        return {"need_email_setup": True, "reply": "Opening your e-mail setup, sir."}

    # ---------- UI panels & library (the side panel opens when ASKED — never by itself) ----------
    if re.search(r"\b(?:task\s?panel|side\s?panel|execution\s?panel|logs?)\b", t) and \
            re.search(r"\b(?:open|show|hide|close|toggle|display)\b", t):
        want = "close" if re.search(r"\b(?:hide|close)\b", t) else "open"
        return {"reply": ("Very well, sir — opening the task panel." if want == "open"
                          else "Closing the task panel, sir."),
                "ui": {"action": "panel", "state": want}}
    if re.search(r"\b(?:settings|preferences)\b", t) and \
            re.search(r"\b(?:open|show|display)\b", t):
        return {"reply": "Opening the settings screen, sir.", "ui": {"action": "settings"}}
    if re.search(r"\b(?:library|apps?\s+(?:and|&)\s+files)\b", t) and \
            re.search(r"\b(?:open|show|display|list)\b", t):
        if not LIB["scanned"]:
            threading.Thread(target=scan_library, daemon=True).start()
            return {"reply": "Indexing your apps and files first, sir — one moment.",
                    "ui": {"action": "library"}}
        return {"reply": (f"I know {len(LIB['apps'])} apps and {len(LIB['files'])} files, sir. "
                          "Opening the library panel."), "ui": {"action": "library"}}
    if (re.search(r"\b(?:scan|index|refresh|fetch|update)\b", t) and
            re.search(r"\b(?:apps?|files|library)\b", t)) or \
            re.fullmatch(r"(?:fetch|scan|index|refresh|update)(?:\s+all)?(?:\s+my)?"
                         r"(?:\s+apps?\s+(?:and|&)\s+files|\s+files|\s+apps?|\s+library)?(?:\s+now)?", t):
        threading.Thread(target=scan_library, daemon=True).start()
        return {"reply": "Indexing your apps and files now, sir — give me a moment."}

    # ---------- Google search ----------
    m = re.search(r"^search(?:\s+for)?\s+(.+)$", t)
    if m and "youtube" not in t:
        q = m.group(1).strip(" ?.")
        reply = _api_lookup(f"Search the web for: {q}")
        if reply:
            return {"reply": reply}
        return None
    # ---------- open app / site / folder ----------
    m = re.match(r"^(?:open|launch|start|run)\s+(.+)$", t)
    if m:
        target = re.sub(r"^(?:my|the)\s+", "", m.group(1).strip(" ."))
        if re.search(r"\b(?:and|then)\b", target):
            return None                       # multi-step desktop task -> the AI agent
        if target in APPS:
            _launch(APPS[target]); return {"reply": f"Opening {target} for you, sir."}
        if target in SITES:
            webbrowser.open(SITES[target]); return {"reply": f"Opening {target}, sir."}
        if target in FOLDERS and os.path.isdir(FOLDERS[target]):
            os.startfile(FOLDERS[target]); return {"reply": f"Opening your {target} folder, sir."}
        if re.match(r"^[\w-]+\.(com|org|net|io|dev|ai|co)$", target):
            webbrowser.open("https://" + target); return {"reply": f"Opening {target}, sir."}
        # unknown target -> try the device library (every indexed app + file), then the AI agent
        opened = open_anything(target)
        if opened:
            return {"reply": opened}
        if LIB["scanning"]:
            return {"reply": "I am still indexing your apps and files, sir — ask me again in a moment."}
        return None  # unknown target -> hand to the AI agent

    # ---------- translation (needs internet, no AI key) ----------
    m = re.search(r"\btranslate\s+(.+?)\s+(?:to|into)\s+([a-z]+)\b", t)
    if m:
        code = LANGS.get(m.group(2))
        if not code:
            return {"reply": f"I do not have {m.group(2)} in my language modules yet, sir."}
        if not has_internet():
            return {"reply": "Translation needs an internet connection, sir."}
        try:
            url = ("https://api.mymemory.translated.net/get?q=" + urllib.parse.quote(m.group(1))
                   + f"&langpair=en|{code}")
            j = json.load(urllib.request.urlopen(url, timeout=8))
            return {"reply": f"In {m.group(2)}, sir: “{j['responseData']['translatedText']}”."}
        except Exception:
            return {"reply": "The translation service is not responding, sir."}

    # ---------- unit / currency / temperature conversion ----------
    m = re.search(r"\b(?:convert|how many)\s+([\d.,]+)?\s*([a-z ]+?)\s+"
                  r"(?:to|in|into)\s+(?:an?\s+)?([a-z ]+)", t)
    if m:
        value = float(m.group(1).replace(",", "")) if m.group(1) else 1.0
        u_from = m.group(2).strip()
        u_to = re.sub(r"\s+(?:please|now)$", "", m.group(3).strip()).strip()
        result = _convert(value, u_from, u_to)
        if result is not None:
            return {"reply": f"{value:g} {u_from} is {result:g} {u_to}, sir."}
        u_from, u_to = _CURRENCY_ALIAS.get(u_from, u_from), _CURRENCY_ALIAS.get(u_to, u_to)
        if re.fullmatch(r"[a-z]{3}", u_from) and re.fullmatch(r"[a-z]{3}", u_to):
            return {"reply": _currency(value, u_from, u_to)}
        return None  # unknown conversion -> let the AI take it

    # ---------- dictionary ----------
    m = (re.search(r"\bdefine\s+([\w'-]+)", t)
         or re.search(r"definition of\s+([\w'-]+)", t)
         or re.search(r"meaning of\s+([\w'-]+)", t)
         or re.search(r"what does\s+([\w'-]+)\s+mean", t))
    if m:
        return {"reply": _define(m.group(1))}

    # ---------- simple math ----------
    m = re.match(r"(?:what(?:'s| is)\s+)?(\d+(?:\.\d+)?)\s*%\s*of\s+(\d+(?:\.\d+)?)", t)
    if m:
        return {"reply": f"That would be {float(m.group(1)) * float(m.group(2)) / 100:g}, sir."}
    m = re.match(r"(?:what(?:'s| is)\s+)?(?:the\s+)?square root of\s+([\d.]+)", t)
    if m:
        v = float(m.group(1))
        return {"reply": f"The square root of {v:g} is {math.sqrt(v):g}, sir."}
    m = re.match(r"^(?:what(?:'s| is)\s+)?([\d\s\.\+\-\*/x\(\)%]+)$", t)
    if m and re.search(r"\d", m.group(1)) and re.search(r"[\+\-\*/x]", m.group(1)):
        try:
            val = eval(m.group(1).replace("x", "*"), {"__builtins__": {}}, {})
            return {"reply": f"That would be {val:g}, sir."}
        except Exception:
            return None

    # ---------- news (before wiki so "what is the news" lands here) ----------
    if re.search(r"\b(?:news|headlines)\b", t) and not _actionful(t):
        return {"reply": _news()}

    # ---------- knowledge lookup: use the configured API, never a hard-wired site ----------
    m = (re.match(r"(?:who|what|where|when)\s+(?:is|are|was|were)\s+(.+)", t)
         or re.match(r"tell me about\s+(.+)", t))
    if m and not _actionful(t) and m.group(1).strip() not in ("you", "u", "it", "that", "this", "they", "there"):
        query = m.group(0).strip()
        reply = _api_lookup(query)
        if reply:
            return {"reply": reply}
        return None

    return None
