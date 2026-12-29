"""Several things of one name: numbers on just those, or the one that was counted out."""
import pytest

from cky.eye import Item, Scene
from cky.numbers import Numbers
from tests.test_speaker import s, until  # noqa: F401, s is a session


@pytest.fixture
def numbers():
    scene, drawn = Scene(), []
    scene.update(controls=[Item("button", "Edit", 500, 100 + 60 * n, 60, 24) for n in range(3)] + [Item("button", "Save", 500, 400, 60, 24)],
                 texts=[Item("text", f"Row {n}", 100, 100 + 60 * n, 60, 16) for n in range(3)] + [Item("text", "You can edit any row", 200, 500, 160, 16)])
    n = Numbers(scene, drawn.append)
    n.drawn = drawn
    yield n
    n.hide()


def place(numbers, steps):
    item = next(i for i in numbers.scene.items if i.id == steps[0]["target"])
    return item.text, item.y


def test_numbers_only_on_what_has_that_name(numbers):
    assert numbers.choose("Click Edit.") == "3 things here are called “edit”. Say the number of the one you mean."
    assert [(d["text"], d["y"]) for d in numbers.drawn[-1]] == [("1", 100), ("2", 160), ("3", 220)]
    assert place(numbers, numbers.steps("2")) == ("Edit", 160)


def test_the_kind_of_click_is_kept(numbers):
    numbers.choose("right-click the Edit button")
    assert numbers.steps("three")[0]["button"] == "right"
    numbers.choose("double click edit")
    assert numbers.steps("1")[0]["count"] == 2 and numbers.steps("right click 1")[0]["button"] == "right"
    numbers.said("show numbers")
    assert numbers.steps("1") == [{"do": "click", "target": numbers.shown[1]}]


@pytest.mark.parametrize("words,y", [("click the second Edit button", 160), ("click the last Edit", 220), ("Hey Cky, click the first edit", 100), ("tap the 3rd edit", 220)])
def test_counted_out(numbers, words, y):
    assert place(numbers, numbers.choose(words)) == ("Edit", y) and not numbers.shown


@pytest.mark.parametrize("words", ["click the fifth Edit", "click Delete", "click any row", "click Edit next to Row 2", "edit the second row", "click edit and then save"])
def test_the_rest_is_left_to_claude(numbers, words):
    assert numbers.choose(words) is None and not numbers.shown


def test_a_name_that_starts_like_a_count_wins(numbers):
    numbers.scene.update(controls=[Item("link", "Second edit", 300, 40, 90, 20), *(Item("button", "Edit", 500, 100 + 60 * n, 60, 24) for n in range(3))])
    assert place(numbers, numbers.choose("click second edit")) == ("Second edit", 40)


def test_they_follow_when_the_page_scrolls(numbers):
    numbers.choose("click Edit")
    numbers.scene.update(controls=[Item("button", "Edit", 500, 60 + 60 * n, 60, 24) for n in range(3)])
    assert until(lambda: [d["y"] for d in numbers.drawn[-1]] == [60, 120, 180])


def test_in_a_session(numbers, s):
    asked, ran = [], []
    s.brain = type("Brain", (), {"ask": lambda _, text: asked.append(text), "interrupt": lambda _: None})()
    s.numbers, s.runner.eye.scene = numbers, numbers.scene
    s._run_local = lambda text, steps, started, stops: ran.append(steps)
    s.submit("click edit")
    assert numbers.shown and not asked and not ran
    s.submit("two")
    assert until(lambda: ran) and place(numbers, ran[0]) == ("Edit", 160) and not numbers.shown and not asked
    s.submit("click edit next to Row 3")
    assert until(lambda: asked)
