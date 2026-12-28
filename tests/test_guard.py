"""While anything is missing, nothing is heard, sent to Claude or done."""
import importlib
import sys
from types import SimpleNamespace as NS

import pytest

from cky.guard import KEYS, Guard
from cky.hands import Stopped
from tests.test_logic import s  # noqa: F401  a session with stand-ins

BOTH = ["Accessibility", "Screen Recording"]


class Watch:
    def __init__(self, good=True):
        self.good, self.started = good, 0

    def start(self):
        self.started += 1

    def works(self):
        return self.good and self.started > 0


@pytest.fixture
def g(s):  # noqa: F811
    s.shut, s.missing, s.told, s.asked = True, [], [], []
    s.watch = Watch()

    def lacking(ask, screen):
        s.asked.append(ask)
        return [m for m in s.missing if screen or m != "Screen Recording"]

    def on_open():
        s.shut = False
        s.told.append("open")

    def on_shut(gone):
        s.told.append(gone)
        s.shut_down()
    s.guard = Guard(s.runner.hands, s.watch, lacking, on_open, on_shut)
    return s


def nothing_happens(s):  # noqa: F811
    before = list(s.brain.asked), len(s.runner.hands.did)
    for words in ("scroll down", "what is this about", "start dictating", "hello there", "make it bigger"):
        s.heard(words)
        s.submit(words)
    with pytest.raises(Stopped):
        s.runner.run([{"do": "key", "keys": "enter"}])
    assert not s.runner.begin(s.runner.hands.stops)
    assert (s.brain.asked, len(s.runner.hands.did)) == before and s.dictation is None and not s.working


@pytest.mark.parametrize("missing", [["Accessibility"], ["Screen Recording"], BOTH])
def test_missing_at_the_start(g, missing):
    g.missing = missing
    for _ in range(3):
        g.guard.check()
    assert g.told == [missing] and not g.guard.open and not g.watch.started
    assert g.asked == [True, False, False]  # the system's own question comes once
    nothing_happens(g)
    g.missing = []
    g.guard.check()
    assert g.guard.open and g.told[-1] == "open" and g.watch.started == 1
    g.submit("what is this about")
    assert g.brain.asked


@pytest.mark.parametrize("missing", [["Accessibility"], ["Screen Recording"], BOTH])
def test_lost_while_working(g, missing):
    g.guard.check()
    g.brain.asked.append("a task")
    g.is_busy = True
    g.missing = missing
    for _ in range(Guard.SCREEN_EVERY):
        g.guard.check()
    assert g.brain.interrupted == 1 and g.runner.hands.stop.is_set()
    g.is_busy = False
    nothing_happens(g)
    g.missing = []
    g.guard.check()
    assert not g.guard.open  # only a fresh start helps


@pytest.mark.parametrize("before", [True, False])
def test_stop_keys_that_do_not_work(g, before):
    g.watch.good = before
    g.guard.check()
    if before:
        g.watch.good = False
        with pytest.raises(Stopped):  # even before the next check
            g.runner.run([{"do": "key", "keys": "enter"}])
        g.guard.check()
    assert g.told[-1] == [KEYS] and not g.guard.open
    nothing_happens(g)


@pytest.mark.parametrize("trusted,screen", [(True, True), (False, True), (True, False), (False, False)])
@pytest.mark.parametrize("ask", [True, False])
def test_what_a_mac_says(monkeypatch, trusted, screen, ask):
    prompts, requests = [], []
    monkeypatch.setitem(sys.modules, "ApplicationServices", NS(
        kAXTrustedCheckOptionPrompt="prompt", AXIsProcessTrustedWithOptions=lambda o: prompts.append(o["prompt"]) or trusted))
    monkeypatch.setitem(sys.modules, "Quartz", NS(CGPreflightScreenCaptureAccess=lambda: screen,
                                                 CGRequestScreenCaptureAccess=lambda: requests.append(1)))
    monkeypatch.delitem(sys.modules, "cky.mac_tree", raising=False)
    tree = importlib.import_module("cky.mac_tree")
    missing = tree.missing_permissions(ask=ask)
    assert missing == [name for name, ok in zip(BOTH, (trusted, screen)) if not ok]
    assert prompts == [ask] and len(requests) == (ask and not screen)
    assert all(tree.PAGES[name].startswith("x-apple.systempreferences:") for name in BOTH)
    monkeypatch.delitem(sys.modules, "cky.mac_tree")


@pytest.mark.parametrize("missing", [["Accessibility"], ["Screen Recording"], BOTH])
def test_the_bar(missing):
    from PySide6.QtWidgets import QApplication

    from cky.ui import Bar
    app = QApplication.instance() or QApplication([])
    bar, pages, mic = Bar(), [], []
    bar.page_clicked.connect(pages.append)
    bar.mic_clicked.connect(lambda: mic.append(1))
    bar.show_question("send it")
    bar.show_shut("Something is missing", missing)
    bar.show_status("Connected to Claude. Ready.")
    bar.show_question("send it")
    assert "Something is missing" in bar.message.text() and not bar.question.text()
    bar.mark.click()
    for button in bar.pages:
        button.click()
    assert pages == missing and not mic and not bar.entry.isEnabled()
    bar.show_open()
    bar.show_status("Ready")
    assert bar.message.text() == "Ready" and bar.entry.isEnabled() and not bar.pages
    bar.mark.click()
    assert mic
    app.processEvents()


def test_what_the_person_is_told():
    from cky.guard import what_to_do
    new, page = what_to_do(BOTH, "Cky", (27, 3))
    assert "System & App Protection Override and Screen Recording for Cky" in new and "Accessibility" not in new
    assert "everything on your Mac" in new and page == ["Privacy & Security", "Screen Recording"]
    middle, page = what_to_do(["Accessibility"], "Cky", (27, 1))
    assert "Device Control and Data Access" in middle and page == ["Privacy & Security"]
    for version in ((), (14, 5), (26, 0, 1)):
        old, page = what_to_do(["Accessibility"], "Terminal", version)
        assert "allows Accessibility for Terminal" in old and "everything you run in Terminal" in old and page == ["Accessibility"]
    assert "Terminal" not in what_to_do(["Screen Recording"], "Cky", (27, 3))[0]
    assert what_to_do([KEYS], "Cky")[1] == []
    assert all(len(what_to_do(BOTH, "Terminal", v)[0]) < 700 for v in ((), (27, 0), (27, 3)))
