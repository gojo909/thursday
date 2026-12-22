"""Unit tests for the CHAT vs COMMAND classifier."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import intent


def test_question_is_chat():
    v = intent.classify("what is the capital of France?")
    assert v["mode"] == intent.CHAT


def test_action_verb_is_command():
    assert intent.classify("open notepad")["mode"] == intent.COMMAND
    assert intent.classify("take a screenshot")["mode"] == intent.COMMAND


def test_prefixes_force_mode():
    assert intent.classify("do: write a poem")["mode"] == intent.COMMAND
    assert intent.classify("chat: open notepad")["mode"] == intent.CHAT


def test_forced_mode_beats_everything():
    assert intent.classify("open notepad", forced="chat")["mode"] == intent.CHAT
    assert intent.classify("what is love", forced="command")["mode"] == intent.COMMAND


def test_prefix_is_stripped_from_text():
    v = intent.classify("do: open notepad")
    assert v["text"] == "open notepad"


def test_weak_verb_without_target_is_ambiguous_then_defaults_to_chat():
    v = intent.classify("write a poem")
    assert v["via"] == "default"
    assert v["mode"] == intent.CHAT


def test_llm_tiebreak_only_for_ambiguous_lines():
    calls = []

    def llm(text):
        calls.append(text)
        return "command"

    v = intent.classify("write a poem", llm=llm)
    assert v["mode"] == intent.COMMAND
    assert calls, "the tie-break model should have been consulted"

    calls.clear()
    intent.classify("open notepad", llm=llm)
    assert not calls, "unambiguous lines must not cost an API call"


def test_parse_llm_verdict():
    assert intent.parse_llm_verdict("COMMAND") == "command"
    assert intent.parse_llm_verdict("chat") == "chat"
    assert intent.parse_llm_verdict("CHAT or COMMAND") is None
    assert intent.parse_llm_verdict("") is None


def test_preview_never_calls_a_model():
    v = intent.preview("write a poem")
    assert v["mode"] is None            # only the LLM could decide
    assert intent.preview("open notepad")["mode"] == "command"
