"""Windows in halves, thirds and corners: which words mean that, where each place is, and taking it back."""
import types

import pytest

from cky import arrange, commands
from cky.arrange import where
from cky.steps import parse_step

ROOM = (0, 25, 1440, 815)  # below a menu bar


def apps(name):
    return name.lower() in ("chrome", "notes", "slack") and name


def meant(text):
    steps = commands.parse(text, apps)
    return steps and [(s["place"], s.get("target", "").lower()) if s["do"] == "arrange" else s["do"] for s in steps]


@pytest.mark.parametrize("text,places", [
    ("Put this window on the left half.", [("left half", "")]),
    ("Hey Cky, move this window to the top right corner of the screen", [("top right corner", "")]),
    ("snap this to the right", [("right half", "")]),
    ("put it on the left half please", [("left half", "")]),
    ("center this window", [("middle", "")]),
    ("make this window fill the screen", [("full", "")]),
    ("Fill the screen with Chrome", [("full", "chrome")]),
    ("put Slack in the right third", [("right third", "slack")]),
    ("Put Chrome on the left and Notes on the right", [("left half", "chrome"), ("right half", "notes")]),
    ("put Chrome and Notes side by side", [("left half", "chrome"), ("right half", "notes")]),
    ("open Notes and put it on the left half", [("left half", "notes")]),
])
def test_what_is_meant(text, places):
    assert meant(text) == places


@pytest.mark.parametrize("text", [
    "put this on the left", "put it in the top left corner", "center this", "put the milk on the left", "move Notes to the bottom",
    "make the text fill the screen", "move this to the left half of the slide", "move the picture to the right",
    "put Chrome on the left and write a poem", "put Chrome and Chrome side by side"])
def test_what_may_be_about_something_else_is_left_to_claude(text):
    assert meant(text) is None


def test_typing_these_words_types_them():
    assert commands.parse("type put this window on the left half", apps) == [{"do": "type", "text": "put this window on the left half"}]


def test_the_places_fill_the_screen_without_gaps():
    left, right = where("left half", (0, 25, 1441, 815), ROOM), where("right half", (0, 25, 1441, 815), ROOM)
    assert left[0] + left[2] == right[0] and right[0] + right[2] == 1441
    thirds = [where(f"{n} third", (0, 0, 1000, 700), ROOM) for n in ("left", "middle", "right")]
    assert thirds[0][0] + thirds[0][2] == thirds[1][0] and thirds[1][0] + thirds[1][2] == thirds[2][0] and sum(t[2] for t in thirds) == 1000
    assert where("bottom right corner", ROOM, ROOM) == (720, 432, 720, 408)
    assert where("middle", ROOM, (5, 5, 400, 300)) == (520, 282, 400, 300)


def test_the_words_claude_uses():
    assert parse_step("arrange left half") == {"do": "arrange", "place": "left half"}
    assert parse_step("arrange right half: Notes") == {"do": "arrange", "place": "right half", "target": "Notes"}
    with pytest.raises(ValueError, match="no place"):
        parse_step("arrange somewhere")


class Mover:
    """One window, which can't be narrower than 800."""

    def __init__(self, appears_after=0):
        self.at, self.big, self.looks = (100, 100, 900, 600), True, appears_after

    def find(self, target, apps, app):
        self.looks -= 1
        return "window" if self.looks < 0 else None

    def place(self, window): return self.at
    def state(self, window): return self.big
    def room(self, window): return ROOM

    def put(self, window, place, big=False):
        self.at, self.big = (*place[:2], max(800, place[2]), place[3]), big


def hands():
    return types.SimpleNamespace(pointer=None, wait=lambda s: None, check=lambda: None)


def test_a_window_that_cannot_be_that_small_stays_on_the_screen_and_comes_back():
    move, step = Mover(), {"do": "arrange", "place": "right half"}
    step["was"] = arrange.carry_out(step, hands(), None, move)
    assert move.at == (640, 25, 800, 815) and not move.big
    [back] = commands.backwards([step])
    arrange.carry_out(back, hands(), None, move)
    assert move.at == (100, 100, 900, 600) and move.big


def test_it_waits_for_an_app_that_was_closed():
    opened, move = [], Mover(appears_after=20)
    arrange.carry_out({"place": "left half", "target": "Notes"}, hands(), types.SimpleNamespace(switch=opened.append), move)
    assert opened == ["Notes"] and move.at[:2] == (0, 25)


def test_no_window_is_said_plainly():
    with pytest.raises(ValueError, match="no window in front"):
        arrange.carry_out({"place": "left half"}, hands(), None, Mover(appears_after=999))


def test_a_stop_comes_before_the_move():
    move, halted = Mover(), hands()

    def check():
        raise RuntimeError("stopped")
    halted.check = check
    with pytest.raises(RuntimeError):
        arrange.carry_out({"place": "left half"}, halted, None, move)
    assert move.at == (100, 100, 900, 600)


@pytest.mark.parametrize("text", ["put this window on the left half", "center this window", "make this window fill the screen",
                                  "put Chrome on the left and Notes on the right", "snap this to the right"])
def test_our_own_look_does_not_take_these_words(tmp_path, text):
    from cky.look import Looks
    looks = Looks(tmp_path / "look.json")
    assert looks.said(text) is None and looks.said(text, recent=True) is None
