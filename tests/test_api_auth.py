"""Integration tests for the local HTTP API: token, Host, Origin and body limits."""
import http.server
import json
import os
import sys
import threading

import pytest
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import secret_store
import server


@pytest.fixture(scope="module")
def live():
    """Run the real Handler on a random port against the real server globals."""
    saved_greet = server.greet_once
    server.greet_once = lambda: "test greeting"
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield port
    finally:
        httpd.shutdown()
        httpd.server_close()
        server.greet_once = saved_greet


def url(port, path):
    return f"http://127.0.0.1:{port}{path}"


def auth():
    return {"X-Thursday-Token": server.API_TOKEN}


def test_ui_page_is_served_with_the_token(live):
    r = requests.get(url(live, "/"), timeout=5)
    assert r.status_code == 200
    assert 'meta name="thursday-token"' in r.text
    assert server.API_TOKEN in r.text


def test_api_get_requires_token(live):
    assert requests.get(url(live, "/api/ping"), timeout=5).status_code == 401


def test_api_get_rejects_wrong_token(live):
    r = requests.get(url(live, "/api/ping"),
                     headers={"X-Thursday-Token": "wrong"}, timeout=5)
    assert r.status_code == 401


def test_ping_works_with_token_and_masks_secrets(live, monkeypatch):
    monkeypatch.setitem(server.SETTINGS, "groq_key", "gsk_really_secret")
    r = requests.get(url(live, "/api/ping"), headers=auth(), timeout=5)
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    assert data["settings"]["groq_key"] == secret_store.MASK
    assert "gsk_really_secret" not in json.dumps(data)


def test_host_header_is_validated(live):
    headers = dict(auth(), Host="evil.example")
    r = requests.get(url(live, "/api/ping"), headers=headers, timeout=5)
    assert r.status_code == 403


def test_post_requires_token(live):
    r = requests.post(url(live, "/api/stop"), json={}, timeout=5)
    assert r.status_code == 401


def test_post_requires_json_content_type(live):
    r = requests.post(url(live, "/api/stop"), headers=auth(),
                      data="hello", timeout=5)
    assert r.status_code == 415


def test_post_rejects_cross_origin(live):
    headers = dict(auth(), Origin="http://evil.example",
                   **{"Content-Type": "application/json"})
    r = requests.post(url(live, "/api/stop"), headers=headers, json={}, timeout=5)
    assert r.status_code == 403


def test_post_rejects_cross_site_fetch_metadata(live):
    headers = dict(auth(), **{"Content-Type": "application/json",
                              "Sec-Fetch-Site": "cross-site"})
    r = requests.post(url(live, "/api/stop"), headers=headers, json={}, timeout=5)
    assert r.status_code == 403


def test_post_accepts_same_origin_json(live):
    headers = dict(auth(), Origin=f"http://127.0.0.1:{live}",
                   **{"Content-Type": "application/json"})
    r = requests.post(url(live, "/api/stop"), headers=headers, json={}, timeout=5)
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_bad_json_body_is_rejected(live):
    headers = dict(auth(), **{"Content-Type": "application/json"})
    r = requests.post(url(live, "/api/stop"), headers=headers,
                      data="{not json", timeout=5)
    assert r.status_code == 400


def test_masked_key_is_not_written_back(live, monkeypatch):
    monkeypatch.setattr(server, "save_settings", lambda s: True)
    monkeypatch.setitem(server.SETTINGS, "groq_key", "gsk_real")
    r = requests.post(url(live, "/api/settings"),
                      headers=dict(auth(), **{"Content-Type": "application/json"}),
                      json={"groq_key": secret_store.MASK}, timeout=5)
    assert r.status_code == 200
    assert server.SETTINGS["groq_key"] == "gsk_real"


def test_screenshots_never_enter_the_event_ring(live):
    server.emit("shot", b64="AAAAscreenshotpayload")
    r = requests.get(url(live, "/api/poll?after=0"), headers=auth(), timeout=5)
    payload = json.dumps(r.json())
    assert "AAAAscreenshotpayload" not in payload

    frame = requests.get(url(live, "/api/frame"), headers=auth(), timeout=5).json()
    assert frame["b64"] == "AAAAscreenshotpayload"


def test_diagnostics_endpoint(live):
    r = requests.get(url(live, "/api/diagnostics"), headers=auth(), timeout=10)
    assert r.status_code == 200
    data = r.json()
    assert "log_path" in data and "providers" in data


def test_unknown_api_endpoint(live):
    r = requests.get(url(live, "/api/nope"), headers=auth(), timeout=5)
    assert r.status_code == 404


def test_history_clear(live, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "HISTORY_PATH", str(tmp_path / "chat_history.json"))
    with server.HISTORY_LOCK:
        saved = list(server.HISTORY)
        server.HISTORY[:] = [("user", "hello")]
    try:
        r = requests.post(url(live, "/api/history/clear"),
                          headers=dict(auth(), **{"Content-Type": "application/json"}),
                          json={}, timeout=5)
        assert r.status_code == 200
        assert server.HISTORY == []
    finally:
        with server.HISTORY_LOCK:
            server.HISTORY[:] = saved

def test_island_layout_endpoint(live):
    headers = dict(auth(), **{"Content-Type": "application/json"})
    r = requests.post(url(live, "/api/island/layout"), headers=headers,
                      json={"state": "expanded"}, timeout=5)
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert r.json()["state"] == "expanded"
    r = requests.post(url(live, "/api/island/layout"), headers=headers,
                      json={"state": "bogus"}, timeout=5)
    assert r.json()["state"] == "collapsed"
