"""
intent.py — decides whether a line you typed / said is CHAT or a desktop COMMAND.

Decision order (first match wins):
  1. forced mode        UI selector set to CHAT or COMMAND
  2. explicit prefix    "chat: ..." / "ask: ..."   or   "do: ..." / "cmd: ..."
  3. rules              fast, offline, free
  4. LLM tie-break      only for genuinely ambiguous lines ("write a poem", "start a timer")
  5. default -> CHAT    a wrong CHAT costs you one retry; a wrong COMMAND moves your mouse.

classify() returns:  {"mode": "chat"|"command", "text": cleaned_text, "via": ..., "reason": ...}
preview()  is the same without the LLM step; mode is None when only the LLM could decide.
"""
import re

CHAT, COMMAND = "chat", "command"

# ------------------------------------------------------------------ explicit overrides
_PREFIX_CMD  = re.compile(r"^\s*(?:/(?:do|cmd|command)\b[\s:]*|(?:do|cmd|command)\s*:\s*)", re.I)
_PREFIX_CHAT = re.compile(r"^\s*(?:/(?:chat|ask)\b[\s:]*|(?:chat|ask)\s*:\s*)", re.I)

# ------------------------------------------------------------------ phrasing we strip first
_LEAD = re.compile(r"^\s*(?:(?:hey|ok|okay|yo|hi)\s+)?(?:Thursday\s*[,.:;!\-]*\s*)?", re.I)
_POLITE = re.compile(
    r"^(?:(?:please|kindly)\s+)?"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?"
    r"|i\s+(?:want|need)\s+you\s+to\s+"
    r"|i(?:'d|\s+would)\s+like\s+you\s+to\s+"
    r"|i\s+(?:want|need)\s+to\s+"
    r"|go\s+ahead\s+and\s+"
    r"|let'?s\s+)?"
    r"(?:(?:please|kindly)\s+)?", re.I)

# ------------------------------------------------------------------ vocabulary
# Needs the screen -> desktop agent, even though it is phrased as a question.
_SCREEN_Q = re.compile(
    r"\b(?:on|at|in)\s+(?:my|the)\s+screen\b|\bmy\s+screen\b|"
    r"\bwhat(?:'s|\s+is)\s+(?:this|that)\s+(?:window|page|app|website|error)\b|"
    r"\bread\s+(?:this|the)\s+(?:page|screen|window)\b", re.I)

# Conversation: questions, requests for information/opinions, small talk.
_CHAT_START = re.compile(
    r"^(?:what|what's|whats|who|who's|whose|why|when|where|which|how|is|are|was|were|am|"
    r"do|does|did|should|shall|have|has|had|will|would|could|can|"
    r"tell me|explain|describe|define|summari[sz]e|translate|recommend|suggest|compare|"
    r"give me|teach me|help me understand|remind me|thank|thanks|hello|hi|hey|"
    r"good (?:morning|afternoon|evening|night)|goodbye|bye|nice|great|cool|awesome|wow|"
    r"joke|story|poem|sing|i (?:think|feel|am|was|like|love|hate|wonder)|my name)\b", re.I)

# Verbs that essentially always mean "operate the computer".
_STRONG = re.compile(
    r"^(?:open|launch|close|minimi[sz]e|maximi[sz]e|restore|click|double[- ]?click|right[- ]?click|"
    r"press|hit|scroll|drag|switch to|go to|navigate to|take a screenshot|screenshot|"
    r"shut ?down|restart|reboot|lock|log ?in|log ?out|sign ?in|sign ?out|download|install|"
    r"uninstall|play|pause|mute|unmute|turn (?:on|off|up|down)|kill|quit|exit|snap|focus|"
    r"select|copy|paste|refresh|reload|zoom)\b", re.I)

# Verbs that could be either ("write a poem" vs "write hello in notepad").
_WEAK = re.compile(
    r"^(?:write|type|enter|search|google|look up|find|start|run|create|make|new|show|send|save|"
    r"add|put|set|change|edit|check|fill|watch|listen|read|browse|visit|call|message|email|text)\b", re.I)

# Named apps / sites. Deliberately strict: "mouse", "screen", "tab" are not here because
# "write a story about a mouse" must stay a chat.
_APPS = re.compile(
    r"\b(?:notepad|calculator|calc|paint|wordpad|ms word|microsoft word|excel|powerpoint|outlook|"
    r"teams|zoom|spotify|vlc|discord|whatsapp|telegram|slack|chrome|edge|firefox|brave|opera|"
    r"browser|file explorer|explorer|folder|downloads|desktop|taskbar|start menu|cmd|terminal|"
    r"powershell|control panel|task manager|vs ?code|visual studio|pycharm|youtube|google|gmail|"
    r"facebook|instagram|twitter|linkedin|github|amazon|netflix|reddit|wikipedia|website|"
    r"https?://|\w+\.(?:com|org|net|io|tz))\b", re.I)

_CHAIN_STRONG = re.compile(
    r"\b(?:and|then|,)\s*(?:then\s+)?(?:open|click|press|hit|scroll|close|switch|go to|navigate)\b", re.I)


def _strip(text):
    core = _LEAD.sub("", text, count=1)
    core = _POLITE.sub("", core, count=1)
    return core.strip()


def _rules(text):
    """Return (mode|None, reason). None = rules can't tell."""
    core = _strip(text)
    if not core:
        return CHAT, "greeting"
    low = core.lower()

    if _SCREEN_Q.search(low):
        return COMMAND, "needs to look at your screen"
    if _CHAT_START.match(low):
        return CHAT, "question / conversation"
    if _STRONG.match(low):
        return COMMAND, "action verb"
    if _WEAK.match(low):
        if _APPS.search(low):
            return COMMAND, "action + app/site"
        if _CHAIN_STRONG.search(low):
            return COMMAND, "action chain"
        return None, "ambiguous verb"
    if _APPS.search(low) and len(low.split()) <= 4:
        return None, "bare app name"
    if low.endswith("?"):
        return CHAT, "question"
    return CHAT, "no action verb"


def classify(text, llm=None, forced=None):
    """forced: 'chat' | 'command' | 'auto'/None.  llm: callable(text)->'chat'|'command'|None."""
    text = (text or "").strip()

    if forced in (CHAT, COMMAND):
        clean = _PREFIX_CMD.sub("", _PREFIX_CHAT.sub("", text, 1), 1).strip() or text
        return {"mode": forced, "text": clean, "via": "forced", "reason": "mode selector"}

    m = _PREFIX_CMD.match(text)
    if m:
        return {"mode": COMMAND, "text": text[m.end():].strip(), "via": "prefix", "reason": "'do:' prefix"}
    m = _PREFIX_CHAT.match(text)
    if m:
        return {"mode": CHAT, "text": text[m.end():].strip(), "via": "prefix", "reason": "'chat:' prefix"}

    mode, reason = _rules(text)
    if mode:
        return {"mode": mode, "text": text, "via": "rules", "reason": reason}

    if llm:
        try:
            verdict = llm(text)
        except Exception:
            verdict = None
        if verdict in (CHAT, COMMAND):
            return {"mode": verdict, "text": text, "via": "llm", "reason": f"{reason}; AI decided"}

    return {"mode": CHAT, "text": text, "via": "default",
            "reason": f"{reason}; defaulting to chat"}


def preview(text, forced=None):
    """Instant, offline guess for the UI badge. mode is None if only the LLM could decide."""
    text = (text or "").strip()
    if not text:
        return {"mode": None, "via": "empty", "reason": ""}
    if forced in (CHAT, COMMAND):
        return {"mode": forced, "via": "forced", "reason": "mode selector"}
    if _PREFIX_CMD.match(text):
        return {"mode": COMMAND, "via": "prefix", "reason": "'do:' prefix"}
    if _PREFIX_CHAT.match(text):
        return {"mode": CHAT, "via": "prefix", "reason": "'chat:' prefix"}
    mode, reason = _rules(text)
    return {"mode": mode, "via": "rules" if mode else "undecided", "reason": reason}


LLM_SYSTEM = (
    "You route messages for a voice assistant that can either CHAT (answer questions, converse, "
    "write text such as poems, emails or code inside its reply) or run a desktop COMMAND "
    "(physically operate the user's Windows PC: open or close apps, click, type into an app, "
    "browse to a site, search in the browser, control media or volume). "
    "If the user wants information, an explanation, an opinion, or text written in the reply, it is CHAT. "
    "It is COMMAND only if the computer itself must be operated. "
    "Reply with exactly one word: CHAT or COMMAND."
)


def parse_llm_verdict(reply):
    """Turn a model reply into 'chat' | 'command' | None."""
    r = (reply or "").upper()
    has_c, has_h = "COMMAND" in r, "CHAT" in r
    if has_c and not has_h:
        return COMMAND
    if has_h and not has_c:
        return CHAT
    return None