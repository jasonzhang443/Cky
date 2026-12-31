"""Selected text that goes on a list or into a reminder."""
from datetime import datetime

import pytest

import phrases
from cky import commands
from cky.lists import Lists
from cky.selection import Nothing
from cky.timers import Timers
from tests.test_selection import work  # noqa: F401
from tests.test_speaker import s, until  # noqa: F401, s is a session

NOON_ISH = datetime(2027, 3, 3, 14, 20).timestamp()


@pytest.fixture
def kept(tmp_path):
    timers = Timers(tmp_path / "timers.json", lambda text: False, lambda: NOON_ISH)
    timers._start = lambda: None
    return {"lists": Lists(tmp_path / "lists.json"), "timers": timers}


@pytest.mark.parametrize("words, step", [
    ("Add this to my shopping list.", {"how": "list", "list": "my shopping list"}), ("put these on my packing list, please", {"how": "list", "list": "my packing list"}),
    ("Remind me about this in an hour", {"how": "remind", "when": "in an hour"}), ("remind me tomorrow at 9 about the selected text", {"how": "remind", "when": "tomorrow at 9"})])
def test_understands(words, step):
    assert phrases.run(words) == [{"do": "selected", **step}]


@pytest.mark.parametrize("words", ["add this to the shopping list", "remind me about this", "add this to my calendar", "remind me about this meeting in an hour"])
def test_leaves_the_rest(words):
    assert phrases.run(words) is None


def test_goes_on_a_list_and_off_again(kept, work):  # noqa: F811
    lists = kept["lists"]
    told, _, step = work[1]("• milk\n2. brown  bread\n\neggs, large", "list", step={"list": "my shopping list"}, **kept)
    assert lists.all == {"shopping": ["milk", "brown bread", "eggs, large"]} and told.startswith("Added to your shopping list")
    (back,) = commands.backwards([step])
    assert "as they were" in work[1]("", back["how"], step=back, **kept)[0] and not lists.all.get("shopping")
    work[1]("tea and coffee", "list", step={"list": "my shopping list"}, **kept)
    assert lists.all == {"shopping": ["tea", "coffee"]}
    _, _, again = work[1]("tea", "list", step={"list": "my shopping list"}, **kept)
    assert commands.backwards([again]) is None  # it was there already, so nothing is taken back
    assert "I keep no list" in str(work[1]("tea", "list", step={"list": "my mailing list"}, **kept)[0])


def test_becomes_a_reminder(kept, work):  # noqa: F811
    told, _, step = work[1]("Invoice 42\nis due", "remind", step={"when": "in an hour"}, **kept)
    assert told == "I'll remind you to look at “Invoice 42 is due” in 1 hour, at 3:20 PM."
    (back,) = commands.backwards([step])
    assert "cancelled" in work[1]("", back["how"], step=back, **kept)[0] and not kept["timers"]._all
    assert "don't know when" in str(work[1]("x", "remind", step={"when": "at some point"}, **kept)[0])
    work[1]("word " * 60, "remind", step={"when": "at 5"}, **kept)
    assert len(kept["timers"]._all[0]["what"]) < 120


def test_the_reminder_is_not_about_the_word_this(kept, s):  # noqa: F811
    ran = []
    s.timers, s.lists = kept["timers"], kept["lists"]
    s._run_local = lambda text, steps, *_: ran.append(steps[0]["how"])
    s.submit("Hey Cky, remind me about this in an hour, please")
    s._local = 0
    s.submit("add this to my shopping list")
    until(lambda: len(ran) == 2)
    assert ran == ["remind", "list"] and not kept["timers"]._all and not kept["lists"].all


def test_claude_looks_when_nothing_is_selected(kept, s):  # noqa: F811
    asked = []
    s.lists = kept["lists"]
    s.brain.ask = asked.append

    def run(steps, **_):
        raise ValueError("step 1 failed") from Nothing()
    s.runner.run = run
    s.submit("add this to my shopping list")
    until(lambda: asked)
    assert asked[0].endswith("add this to my shopping list") and not s._local
