"""Unit tests for the offline brain: routing priority and reminder parsing."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import local_brain


def test_plain_time_question_answers():
    reply = local_brain.try_local("what time is it")
    assert reply and "It is" in reply["reply"]


def test_action_chain_is_not_hijacked_by_the_clock():
    # Regression: this used to answer with the current time and never open Notepad.
    assert local_brain.try_local("open notepad and type the time") is None


def test_leading_type_verb_is_not_hijacked_by_the_date():
    assert local_brain.try_local("type today's date into notepad") is None


def test_chain_with_screenshot_does_not_take_a_screenshot():
    # Must not invoke PowerShell screen capture as a side effect of matching.
    assert local_brain.try_local("screenshot and open paint") is None


def test_joke_still_answers():
    reply = local_brain.try_local("tell me a joke")
    assert reply and reply["reply"] in local_brain.JOKES


def test_unit_conversion():
    reply = local_brain.try_local("convert 5 km to miles")
    assert reply and "miles" in reply["reply"]


def test_math():
    assert "4" in local_brain.try_local("2 + 2")["reply"]


def test_unknown_line_falls_through_to_ai():
    assert local_brain.try_local("summarise the treaty of westphalia in one line") is None


# ---- reminder parsing (pure function, no timers started) ----
NOW = datetime.datetime(2026, 12, 9, 14, 30)   # a Wednesday


def test_parse_relative_when():
    assert local_brain._parse_when("remind me in 10 minutes", NOW) == NOW + datetime.timedelta(minutes=10)


def test_parse_absolute_time_today_or_tomorrow():
    # 09:00 already passed at 14:30 -> tomorrow 09:00
    assert local_brain._parse_when("remind me to stretch at 9", NOW) == \
        datetime.datetime(2026, 12, 10, 9, 0)


def test_parse_pm():
    assert local_brain._parse_when("remind me at 6:30 pm", NOW) == \
        datetime.datetime(2026, 12, 9, 18, 30)


def test_parse_tomorrow_at():
    assert local_brain._parse_when("remind me tomorrow at 9", NOW) == \
        datetime.datetime(2026, 12, 10, 9, 0)


def test_parse_weekday():
    # Next Friday from Wednesday = 2026-12-11
    assert local_brain._parse_when("remind me on friday at 10", NOW) == \
        datetime.datetime(2026, 12, 11, 10, 0)


def test_parse_nonsense_when():
    assert local_brain._parse_when("remind me to call mum", NOW) is None


# ---- destructive-action confirmation gate ----
def _reset_confirm():
    local_brain._CONFIRM.update(action=None, label="", until=0.0)
    local_brain.set_profile({"allow_destructive": False})


def test_shutdown_asks_first_then_confirms(monkeypatch):
    _reset_confirm()
    ran = []
    monkeypatch.setattr(local_brain, "_do_shutdown",
                        lambda: ran.append(True) or {"reply": "shutting down"})
    first = local_brain.try_local("shut down the pc")
    assert "confirm" in first["reply"].lower()
    assert not ran
    second = local_brain.try_local("confirm")
    assert second["reply"] == "shutting down"
    assert ran == [True]


def test_shutdown_can_be_cancelled():
    _reset_confirm()
    local_brain.try_local("restart the computer")
    reply = local_brain.try_local("cancel")
    assert "Cancelled" in reply["reply"]


def test_allow_destructive_skips_confirmation(monkeypatch):
    _reset_confirm()
    monkeypatch.setattr(local_brain, "_do_restart", lambda: {"reply": "restarting"})
    local_brain.set_profile({"allow_destructive": True})
    try:
        assert local_brain.try_local("reboot")["reply"] == "restarting"
    finally:
        _reset_confirm()


def test_wifi_password_reveal_asks_first(monkeypatch):
    _reset_confirm()
    monkeypatch.setattr(local_brain, "_wifi_passwords", lambda: "SSID -> secret")
    first = local_brain.try_local("show my wifi password")
    assert "confirm" in first["reply"].lower()
    second = local_brain.try_local("yes")
    assert second["reply"] == "SSID -> secret"
