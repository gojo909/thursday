"""Tests for provider plumbing that can be checked without a network or a model."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


def test_post_with_retry_recovers_from_transient_status(monkeypatch):
    responses = [FakeResponse(500), FakeResponse(503), FakeResponse(200)]
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append(url)
        return responses.pop(0)

    monkeypatch.setattr(agent.requests, "post", fake_post)
    monkeypatch.setattr(agent.time, "sleep", lambda _s: None)
    r = agent._post_with_retry("http://example", json_body={})
    assert r.status_code == 200
    assert len(calls) == 3


def test_post_with_retry_retries_connection_errors(monkeypatch):
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append(url)
        if len(calls) == 1:
            raise agent.requests.ConnectionError("boom")
        return FakeResponse(200)

    monkeypatch.setattr(agent.requests, "post", fake_post)
    monkeypatch.setattr(agent.time, "sleep", lambda _s: None)
    assert agent._post_with_retry("http://example", json_body={}).status_code == 200
    assert len(calls) == 2


def test_post_with_retry_returns_final_transient_response(monkeypatch):
    monkeypatch.setattr(agent.requests, "post", lambda *a, **k: FakeResponse(503))
    monkeypatch.setattr(agent.time, "sleep", lambda _s: None)
    assert agent._post_with_retry("http://example", json_body={}, attempts=2).status_code == 503


def test_post_with_retry_raises_when_every_attempt_fails(monkeypatch):
    def fake_post(*_a, **_k):
        raise agent.requests.ConnectionError("down")

    monkeypatch.setattr(agent.requests, "post", fake_post)
    monkeypatch.setattr(agent.time, "sleep", lambda _s: None)
    with pytest.raises(agent.requests.ConnectionError):
        agent._post_with_retry("http://example", json_body={}, attempts=2)


def test_does_not_retry_a_400(monkeypatch):
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append(url)
        return FakeResponse(400)

    monkeypatch.setattr(agent.requests, "post", fake_post)
    assert agent._post_with_retry("http://example", json_body={}).status_code == 400
    assert len(calls) == 1


def test_local_root_strips_v1():
    assert agent._local_root("http://127.0.0.1:11434/v1/chat/completions") == "http://127.0.0.1:11434"
    assert agent._local_root("http://127.0.0.1:1234/v1") == "http://127.0.0.1:1234"


def test_refresh_local_models_discovers_every_installed_model(monkeypatch):
    saved = {k: list(v) if isinstance(v, list) else v
             for k, v in (("models", agent.LOCAL_MODELS), ("all", agent.ALL_MODELS),
                          ("model", agent.LOCAL_MODEL), ("root", dict(agent.OPENAI_ROOT)),
                          ("keys", dict(agent.KEYS)))}
    try:
        class R:
            status_code = 200

            def json(self):
                return {"models": [{"name": "qwen3:4b"}, {"name": "llama3.2:3b"}]}

        monkeypatch.setattr(agent.requests, "get", lambda url, timeout=None: R())
        agent.OPENAI_ROOT["local"] = "http://127.0.0.1:11434/v1/chat/completions"
        agent.LOCAL_MODEL = "qwen3:4b"
        names = agent.refresh_local_models()
        assert names == ["qwen3:4b", "llama3.2:3b"]
        assert "local:llama3.2:3b" in agent.ALL_MODELS
    finally:
        agent.LOCAL_MODELS[:] = saved["models"]
        agent.ALL_MODELS[:] = saved["all"]
        agent.LOCAL_MODEL = saved["model"]
        agent.OPENAI_ROOT.clear(); agent.OPENAI_ROOT.update(saved["root"])
        agent.KEYS.clear(); agent.KEYS.update(saved["keys"])


def test_openai_param_rules():
    assert agent._openai_allows_custom_params("openai", "gpt-5") is False
    assert agent._openai_allows_custom_params("openai", "o3-mini") is False
    assert agent._openai_allows_custom_params("openai", "gpt-4o") is True
    assert agent._openai_allows_custom_params("groq", "llama-3.3-70b-versatile") is True
    assert agent._openai_allows_custom_params("local", "qwen3:4b") is True


def test_destructive_flagging():
    assert agent.flagged("type_text", {"text": "please delete this file"})
    assert agent.flagged("hotkey", {"keys": "ctrl+shift+delete"})
    assert agent.flagged("press_key", {"key": "delete"})
    assert not agent.flagged("press_key", {"key": "enter"})
    assert not agent.flagged("click", {"x": 10, "y": 10})
