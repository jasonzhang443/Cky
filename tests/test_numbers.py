"""“Show numbers”, then “12”: clicking anything on the screen without its name and without Claude."""
import threading
import time

import pytest

from cky.eye import Item, Scene
from cky.numbers import MOST, Numbers, number
from cky.session import Session
from cky.taught import Taught


def until(true, seconds=3):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.01)
    return true()


def button(text, x, y, kind="button"):
    return Item(kind, text, x, y, 60, 20)


ROWS = [button("Edit", 100, 100), button("", 300, 100), button("Edit", 100, 200), button("Dock", 500, 900, "bar")]


@pytest.fixture
def n(monkeypatch):
    monkeypatch.setattr(Numbers, "EVERY_S", 0.01)
    scene = Scene()
    scene.update(controls=ROWS, texts=[button("A line to read", 700, 300, "text")])
    drawn = []
    out = Numbers(scene, drawn.append)
    out.drawn = drawn
    return out


def at(n):
    return {s["text"]: (s["x"], s["y"]) for s in n.drawn[-1]}


@pytest.mark.parametrize("words, want", [("12", 12), ("twelve", 12), ("two", 2), ("to", 2), ("for", 4), ("forty two", 42), ("ninety-nine", 99),
                                         ("thirty", 30), ("save", None), ("twenty eleven", None)])
def test_numbers_as_they_are_said(words, want):
    assert number(words) == want


def test_everything_to_click_gets_a_number_from_the_top(n):
    assert "right-click" in n.said("Hey Cky, show numbers.")
    assert at(n) == {"1": (100, 100), "2": (300, 100), "3": (100, 200), "4": (500, 900)}
    ids = {(i.x, i.y): i.id for i in n.scene.items}
    assert n.steps("Three.") == [{"do": "click", "target": ids[100, 200]}]
    assert n.steps("double click 2") == [{"do": "click", "target": ids[300, 100], "count": 2}]
    assert n.steps("right-click number four") == [{"do": "click", "target": ids[500, 900], "button": "right"}]
    assert n.steps("click Save") is None and n.steps("12") is None and n.said("12") == "There's no number 12 on the screen now."
    assert n.said("hide the numbers") == "The numbers are gone." and n.drawn[-1] == [] and n.steps("3") is None and n.said("3") is None


def test_text_gets_numbers_when_wanted_or_when_there_is_nothing_else(n):
    n.said("show numbers on everything")
    assert "5" in at(n)
    n.hide()
    n.scene.update(controls=[])
    n.said("show numbers")
    assert at(n) == {"1": (700, 300)}
    n.hide()
    n.scene.update(controls=[], texts=[])
    assert "can't find" in n.said("show numbers") and not n.shown


def test_the_numbers_follow_and_are_never_given_twice(n):
    n.said("show numbers")
    moved = [button("Edit", 100, 104), button("", 300, 104), button("New", 600, 50), button("Dock", 500, 900, "bar")]
    n.scene.update(controls=moved)
    assert until(lambda: at(n) == {"1": (100, 104), "2": (300, 104), "5": (600, 50), "4": (500, 900)})
    count = len(n.drawn)
    n.scene.update(controls=moved)
    time.sleep(0.1)
    assert len(n.drawn) == count  # nothing new to draw


def test_many_things_and_things_on_the_same_spot(n):
    n.scene.update(controls=[button(f"b{i}", 20 + i % 40 * 40, 20 + i // 40 * 40) for i in range(400)] + [button("again", 20, 20, "link")])
    n.said("number everything")
    assert len(at(n)) == MOST and len(set(at(n).values())) == MOST


@pytest.mark.parametrize("words", ["show me the numbers for March", "open Numbers", "what do the numbers mean", "scroll down"])
def test_other_requests_are_left_alone(n, words):
    assert n.said(words) is None


class Ui:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *a: self.log.append((name, *a))


@pytest.fixture
def s(n, tmp_path):
    ran = []
    hands = type("Hands", (), {"stop": threading.Event(), "stops": 0, "pointer": None, "halt": lambda s: None})()
    runner = type("Runner", (), {"roll": None, "hands": hands, "clear_approval": lambda s: None, "by_model": 0, "begin": lambda s, k: True,
                                 "run": lambda s, steps, **_: ran.append(steps)})()
    runner.eye = type("Eye", (), {"scene": n.scene})()
    runner.apps = type("Apps", (), {"find": lambda s, name: None})()
    out = Session(runner, Ui(), type("T", (), {"add": lambda *_: 1})(), taught=Taught(tmp_path / "t.json"))
    out.brain = type("Brain", (), {"asked": [], "ask": lambda s, t: s.asked.append(t), "interrupt": lambda s: None})()
    out.numbers, out.ran = n, ran
    return out


def test_a_number_clicks_and_then_all_are_gone(s, n):
    s.heard("Show numbers.")
    target = n.shown[2]
    s.heard("Two.")
    assert until(lambda: s.ran == [[{"do": "click", "target": target}]]) and not n.shown and n.drawn[-1] == []
    assert not s.brain.asked


def test_claude_is_told_what_a_number_means(s, n):
    s.heard("Show numbers.")
    target = n.shown[2]
    s.submit("click 2, then write a poem about it")
    assert f"2 is your item {target}." in s.brain.asked[-1] and not n.shown
    s.submit("write 2 poems")
    assert "numbers drawn" not in s.brain.asked[-1]


def test_stop_takes_them_away(s, n):
    s.heard("show numbers")
    s.heard("stop")
    assert not n.shown
