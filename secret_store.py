"""
secret_store.py - keep provider API keys out of plaintext settings.json.

On Windows, secrets are encrypted with DPAPI (CryptProtectData), which ties the
ciphertext to the current Windows user account - another user or another machine
cannot decrypt it.  Elsewhere the values are stored as-is (this app targets
Windows).  Also provides atomic JSON writes so a crash can never corrupt
settings.json, and a masking helper for anything sent to the UI or logs.

No third-party dependencies: DPAPI goes through ctypes.
"""
import base64
import json
import os
import re

PREFIX = "dpapi:"
MASK = "••••••••"
IS_WIN = os.name == "nt"

# Any settings field that may hold a credential.
SECRET_FIELD = re.compile(r"(?:^|_)key$|(?:^|_)token$|api_token$|formspree_id$", re.I)


def is_secret_field(name: str) -> bool:
    return bool(SECRET_FIELD.search(str(name or "")))


# ────────────────────────────────────────────── Windows DPAPI
if IS_WIN:
    import ctypes
    from ctypes import wintypes

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32
    _BLOB_P = ctypes.POINTER(_DATA_BLOB)
    _ARGS = [_BLOB_P, wintypes.LPCWSTR, _BLOB_P, ctypes.c_void_p,
             ctypes.c_void_p, wintypes.DWORD, _BLOB_P]
    _crypt32.CryptProtectData.argtypes = _ARGS
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = _ARGS
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p

    def _dpapi(protect: bool, data: bytes):
        """Encrypt/decrypt bytes for the current Windows user. None on failure."""
        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = _DATA_BLOB()
        fn = _crypt32.CryptProtectData if protect else _crypt32.CryptUnprotectData
        ok = fn(ctypes.byref(blob_in), None, None, None, None, 0x1,  # UI_FORBIDDEN
                ctypes.byref(blob_out))
        if not ok:
            return None
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            _kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))
else:
    def _dpapi(protect: bool, data: bytes):
        return data


# ────────────────────────────────────────────── settings helpers
def protect_settings(values: dict) -> dict:
    """Return a copy with credential fields encrypted for storage."""
    out = dict(values or {})
    for name, value in list(out.items()):
        if not is_secret_field(name) or not isinstance(value, str) or not value:
            continue
        if value.startswith(PREFIX):
            continue
        encrypted = _dpapi(True, value.encode("utf-8"))
        if encrypted:
            out[name] = PREFIX + base64.b64encode(encrypted).decode("ascii")
    return out


def unprotect_settings(values: dict) -> dict:
    """Return a copy with stored credentials decrypted for use in memory."""
    out = dict(values or {})
    for name, value in list(out.items()):
        if not (isinstance(value, str) and value.startswith(PREFIX)):
            continue
        try:
            raw = base64.b64decode(value[len(PREFIX):])
        except Exception:
            out[name] = ""
            continue
        decrypted = _dpapi(False, raw)
        if decrypted is None:
            # Different Windows user / machine: the ciphertext is unreadable.
            print(f"[secrets] {name} could not be decrypted on this account - re-enter it in Settings")
            out[name] = ""
        else:
            out[name] = decrypted.decode("utf-8", "replace")
    return out


def mask_settings(values: dict) -> dict:
    """Return a copy safe to send to the UI or write to a log."""
    out = dict(values or {})
    for name, value in out.items():
        if is_secret_field(name) and isinstance(value, str) and value:
            out[name] = MASK
    return out


def is_mask(value) -> bool:
    return isinstance(value, str) and value == MASK


def atomic_write_json(path: str, obj, indent: int = 2) -> None:
    """Write JSON to a temp file in the same folder, fsync, then atomically replace."""
    folder = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=indent, ensure_ascii=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def atomic_write_text(path: str, text: str) -> None:
    folder = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
