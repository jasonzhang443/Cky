"""Everyday commands that are a few keys each: what is meant, and what is left to Claude."""
import types

import pytest

from cky import browser, commands, folders, quickkeys
from cky.hands import parse_combo
from tests.test_speaker import s, until  # noqa: F401, s is a session


def keys(text, mac=False):
    steps = quickkeys.steps(commands.plain(text), mac)
    return steps and " ".join(s.get("keys", s["do"]) for s in steps)


@pytest.mark.parametrize("said, windows, mac", [
    ("Make this bold", "ctrl+b", "cmd+b"), ("make it italic", "ctrl+i", "cmd+i"), ("underline this", "ctrl+u", "cmd+u"),
    ("go to the end of the line", "end", "cmd+right"), ("go to the beginning of the document", "ctrl+home", "cmd+up"), ("back to the top", "ctrl+home", "cmd+up"),
    ("Delete this line.", "home shift+end backspace", "cmd+left cmd+shift+right backspace"), ("select the last word", "ctrl+shift+left", "alt+shift+left"),
    ("next slide", "pagedown", "pagedown"), ("open the emoji picker", "win+.", "ctrl+cmd+space"), ("show all my windows", "win+tab", "ctrl+up"),
    ("go back to the last app", "alt+tab", "cmd+tab"), ("quit this app", "alt+f4", "cmd+q"), ("take a screenshot of part of the screen", "win+shift+s", "cmd+shift+4"),
    ("open the start menu", "ctrl+escape", None), ("open spotlight", "win+s", "cmd+space")])
def test_what_is_pressed(said, windows, mac):
    assert keys(said) == windows and keys(said, mac=True) == mac


def test_all_of_them_are_keys():
    for _, windows, mac in quickkeys.ASKS:
        for combo in f"{windows} {mac or ''}".replace("None", "").split():
            assert parse_combo(combo), combo
    for _, _, combos in browser.TOOLS:
        assert len(combos) == 4 and all(parse_combo(c) for c in combos)


@pytest.mark.parametrize("said", ["bold", "make the title bold", "delete this", "delete the line about rent", "close this", "close everything", "quit", "select this", "go to the end of the street",
                                  "next", "click the red one", "go left", "shut down", "restart the computer"])
def test_what_is_left_to_claude(said):
    assert keys(said) is None


def test_clicking_where_the_mouse_is():
    assert commands.parse("right click here", lambda n: None) == [{"do": "click", "here": True, "button": "right"}]
    assert commands.parse("double click", lambda n: None) == [{"do": "click", "here": True, "count": 2}]


def test_more_ways_to_say_it():
    parse = lambda text: commands.parse(text, lambda n: None)
    assert parse("press the down arrow three times") == [{"do": "key", "keys": "down", "times": 3}] == parse("press arrow down three times")
    assert parse("lower the volume")[0]["keys"] == "volumedown"
    assert parse("what's the weather")[0]["target"].endswith("?q=weather")
    assert parse("What's the weather like in New York tomorrow?")[0]["target"].endswith("?q=weather+New+York+tomorrow")
    deleted = parse("delete this line")
    assert commands.backwards(deleted) == [{"do": "key", "keys": commands.SHORTCUTS["undo"]}]


def test_small_talk_and_turning_the_microphone_off(s):  # noqa: F811
    replies, off = [], []
    s.ui.reply, s.on_deaf = replies.append, lambda: off.append(1)
    assert s.learn("Thank you!") and replies == ["You're welcome."]
    assert s.learn("good morning") and replies[-1].startswith("Good morning.")
    assert s.learn("stop listening") and off and "microphone is off" in replies[-1]
    s.learn("when I say good morning, open Slack")
    assert not s.learn("good morning")


@pytest.mark.parametrize("app, pressed", [("Google Chrome", "cmd+y"), ("Mozilla Firefox", "cmd+shift+h"), ("Safari", "cmd+y")])
def test_pages_of_the_browser(monkeypatch, app, pressed):
    monkeypatch.setattr(browser.sys, "platform", "darwin")
    step, = browser.steps("open my history")
    did = []
    told = browser.carry_out(step, types.SimpleNamespace(pointer=None, press=did.append), lambda window: ("x", app), None, None)
    assert did == [pressed] and told == "Here is your history."


def test_the_last_screenshot(tmp_path, monkeypatch):
    import os
    monkeypatch.setattr(folders, "where", lambda name: tmp_path)
    monkeypatch.setattr(folders.sys, "platform", "linux")
    assert folders.steps("open my last screenshot") == [{"do": "folder", "name": "Screenshots", "newest": "open"}]
    assert folders.newest_screenshot() is None
    for n, name in enumerate(("Screenshot 2027-01-01 at 9.00.00.png", "Bildschirmfoto 2027-01-02 um 09.00.00.png", "holiday.png")):
        (tmp_path / name).write_bytes(b"x")
        os.utime(tmp_path / name, (1000 + n, 1000 + n))
    assert folders.newest_screenshot().name.startswith("Bildschirmfoto")


def test_a_click_goes_where_the_mouse_is():
    from cky.runner import Runner
    clicks = []
    hands = types.SimpleNamespace(check=lambda: None, mouse=types.SimpleNamespace(position=(40.4, 50.0)), click=lambda *a, **more: clicks.append(a))
    eye = types.SimpleNamespace(area={"left": 0, "top": 0}, width=100, height=100)
    runner = Runner.__new__(Runner)
    runner.hands, runner.eye, runner.on_step, runner.before_click = hands, eye, lambda step: None, lambda x, y: None
    runner._step({"do": "click", "here": True, "button": "right"}, True)
    assert clicks == [(40, 50, "right", 1, "")]


@pytest.mark.parametrize("hold", ["", "shift"])
def test_a_click_where_the_mouse_is_is_a_real_one(monkeypatch, hold):
    """Pressing a text field for the person would only give it the keyboard, and leave the cursor where it was."""
    from cky.hands import Hands
    asked, real = [], []
    hands = Hands.__new__(Hands)
    hands.pointer = types.SimpleNamespace(click=lambda *a: asked.append(a) or False)
    hands.glide, hands.on_tap, hands._borrow = lambda x, y: None, lambda: None, lambda act: act()
    hands._click = lambda *a: real.append(a)
    hands.click(4, 5, hold=hold, here=True)
    assert real == [(4, 5, "left", 1, hold)]
    assert asked == [(4, 5, "left", 1, hold or "here", False)]  # it is told of the window, and presses nothing itself
