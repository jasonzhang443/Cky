"""Dictation: what is typed, what ends it, and what is never pressed."""
import time

import pytest
from PySide6.QtCore import QTextBoundaryFinder

from cky.dictation import LINE_KEYS, asks_to_start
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
            elif name == "press" and a[0] == LINE_KEYS:
                out += "\n" * a[1]
            elif name == "press" and a[0] == "backspace":
                for _ in range(a[1]):  # as apps do: one letter that a person sees
                    cut = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Grapheme, out)
                    cut.toEnd()
                    units = cut.toPreviousBoundary()
                    out = out.encode("utf-16-le")[:units * 2].decode("utf-16-le")
            elif name == "press":
                raise AssertionError(f"pressed {a}")
        return out


@pytest.fixture
def d(s, monkeypatch):  # noqa: F811
    monkeypatch.setattr("cky.dictation.takes_lines", lambda: True)  # not asking the real screen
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


def test_an_accent_in_two_parts_is_one_letter(d):
    d.say("start dictating", "Keep this.", "Cafe\u0301 ole\u0301", "scratch that")
    assert d.page.text == "Keep this."
    assert not [a for name, *a in d.runner.hands.did if name == "type" and "\u0301" in a[0]]


@pytest.mark.parametrize("words", ["Great 👍", "👨\u200d👩\u200d👧\u200d👦 family", "Flag 🇫🇷🇩🇪 and 👋🏽 wave"])
def test_an_emoji_is_one_letter(d, words):
    d.say("start dictating", "Keep this. 👍", words, "scratch that")
    assert d.page.text == "Keep this. 👍"


def test_no_new_line_where_it_would_send(d, monkeypatch):
    from cky import dictation
    monkeypatch.setattr(dictation, "takes_lines", lambda: False)
    d.say("start dictating", "Hello.", "new line", "Bye.")
    assert d.page.text == "Hello. Bye." and any("no room for a new line" in str(a) for a in d.ui.log)


def test_a_flag_right_after_an_emoji():
    from cky.dictation import letters
    assert [letters(t) for t in ("👍🇩🇪", "👨\u200d👩\u200d👧🇩🇪🇫🇷", "1\ufe0f\u20e3❤\ufe0f", "Hi 👋🏽")] == [2, 3, 2, 4]


def test_signs_go_one_by_one():
    from cky.dictation import letters
    assert letters("नमस्ते") == 6 and letters("ที่นี่") == 6 and letters("مَرْحَبًا") == 9 and letters("café") == 4


@pytest.mark.parametrize("said, now", [
    (["See you on Monday", "at the office.", "Change Monday to Tuesday."], "See you on Tuesday at the office."),
    (["See you on Monday at the office.", "Replace the word office with cafe"], "See you on Monday at the cafe."),
    (["Hello there Sam", "correct hello to good morning"], "Good morning there Sam"),
    (["one two two", "change two to three"], "one two three"),
    (["The meeting is on friday.", "capitalize friday"], "The meeting is on Friday."),
    (["I love the word nice", "put nice in quotes"], "I love the word “nice”"),
    (["this is urgent", "all caps urgent"], "this is URGENT"),
    (["this is very very good", "delete the word very"], "this is very good"),
    (["Dear Mia", "new line", "see you Monday", "new line", "Sam", "change Mia to Ana"], "Dear Ana\nsee you Monday\nSam"),
    (["we could meet at noon", "delete the last two words"], "we could meet"),
    (["we could", "meet at noon", "delete the last four words", "wait"], "we wait"),
    (["only this", "delete the last nine words"], ""),
    (["first", "second", "change first to third", "scratch that"], "third"),
    (["flags 🇫🇷 and é here", "change here to there"], "flags 🇫🇷 and é there")])
def test_corrections(d, said, now):
    d.say("Start dictating.", *said)
    assert d.page.text == now and d.dictation._text == now
    assert not d.brain.asked


@pytest.mark.parametrize("words", ["change trains to buses", "delete the old files", "put the milk in the fridge", "capitalize on that",
                                   "remove the lid with care", "change it to blue"])
def test_what_only_sounds_like_a_correction_is_typed(d, words):
    d.say("Start dictating.", "Hello Sam.", words)
    assert d.page.text == "Hello Sam. " + words


def test_no_correction_after_a_click(d):
    from types import SimpleNamespace
    d.say("Start dictating.", "See you Monday")
    d.runner.hands.pointer = SimpleNamespace(person_at=time.monotonic())
    d.say("change Monday to Tuesday")
    assert d.page.text == "See you Monday change Monday to Tuesday"  # nothing was deleted at an unknown place


def test_too_far_back_changes_nothing(d):
    d.say("Start dictating.", "Dear Mia", "word " * 100, "change Mia to Ana")
    assert d.page.text.startswith("Dear Mia word") and "too far back" in str(d.ui.log)
