"""Tests for secret handling: DPAPI roundtrip, masking, atomic writes."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import secret_store


def test_protect_unprotect_roundtrip():
    original = {"groq_key": "gsk_super_secret_value", "theme": "arc", "empty_key": ""}
    stored = secret_store.protect_settings(original)
    assert stored["groq_key"] != original["groq_key"]
    assert stored["theme"] == "arc"
    assert stored["empty_key"] == ""
    if secret_store.IS_WIN:
        assert stored["groq_key"].startswith(secret_store.PREFIX)
    assert secret_store.unprotect_settings(stored) == original


def test_protect_is_idempotent():
    once = secret_store.protect_settings({"openai_key": "sk-abc123"})
    twice = secret_store.protect_settings(once)
    assert once == twice


def test_mask_settings_hides_secrets():
    masked = secret_store.mask_settings({
        "groq_key": "gsk_123", "formspree_id": "form-42",
        "local_api_key": "local", "user_name": "Bence", "model": "local:qwen"})
    for name in ("groq_key", "formspree_id", "local_api_key"):
        assert masked[name] == secret_store.MASK
    assert masked["user_name"] == "Bence"
    assert masked["model"] == "local:qwen"


def test_empty_secrets_stay_empty():
    assert secret_store.mask_settings({"groq_key": ""})["groq_key"] == ""


def test_is_mask():
    assert secret_store.is_mask(secret_store.MASK)
    assert not secret_store.is_mask("real-key")


def test_atomic_write_json(tmp_path):
    target = tmp_path / "settings.json"
    secret_store.atomic_write_json(str(target), {"a": 1})
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}
    assert not (tmp_path / "settings.json.tmp").exists()
    secret_store.atomic_write_json(str(target), {"a": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 2}


def test_secret_field_detection():
    for name in ("groq_key", "formspree_id", "api_token", "local_api_key"):
        assert secret_store.is_secret_field(name), name
    for name in ("theme", "model", "user_name", "steps"):
        assert not secret_store.is_secret_field(name), name
