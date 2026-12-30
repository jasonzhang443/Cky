"""The stopwatch, and leaving things to chance."""
import random

import pytest

from cky.chance import Stopwatch, length
from cky.quick import Quick
from tests.test_speaker import s, until  # noqa: F401, s is a session


@pytest.mark.parametrize("seconds, said", [(4.23, "4.2 seconds"), (61, "1 minute and 1 second"), (3600, "1 hour"), (7384.4, "2 hours and 3 minutes and 4 seconds")])
def test_lengths(seconds, said):
    assert length(seconds) == said


def test_stopwatch():
    now = [100.0]
    w = Stopwatch(lambda: now[0])
    assert w.said("how long has it been") is None  # nothing runs, so this is for Claude
    assert w.said("stop the stopwatch") == "The stopwatch isn't running."
    assert "is running" in w.said("start a stopwatch")
    now[0] += 12.34
    assert w.said("how long has it been") == "12.3 seconds."
    now[0] += 60
    assert w.said("stop the stopwatch") == "Stopped at 1 minute and 12 seconds."
    now[0] += 500
    assert w.said("what's the stopwatch at") == "It stopped at 1 minute and 12 seconds."
    assert w.said("resume the stopwatch") == "It goes on from 1 minute and 12 seconds."
    now[0] += 1
    assert w.said("start the stopwatch").startswith("It was at 1 minute and 13 seconds.")


@pytest.mark.parametrize("words, wanted", [
    ("Flip a coin.", {"Heads.", "Tails."}), ("Hey Cky, heads or tails?", {"Heads.", "Tails."}), ("Roll a die", {f"{n}." for n in range(1, 7)}),
    ("pick a number between one and three", {"1.", "2.", "3."}), ("Choose between pizza, sushi and soup", {"Pizza.", "Sushi.", "Soup."}),
    ("Pick one: tea or iced coffee", {"Tea.", "Iced coffee."}), ("choose between Rome and Paris", {"Rome.", "Paris."})])
def test_chance(words, wanted):
    assert {Quick().said(words) for _ in range(200)} == wanted


def test_dice_add_up_and_can_be_typed():
    q = Quick()
    for words, count in (("Roll two dice", 2), ("roll the dice", 2), ("roll 3 20-sided dice", 3)):
        rolled, total = q.said(words).split(", ", 1) if count == 2 else (None, None)
        if count == 2:
            assert sum(int(n) for n in rolled.split(" and ")) == int(total.split()[0]) == q.last
    assert q.steps("type the answer") == [{"do": "type", "text": str(q.last)}]


@pytest.mark.parametrize("words", ["pick a color for the title", "choose the second one", "roll back the change", "choose File", "pick up where I left off", "choose Save or Discard in the dialog that says the file has changed",
                                   "time", "start the clock app"])
def test_leaves_the_rest(words):
    assert Quick().said(words) is None


def test_stopping_it_is_not_the_stop_command(s):  # noqa: F811
    s.quick = Quick()
    s.heard("Start a stopwatch.")
    until(lambda: s.quick.watch._began)
    s.heard("Stop the stopwatch.")
    until(lambda: s.quick.watch._began is None)
    assert "It stopped at" in s.quick.watch.said("how long has it been")
