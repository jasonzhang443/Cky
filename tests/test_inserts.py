"""Emoji, signs and dates by name."""
import re

import phrases
import pytest

from cky.inserts import EMOJI, inline
from tests.test_dictation import d, s  # noqa: F401


@pytest.mark.parametrize("words, text", [
    ("Type a heart emoji", "❤️"), ("insert three fire emojis", "🔥🔥🔥"), ("type thumbs up emoji.", "👍"), ("add a rocket emoji here", "🚀"), ("type a kangaroo emoji", "🦘"),
    ("insert a check mark", "✓"), ("type a degree sign", "°"), ("insert the euro symbol", "€"), ("type an em dash", "—"), ("type 5 star emojis", "⭐" * 5),
    ("type see you soon smiley face emoji", "see you soon 😊")])
def test_types(words, text):
    assert phrases.run(words) == [{"do": "type", "text": text}]


def test_dates():
    assert re.fullmatch(r"\w+ \d+, \d{4}|\d+ \w+ \d{4}", phrases.run("type today's date")[0]["text"])
    assert re.search(r"\d\d?:\d\d", phrases.run("insert the current time")[0]["text"])


@pytest.mark.parametrize("words", ["add a heart to the picture", "insert a table", "add an event to my calendar", "put a sign on the door", "add the wrong emoji thing",
                                   "insert a zzz emoji", "add a check"])
def test_leaves_the_rest_to_claude(words):
    assert phrases.run(words) is None


@pytest.mark.parametrize("said, text", [
    ("Great job clapping hands emoji.", "Great job 👏"), ("Love you red heart emoji!", "Love you ❤️!"), ("thumbs up emoji see you there", "👍 see you there"),
    ("I like the heart emoji.", "I like the heart emoji."), ("What does this emoji mean?", "What does this emoji mean?"), ("Nice party emoji fire emoji", "Nice 🎉 🔥"),
    ("No emoji here", "No emoji here")])
def test_in_a_sentence(said, text):
    assert inline(said) == text


def test_while_dictating(d):  # noqa: F811
    d.say("Start dictating.", "Well done party popper emoji", "scratch that", "Bye waving hand emoji")
    assert d.page.text == "Bye 👋"


def test_every_emoji_is_one_that_exists():
    assert all(len(e.rstrip("\ufe0f")) == 1 for e in EMOJI.values())
