"""Regression tests for the Dynamic Island backend contract."""
import http.server
import os
import sys
import threading

import pytest
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server


@pytest.fixture(scope="module")
def live():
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


def auth():
    return {"X-Thursday-Token": server.API_TOKEN,
            "Content-Type": "application/json"}


def _last_event_id(port):
    r = requests.get(f"http://127.0.0.1:{port}/api/poll?after=0",
                     headers=auth(), timeout=5)
    return r.json()["last"]


def _events_after(port, event_id):
    r = requests.get(f"http://127.0.0.1:{port}/api/poll?after={event_id}",
                     headers=auth(), timeout=5)
    return r.json()["events"]


def test_island_layout_accepts_animate_flag(live):
    r = requests.post(f"http://127.0.0.1:{live}/api/island/layout", headers=auth(),
                      json={"state": "expanded", "animate": False}, timeout=5)
    body = r.json()
    assert r.status_code == 200 and body["ok"] is True
    assert body["state"] == "expanded" and body["size"] == [380, 360]
    r = requests.post(f"http://127.0.0.1:{live}/api/island/layout", headers=auth(),
                      json={"state": "collapsed", "animate": True}, timeout=5)
    body = r.json()
    assert body["ok"] is True and body["state"] == "collapsed"
    assert body["size"] == [320, 8]


def test_pin_setting_broadcasts_only_when_it_changes(live, monkeypatch):
    monkeypatch.setitem(server.SETTINGS, "island_pinned", False)
    monkeypatch.setattr(server, "save_settings", lambda s: True)

    # Saving the same value must not broadcast anything (no feedback loop).
    last = _last_event_id(live)
    r = requests.post(f"http://127.0.0.1:{live}/api/settings", headers=auth(),
                      json={"island_pinned": False}, timeout=5)
    assert r.status_code == 200
    ui_events = [e for e in _events_after(live, last) if e["kind"] == "island_ui"]
    assert ui_events == []

    # Turning pin on broadcasts exactly once.
    last = _last_event_id(live)
    requests.post(f"http://127.0.0.1:{live}/api/settings", headers=auth(),
                  json={"island_pinned": True}, timeout=5)
    ui_events = [e for e in _events_after(live, last) if e["kind"] == "island_ui"]
    assert [(e["action"], e["on"]) for e in ui_events] == [("pin", True)]

    # Re-saving true is a no-op; turning it off only announces the pin change,
    # never an extra collapse (hover-out/close decides when it hides).
    last = _last_event_id(live)
    requests.post(f"http://127.0.0.1:{live}/api/settings", headers=auth(),
                  json={"island_pinned": True}, timeout=5)
    assert [e for e in _events_after(live, last) if e["kind"] == "island_ui"] == []

    last = _last_event_id(live)
    requests.post(f"http://127.0.0.1:{live}/api/settings", headers=auth(),
                  json={"island_pinned": False}, timeout=5)
    ui_events = [e for e in _events_after(live, last) if e["kind"] == "island_ui"]
    assert [(e["action"], e["on"]) for e in ui_events] == [("pin", False)]


def test_island_dismiss_unpins_and_latches_hidden(live, monkeypatch):
    monkeypatch.setitem(server.SETTINGS, "island_pinned", True)
    monkeypatch.setitem(server.ISLAND_STATE, "dismissed", False)
    monkeypatch.setattr(server, "save_settings", lambda s: True)
    last = _last_event_id(live)
    r = requests.post(f"http://127.0.0.1:{live}/api/island/dismiss",
                      headers=auth(), json={}, timeout=5)
    body = r.json()
    assert r.status_code == 200 and body == {"ok": True, "pinned": False}
    assert server.SETTINGS["island_pinned"] is False
    assert server.ISLAND_STATE["dismissed"] is True
    ui_events = [e for e in _events_after(live, last) if e["kind"] == "island_ui"]
    assert [(e["action"], e.get("on")) for e in ui_events] == [("pin", False), ("collapse", None)]


def test_hover_trigger_hotspot_geometry():
    # 2560 px wide screen at 150 % scaling -> 320x8 logical hotspot = 480x12 px.
    hit = server._island_trigger_hit
    scale, width = 1.5, 2560
    assert hit(1280, 0, width, scale) is True
    assert hit(1280, 11, width, scale) is True
    assert hit(1280, 12, width, scale) is False
    assert hit(1280, -1, width, scale) is False
    assert hit(1040, 5, width, scale) is True
    assert hit(1039, 5, width, scale) is False
    assert hit(1520, 5, width, scale) is True
    assert hit(1521, 5, width, scale) is False
    # 1920 px screen at 100 %.
    assert hit(960, 7, 1920, 1.0) is True
    assert hit(960, 8, 1920, 1.0) is False
    assert hit(800, 3, 1920, 1.0) is True
    assert hit(799, 3, 1920, 1.0) is False


def test_theme_change_is_broadcast_and_paints_island_page(live, monkeypatch):
    monkeypatch.setitem(server.SETTINGS, "theme", "arc")
    monkeypatch.setattr(server, "save_settings", lambda s: True)
    last = _last_event_id(live)
    requests.post(f"http://127.0.0.1:{live}/api/settings", headers=auth(),
                  json={"theme": "carbon"}, timeout=5)
    theme_events = [e for e in _events_after(live, last) if e["kind"] == "theme"]
    assert theme_events and theme_events[-1]["theme"] == "carbon"
    page = requests.get(f"http://127.0.0.1:{live}/island", timeout=5).text
    assert '<body data-theme="carbon">' in page
    assert 'meta name="thursday-token"' in page


def test_ping_reports_runtime_island_state(live, monkeypatch):
    monkeypatch.setitem(server.BUSY, "flag", True)
    data = requests.get(f"http://127.0.0.1:{live}/api/ping",
                        headers=auth(), timeout=5).json()
    assert data["busy"] is True
    assert set(data["island"]) == {"shown", "layout"}
