"""Scrolling that goes on by itself: the words for it, its pace, and everything that ends it."""
import threading
import types

import pytest

from cky import commands, rolling
from cky.hands import Stopped
from cky.rolling import Roll, steps
from tests.test_logic import s  # noqa: F401, a session with a real runner
from tests.test_speaker import until


@pytest.mark.parametrize("text,way,every", [("Keep scrolling.", "down", 2), ("scroll slowly", "down", 5), ("hey cky, start scrolling up", "up", 2),
                                            ("scroll down by itself", "down", 2), ("auto scroll", "down", 2), ("keep scrolling down fast please", "down", 0.7)])
def test_what_keeps_going(text, way, every):
    assert steps(text) == [{"do": "roll", "direction": way, "every": every}]


@pytest.mark.parametrize("text", ["scroll down", "scroll", "scroll up a bit", "scroll to the bottom", "scroll down and click Save", "stop scrolling", "faster"])
def test_one_move_stays_one_move(text):
    assert steps(text) is None


class Hands:
    """A page of so many notches."""

    def __init__(self, length=10 ** 6):
        self.left, self.done, self.stop = length, [], threading.Event()
        self.pointer = types.SimpleNamespace(middle=lambda: (500, 400))
        self._moved = False

    def scroll(self, way, amount, at):
        if self.stop.is_set():
            raise Stopped
        self._moved = self.left > 0
        self.left -= amount
        self.done.append((way, amount, at))

    def scrolled(self, moment, x, y, sideways):
        return self._moved

    def wait(self, seconds):
        if self.stop.wait(seconds):
            raise Stopped


def test_it_ends_at_the_end_of_the_page():
    hands, step = Hands(5), {"do": "roll", "direction": "down", "every": 0.01}
    Roll(step, hands).run()
    assert step["count"] == 5 and step["told"] == "That's the end of the page." and hands.done[0] == ("down", 1, (500, 400))
    assert commands.backwards([step]) == [{"do": "scroll", "direction": "up", "amount": 5}]


def test_faster_and_slower_within_limits():
    roll = Roll({"every": 2.0}, None)
    assert roll.said("Faster!") == "Faster." and roll.every == 1.25
    assert roll.said("a bit slower") == "Slower." and roll.every == 2.0
    for _ in range(20):
        roll.said("faster")
    assert roll.every == rolling.QUICKEST_S and roll.said("click faster checkout") is None


@pytest.fixture
def rolls(s):
    page, asked, hands = Hands(), [], s.runner.hands
    s.brain = types.SimpleNamespace(ask=asked.append, interrupt=lambda: None)
    page.stop, page.asked = hands.stop, asked
    hands.scroll, hands.scrolled, hands.wait, hands.pointer = page.scroll, page.scrolled, page.wait, page.pointer
    s.submit("keep scrolling fast")
    assert until(lambda: s.runner.roll and page.done)
    return page


def test_stop_ends_it(s, rolls):
    s.submit("stop")
    assert until(lambda: not s.working) and s.runner.roll is None
    count = len(rolls.done)
    threading.Event().wait(1)
    assert len(rolls.done) == count and not rolls.asked


def test_typing_by_the_person_ends_it(s, rolls):
    s.takeover()
    assert until(lambda: not s.working) and s.runner.roll is None


def test_faster_keeps_it_going_and_anything_else_takes_its_place(s, rolls):
    before = s.runner.roll.every
    s.submit("faster")
    assert s.runner.roll.every < before and s.working
    s.submit("what does the second paragraph mean")
    assert until(lambda: rolls.asked) and s.runner.roll is None and not s._local
