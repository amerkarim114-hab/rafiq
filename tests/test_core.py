"""Offline checks: no network, no keys. Run with `python -m pytest` or directly."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.memory import Conversation, summary_request          # noqa: E402
from core.persona import StyleProfile, build_system_prompt      # noqa: E402
from core.tools import calculate, compute_hint                  # noqa: E402


def test_calculator():
    assert calculate("2+2") == "4"
    assert calculate("sqrt(16)*3") == "12"
    assert calculate("(5+7)/4") == "3"
    assert calculate("__import__('os')") == ""


def test_hint_only_when_relevant():
    assert "calculator" in compute_hint("احسب 12*7")
    assert compute_hint("ازيك يا صاحبي") == ""


def test_style_profile_reads_egyptian_arabic():
    profile = StyleProfile.from_messages(["ازيك", "عايز اروح النادي دلوقتي", "مش فاهم حاجة 😂"])
    text = profile.describe()
    assert "Egyptian" in text
    assert profile.samples == 3


def test_style_profile_english_short():
    profile = StyleProfile.from_messages(["hey", "what's up", "cool"])
    assert "English" in profile.describe()


def test_conversation_window_and_summary():
    conversation = Conversation()
    for i in range(12):
        conversation.add_user(f"message {i}")
        conversation.add_assistant(f"reply {i}")
    payload = conversation.payload("system")
    assert payload[0]["role"] == "system"
    assert len(payload) <= 1 + 16
    assert conversation.needs_compression()
    older = conversation.take_for_summary()
    conversation.apply_summary("they talked about messages")
    assert conversation.summary.startswith("they talked")
    assert len(conversation.messages) == 8
    assert summary_request(older)[0]["role"] == "system"


def test_system_prompt_has_identity():
    prompt = build_system_prompt(StyleProfile.from_messages(["hi there friend"]))
    assert "Rafiq" in prompt
    assert "never invent" in prompt.lower() or "never invent facts" in prompt.lower()


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
