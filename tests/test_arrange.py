"""Windows in halves, thirds and corners: which words mean that, where each place is, and taking it back."""
import types

import pytest

from cky import arrange, commands
from cky.arrange import where
from cky.steps import parse_step
from tests.test_speaker import s  # noqa: F401, s is a session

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


@pytest.mark.parametrize("text,places", [
    ("Move this window to the other screen", [("other screen", "")]),
    ("put it on my second monitor please", [("other screen", "")]),
    ("move Slack to the left monitor", [("left screen", "slack")]),
    ("put this window on the screen on the right", [("right screen", "")]),
    ("put this on the right side of the screen", [("right half", "")])])
def test_other_screens_are_meant(text, places):
    assert meant(text) == places


def test_which_screen_is_the_other():
    a, b, c = (0, 25, 1440, 815), (1440, 0, 1920, 1080), (3360, 0, 1280, 700)
    other = arrange.other_room
    assert [other("other screen", r, [b, c, a]) for r in (a, b, c)] == [b, c, a]
    assert other("left screen", c, [a, b, c]) == b and other("right screen", a, [a, b, c]) == b
    with pytest.raises(ValueError, match="no screen on the left"):
        other("left screen", a, [a, b])
    with pytest.raises(ValueError, match="one screen only"):
        other("other screen", a, [a])


def test_the_same_place_on_another_screen():
    small, large = (0, 25, 1440, 815), (1440, 0, 1920, 1080)
    assert arrange.across((0, 25, 1440, 815), small, large) == large
    assert arrange.across((840, 25, 600, 400), small, large) == (1440 + 1320, 0, 600, 400)
    assert arrange.across((1440, 0, 1900, 900), large, small) == (0, 25, 1440, 815)
    x, y, w, h = arrange.across((-50, 700, 600, 400), small, large)
    assert x == 1440 and y + h <= 1080


class Two:
    """A computer with two screens."""
    rooms_ = [(0, 25, 1440, 815), (1440, 0, 1920, 1080)]

    def __init__(self, at, full=False):
        self.at, self.full = at, full

    def find(self, *_): return 1
    def place(self, w): return self.at
    def state(self, w): return self.full
    def rooms(self): return self.rooms_
    def room(self, w): return next(r for r in self.rooms_ if r[0] <= self.at[0] < r[0] + r[2])
    def put(self, w, place, full=False): self.at, self.full = place, full


@pytest.mark.parametrize("full", [False, True])
def test_there_and_back(full):
    at = (0, 25, 1440, 815) if full else (100, 100, 700, 500)
    move, hands = Two(at, full), types.SimpleNamespace(check=lambda: None, wait=lambda s: None, pointer=None)
    step = {"do": "arrange", "place": "other screen"}
    step["was"] = arrange.carry_out(step, hands, None, move)
    assert move.at[0] >= 1440 and move.full == full
    arrange.carry_out(commands.backwards([step])[0], hands, None, move)
    assert move.at == at and move.full == full


def test_what_is_open():
    windows = [("Inbox", "Mail"), ("Budget " * 20, "Excel"), ("Inbox", "Mail"), ("Notes", "Notes"), *[(f"page {n}", "Chrome") for n in range(6)]]
    told = arrange.told_open("what windows are open", lambda: windows).splitlines()
    assert told[0] == "Mail: Inbox" and told[1].endswith("…") and told[2] == "Notes" and told[3] == "Chrome: page 0, page 1, page 2, page 3 and 2 more"
    assert arrange.told_open("what is open", list) == "No windows are open."
    assert all(arrange.OPEN.fullmatch(t) for t in ("which apps are running", "show me my open windows", "what apps do i have open", "what do i have open"))
    assert not any(arrange.told_open(t, lambda: windows) for t in ("open windows settings", "what is open source", "what restaurants are open", "open the windows"))


def test_hiding_everything_else():
    for text in ("hide everything else", "minimize all other windows", "Hide the other apps", "minimize everything but this window"):
        assert commands.parse(text, apps) == [{"do": "key", "keys": commands.SHORTCUTS["hide everything else"]}], text
    assert commands.mac_shortcuts()["hide everything else"] == "cmd+alt+h"


def test_what_is_open_in_the_app(s):  # noqa: F811
    replies = []
    s.ui.reply = replies.append
    s.runner.apps = types.SimpleNamespace(windows=lambda: [("Inbox", "Mail")], find=lambda name: None)
    assert s.learn("Hey Cky, what windows are open?") and replies[0].startswith("Mail: Inbox")
