"""
thursday_log.py - structured, rotating file logging for the whole app.

Logs go to %LOCALAPPDATA%\\Thursday\\logs\\thursday.log (5 x 1 MB, rolling).
Import get_logger() anywhere; errors that used to be swallowed by
`except Exception: pass` should call logger.exception(...) instead.
"""
import logging
import logging.handlers
import os

_LOGGERS = {}
_CONFIGURED = False


def log_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".thursday")
    return os.path.join(base, "Thursday", "logs")


def log_path() -> str:
    return os.path.join(log_dir(), "thursday.log")


def _configure() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    _CONFIGURED = True
    root = logging.getLogger("thursday")
    root.setLevel(logging.INFO)
    root.propagate = False
    try:
        os.makedirs(log_dir(), exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            log_path(), maxBytes=1_000_000, backupCount=5, encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
        root.addHandler(handler)
    except Exception:
        root.addHandler(logging.NullHandler())


def get_logger(name: str = "app") -> logging.Logger:
    _configure()
    if name not in _LOGGERS:
        _LOGGERS[name] = logging.getLogger("thursday." + name)
    return _LOGGERS[name]
