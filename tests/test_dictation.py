"""Dictation: what is typed, what ends it, and what is never pressed."""
import time

import pytest

from cky.dictation import asks_to_start
from tests.test_logic import s  # noqa: F401  a session with stand-ins


class Page:
    """Applies what the hands did to a text field."""

    def __init__(self, hands):
        self.hands = hands

    @property
    def text(self):
        out = ""
        for name, *a in list(self.hands.did):
            if name == "type":
                out += a[0]
            elif name == "press" and a[0] == "shift+enter":
                out += "\n" * a[1]
            elif name == "press" and a[0] == "backspace":
                out = out[:-a[1]]
            elif name == "press":
                raise AssertionError(f"pressed {a}")
        return out


@pytest.fixture
def d(s):  # noqa: F811
    s.page = Page(s.runner.hands)
    s.runner.hands.pointer = None
    s.told = []
    s.on_dictation = s.told.append

    def say(*phrases):
        for p in phrases:
            s.heard(p)
        end = time.monotonic() + 2
        while (s.working or s.dictation and not s.dictation._todo.empty()) and time.monotonic() < end:
            time.sleep(0.005)
        time.sleep(0.03)
    s.say = say
    return s


@pytest.mark.parametrize("words", ["Start dictating.", "Hey Cky, start dictation", "take dictation", "Dictation mode", "Type what I say.",
                                   "please begin dictating", "write down what I say"])
def test_asks_to_start(words):
    assert asks_to_start(words)


@pytest.mark.parametrize("words", ["type what I said yesterday about dictation", "start the car", "write what I say in the notes to Sam",
                                   "open Dictation settings", "type hello", "stop dictating"])
def test_does_not_ask_to_start(words):
    assert not asks_to_start(words)


def test_types_what_is_said(d):
    d.say("Start dictating.", "Dear Mia,", "new paragraph", "Open Chrome is what I said.", "I will scroll down to it.", "Scratch that.",
          "See you on", "Friday.", "New line.", "Sam")
    assert d.page.text == "Dear Mia,\n\nOpen Chrome is what I said. See you on Friday.\nSam"
    assert not d.brain.asked and d.told == [True]
    d.say("Stop dictating.")
    assert d.dictation is None and d.told == [True, False]
    assert ("reply", "No longer dictating. I typed 13 words.") in d.ui.log
    d.say("make that friendlier")
    assert "Dear Mia" in d.brain.asked[0] and d.brain.asked[0].endswith("make that friendlier")


def test_ending_in_the_same_breath(d):
    d.say("start dictating", "Best regards, Sam. Stop dictating.")
    assert d.page.text == "Best regards, Sam" and d.dictation is None


@pytest.mark.parametrize("word", ["Stop.", "Hey Cky, stop!", "cancel"])
def test_stop_always_stops(d, word):
    d.say("start dictating", "Hello there.")
    d.say(word)
    assert d.dictation is None and d.runner.hands.stop.is_set() and d.page.text == "Hello there."
    d.say("write a poem")
    assert d.brain.asked and d.page.text == "Hello there."


def test_scratch_only_what_is_surely_there(d):
    d.say("start dictating", "Hello there.")
    d.takeover()  # the person typed something themselves
    d.say("scratch that")
    assert d.page.text == "Hello there." and "typed or clicked" in d.ui.log[-1][1] and d.dictation
    d.say("And more.", "scratch that")
    assert d.page.text == "Hello there."
    long = "word " * 40
    d.say(long, "scratch that")
    assert d.page.text == "Hello there."


def test_a_request_typed_into_the_bar_ends_it(d):
    d.say("start dictating", "Hello.")
    d.submit("find a cheap flight")
    assert d.dictation is None and d.brain.asked[0].endswith("find a cheap flight")


def test_not_while_claude_works(d):
    d.busy(True)
    d.say("start dictating")
    assert d.dictation is None and not d.brain.asked


def test_japanese_has_no_spaces(d):
    d.say("start dictating", "こんにちは。", "元気ですか。")
    assert d.page.text == "こんにちは。元気ですか。"


