"""Commands for the browser in front: what is understood, and that other apps are left alone."""
from types import SimpleNamespace

import pytest

from cky import browser, commands
from cky.notes import Notes
from cky.selection import Selection
from tests.test_speaker import s  # noqa: F401, s is a session


@pytest.mark.parametrize("said, what", [
    ("Hey Cky, copy the link to this page.", "link"), ("copy this page's address", "link"), ("copy the url", "link"), ("copy the address of this website", "link"),
    ("save this page for later", "save"), ("save this article to my notes", "save"), ("remember this page", "save"),
    ("go to the address bar", "bar"), ("open an incognito window", "private"), ("open a private window", "private"), ("new incognito tab", "private")])
def test_what_is_meant(said, what):
    assert browser.steps(said) == (what and [{"do": "browser", "what": what}])


@pytest.mark.parametrize("said", ["copy the link", "copy the address", "save this page", "save this", "open a new window", "copy this", "remember this", "open the page I saved"])
def test_the_rest_is_for_others(said):
    assert browser.steps(said) is None


@pytest.mark.parametrize("title, app, page, kind", [
    ("Garden ideas", "Google Chrome", "Garden ideas", "chrome"), ("Garden ideas and 3 more pages - Personal", "Microsoft\u200b Edge", "Garden ideas", "chrome"),
    ("Garden - Profile 1", "Microsoft Edge", "Garden", "chrome"), ("Garden ideas", "Mozilla Firefox", "Garden ideas", "firefox"), ("Garden ideas", "Safari", "Garden ideas", "safari")])
def test_which_browser(title, app, page, kind):
    assert browser.front((title, app)) == (page, kind)


class Pretend:
    """A browser with a clipboard."""
    pointer = None

    def __init__(self, address):
        self.address, self.copied, self.pressed = address, "before", []

    def press(self, keys):
        self.pressed.append(keys.replace("cmd", "ctrl"))
        if keys.endswith("+c") and self.pressed[-2] == "ctrl+l":
            self.copied = self.address

    def wait(self, seconds): pass
    def text(self): return self.copied
    def back(self, kept): self.copied = kept

    def take(self):
        kept, self.copied = self.copied, ""
        return kept


LONG = "https://example.org/a/1234567890123456"


def do(what, pc, notes=None, app="Google Chrome"):
    return browser.carry_out({"do": "browser", "what": what}, pc, lambda window: ("Garden ideas", app), pc, notes)


def test_copies_the_link():
    pc = Pretend(LONG)
    assert do("link", pc) == f"Copied: {LONG}" and pc.copied == LONG and pc.pressed[-1] == "escape"


def test_saves_and_opens_it_again(tmp_path):
    pc, notes = Pretend(LONG), Notes(tmp_path / "notes.json")
    assert do("save", pc, notes).startswith(f"Noted: Garden ideas: {LONG}") and pc.copied == "before"
    notes.said("take a note: buy stamps")
    assert browser.steps("open the page I saved", notes) == [{"do": "open", "target": LONG}] == browser.steps("open the article I saved about gardens", notes)
    assert browser.steps("open the page I saved about cheese", notes) is None
    step, = commands.backwards([{"do": "browser", "what": "save", "saved": True}])
    notes.said("delete my last note")
    notes.add("Another page", link=True)
    chosen = Selection(pc, pc)
    chosen.notes = notes
    chosen.carry_out(step, None)
    assert len(notes.all) == 1


def test_no_keys_in_other_apps_and_nothing_lost_without_an_address():
    pc = Pretend("just words")
    with pytest.raises(ValueError, match="isn't a browser"):
        do("link", pc, app="Microsoft Word")
    assert not pc.pressed
    with pytest.raises(ValueError, match="no address"):
        do("link", pc)
    assert pc.copied == "before"


def test_a_private_window():
    pc = Pretend("")
    do("private", pc)
    do("private", pc, app="Mozilla Firefox")
    assert pc.pressed == ["ctrl+shift+n", "ctrl+shift+p"]


def test_finding_and_repeating():
    parse = lambda text: commands.parse(text, lambda name: None)
    for text in ("find the word budget", "search this page for budget", "find budget on this page", "find the word “budget” in this document"):
        assert parse(text)[-1] == {"do": "type", "text": "budget"}, text
    assert parse("next match") == parse("find next") == parse("go to the next result") == [{"do": "key", "keys": commands.SHORTCUTS["next match"]}]
    assert parse("zoom in three times") == [{"do": "key", "keys": commands.SHORTCUTS["zoom in"], "times": 3}]
    assert parse("undo that twice")[0]["times"] == 2 and parse("save it twice") is None and parse("find the budget file") != parse("find the word budget")
    assert commands.mac_shortcuts()["next match"] == "cmd+g"


@pytest.mark.parametrize("said", ["copy the link to this page", "save this page for later", "remember this page", "go to the address bar"])
def test_in_the_app(s, said):  # noqa: F811
    assert not s.learn(said)  # neither the notes, nor what is taught, nor copying from the screen takes it


def test_it_asks_for_the_window_that_gets_the_keys():
    pc, asked = Pretend(LONG), []
    pc.pointer = SimpleNamespace(app=lambda: 77)
    browser.carry_out({"what": "link"}, pc, lambda window: asked.append(window) or ("Garden ideas", "Safari"), pc, None)
    assert asked == [77]


def test_a_window_that_stays_on_top_is_not_the_active_one(monkeypatch):
    import sys

    from cky import apps
    fake = SimpleNamespace(open_windows=lambda: [("Timer", "clock", 1), ("Garden - Google Chrome", "chrome", 2), ("x", "windowsterminal", 3)],
                           _shared=lambda: SimpleNamespace(GetForegroundWindow=lambda: 2))
    monkeypatch.setitem(sys.modules, "cky.windows_apps", fake)
    monkeypatch.setattr(sys, "platform", "win32")
    a = apps.Apps({"clock": "x"})
    assert a.active() == ("Garden", "Google Chrome") and a.active(1) == ("Timer", "Clock") and a.active(9) == ("", "")
    assert a.windows()[-1] == ("x", "Windows Terminal")
