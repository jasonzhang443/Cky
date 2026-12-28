"""The setup guide goes through what is missing, one step at a time, and never decides anything for the person."""
import time

import pytest
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from cky import account, addon, permissions
from cky import guide as guides
from cky.config import Settings
from cky.guide import Guide, beside_bar, connect_key, explained
from cky.look import Look, skin
from cky.ui import Bar

MAC = ("microphone", "screen", "control")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wait(app, done, s=5):
    end = time.monotonic() + s
    while not done() and time.monotonic() < end:
        app.processEvents()
        time.sleep(.005)
    assert done()


@pytest.fixture
def g(app, monkeypatch):
    monkeypatch.setattr(permissions, "mac_version", lambda: (27, 3))
    monkeypatch.setattr(Guide, "LOOK_S", .02)
    monkeypatch.setattr(Guide, "MOVE_ON_MS", 60)
    monkeypatch.setattr(Guide, "WAIT_MS", 150)
    allowed, asked = dict.fromkeys(MAC, "missing"), []
    guide = Guide(Settings(), look=lambda: dict(allowed), ask=asked.append, steps=MAC, system="darwin", claude=False)
    guide.set_look(Look(), skin(Look(), False))
    guide.allowed, guide.asked, guide.again, guide.closed = allowed, asked, [], []
    guide.start_again.connect(lambda: guide.again.append(1))
    guide.finished.connect(lambda: guide.closed.append(1))
    yield guide
    guide.close()


def test_one_step_after_the_other(app, g):
    g.open()
    for name in MAC:
        wait(app, lambda: g.at == name)
        assert name not in g.asked  # the system only asks after a press on the button
        g.go.click()
        assert g.asked[-1] == name and not g.steps[name].done
        g.allowed[name] = "allowed"
        wait(app, lambda: g.steps[name].done)
    wait(app, lambda: g.at == "start")
    g.set_open(True)  # the app could start without being opened again
    app.processEvents()
    g.tried("scroll")
    assert not g.steps["try"].done
    g.tried("stop")
    assert g.steps["try"].done and "ready" in g.title.text() and not g.again
    g.go.click()
    assert not g.isVisible() and g.closed


@pytest.mark.parametrize("state", ["restart", "allowed"])
def test_it_starts_the_app_again_if_that_is_needed(app, g, state):
    g.allowed.update(microphone="allowed", screen=state, control="allowed")
    g.open()
    wait(app, lambda: g.again)
    assert g.again == [1]
    g._again()
    assert g.again == [1]


def test_it_does_not_start_the_app_again_and_again(app, g):
    g.tired = True
    g.allowed.update(dict.fromkeys(MAC, "allowed"))
    g.open()
    wait(app, lambda: g.at == "start")
    end = time.monotonic() + .5
    while time.monotonic() < end:
        app.processEvents()
    assert not g.again and "press −" in g.why.text()
    g.go.click()
    assert g.again == [1]


def test_a_permission_that_is_taken_away_again(app, g):
    g.allowed.update(dict.fromkeys(MAC, "allowed"))
    g.open()
    wait(app, lambda: g.at == "start")
    g.allowed["screen"] = "missing"
    wait(app, lambda: g.at == "screen")
    end = time.monotonic() + .4
    while time.monotonic() < end:
        app.processEvents()
    assert not g.again and not g.steps["screen"].done


def test_without_a_microphone(app, g):
    g.allowed.update(screen="allowed", control="allowed")
    g.open()
    wait(app, lambda: g.known)
    assert g.at == "microphone"
    g.skip.click()
    assert g.at == "start"
    g.set_open(True)
    assert g.at == "try"
    assert "Type “scroll down”" in g.how.text()


def test_lost_while_working(app, g):
    g.set_open(True)
    g.set_open(False)
    g.allowed.update(dict.fromkeys(MAC, "allowed"))
    g.open()
    wait(app, lambda: g.again)
    assert g.over


@pytest.mark.parametrize("version,name", [((14, 6), "Accessibility"), ((26, 1), "Accessibility"),
                                          ((27, 1), "Device Control and Data Access"), ((27, 3), "System & App Protection Override"),
                                          ((28, 0), "System & App Protection Override")])
def test_the_names_on_each_macos(monkeypatch, version, name):
    monkeypatch.setattr(permissions, "mac_version", lambda: version)
    _, how, warning = explained("control", "darwin")
    assert any(name in line for line in how) and any("Privacy & Security" in line for line in how) == (version >= (27, 3)) and "read and control" in warning
    assert ("everything on your Mac" in warning) == (version >= (27, 3))
    assert "Terminal" in warning  # these tests run from source


def test_it_stays_on_the_screen_beside_the_bar(app, g):
    for place in ("top left", "top right", "bottom center"):
        bar = Bar()
        look = Look(place=place)
        bar.set_look(look, skin(look, False))
        bar.show()
        app.processEvents()
        g.hide()
        g.open(bar)
        app.processEvents()
        area = app.primaryScreen().availableGeometry()
        assert area.contains(g.geometry()) and not g.geometry().intersects(bar.geometry()), place
        bar.close()


@pytest.mark.parametrize("width,height", [(1280, 800), (1440, 900), (1920, 1080)])
def test_the_bar_stays_free_on_small_screens(width, height):
    area = QRect(0, 25, width, height - 25)
    for x in (12, (width - 430) // 2, width - 442):
        for y, high in ((37, 60), (height - 72, 60), (height - 312, 300)):  # small, and grown for a long answer
            bar = QRect(x, y, 430, high)
            place = beside_bar(area, bar, 380)
            assert area.contains(place) and place.width() >= 380 and not place.intersects(bar), (x, y)


def test_on_windows(app):
    guide = Guide(Settings(), look=lambda: {"microphone": "missing"}, ask=lambda s: None, steps=("microphone",), system="win32", claude=False)
    guide.set_look(Look(), skin(Look(), False))
    guide.open()
    app.processEvents()
    assert guide.at == "microphone" and not guide.blocked and "desktop apps" in guide.how.text()
    guide.close()


KEY = "sk-ant-" + "api03-" + "x" * 40


@pytest.fixture
def c(app, monkeypatch):
    """The guide of the public app where all is allowed, with a stand-in for Anthropic, the browser and Claude Code."""
    monkeypatch.setattr(Guide, "LOOK_S", .02)
    monkeypatch.setattr(Guide, "MOVE_ON_MS", 60)
    monkeypatch.setattr(Settings, "save", lambda self: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(permissions, "mac_version", lambda: (27, 3))
    kept, pages, opened = [], [], []
    monkeypatch.setattr(account, "problem_with", lambda key: "" if key == KEY else "invalid x-api-key")
    monkeypatch.setattr(account, "save_key", kept.append)
    monkeypatch.setattr(guides, "browse", pages.append)
    guide = Guide(Settings(), look=lambda: dict.fromkeys(MAC, "allowed"), ask=lambda s: None, steps=MAC, system="darwin", claude=True)
    guide.program = None
    monkeypatch.setattr(addon, "claude_code", lambda: guide.program)
    monkeypatch.setattr(addon, "open_window", lambda: opened.append(1) or guide.trouble)
    guide.kept, guide.pages, guide.opened, guide.trouble, guide.news_of = kept, pages, opened, "", []
    guide.connected.connect(lambda: guide.news_of.append(1))
    guide.set_look(Look(), skin(Look(), False))
    guide.set_open(True)
    yield guide
    guide.close()


def test_connecting_with_a_key(app, c):
    c.open()
    wait(app, lambda: c.at == "claude")
    c.go.click()
    assert c.pages == [account.KEYS_PAGE]
    c.entry.setText("sk-ant-" + "api03-" + "y" * 40)
    c.go.click()
    assert not c.go.isEnabled()
    wait(app, lambda: "doesn't know this key" in c.news.text())
    assert not c.kept and c.entry.text() and c.at == "claude"
    c.entry.setText(f"  {KEY}\n")
    c.go.click()
    wait(app, lambda: c.at == "try")
    assert c.kept == [KEY] and c.news_of == [1] and not c.entry.text() and c.steps["claude"].done


def test_a_key_is_never_shown(app, c, monkeypatch):
    c.open()
    wait(app, lambda: c.at == "claude")
    assert c.entry.echoMode() == c.entry.EchoMode.Password

    def fails(key):
        raise OSError(f"add-generic-password -w {key}")
    monkeypatch.setattr(account, "save_key", fails)
    c.entry.setText(KEY)
    c.go.click()
    wait(app, lambda: "did not keep it" in c.news.text())
    assert KEY not in c.news.text()
    c.close()
    assert not c.entry.text()


def test_a_plan_sign_in_is_refused(c, monkeypatch):
    asked = []
    monkeypatch.setattr(account, "problem_with", asked.append)
    assert "not an API key" in connect_key("sk-ant-" + "oat01-" + "x" * 40)
    assert "whole API key" in connect_key("sk-ant-" + "api03-\nabc" + "x" * 30)
    assert not asked and not c.kept


def test_connecting_the_persons_own_claude_code(app, c):
    c.open()
    wait(app, lambda: c.at == "claude")
    c.way_buttons["code"].click()
    wait(app, lambda: c.go.text() == "Get Claude Code")
    c.go.click()
    assert c.pages == [addon.GET_IT]
    c.program = "/bin/claude"
    c._find()  # as on coming back to the window
    wait(app, lambda: c.go.text() == "Open Claude Code")
    assert "sign in" in c.how.text() and "Yes, I trust this folder" in c.how.text() and "development channel" in c.how.text()
    assert not c.opened
    c.trouble = "The window did not open."
    c.go.click()
    wait(app, lambda: c.news.text() == c.trouble)
    c.trouble = ""
    c.go.click()
    wait(app, lambda: "Answer the questions" in c.news.text())
    assert c.at == "claude" and not c.steps["claude"].done
    c.set_claude("code")
    wait(app, lambda: c.at == "try")
    assert c.steps["claude"].done and not c.kept


def test_claude_can_wait(app, c):
    c.open()
    wait(app, lambda: c.at == "claude")
    c.skip.click()
    assert c.at == "try" and not c.steps["claude"].done


def test_only_connecting_claude(app, c, monkeypatch):
    c.set_claude("key")
    c.open(only_claude=True)
    assert c.at == "claude" and c.go.text() == "Done" and c.skip.isHidden()
    end = time.monotonic() + .3
    while time.monotonic() < end:
        app.processEvents()
    c.entry.setText(KEY)
    assert c.at == "claude" and c.go.text() == "Connect"
    c.go.click()
    wait(app, lambda: c.kept)
    wait(app, lambda: c.go.text() == "Done")
    c.go.click()
    assert not c.isVisible()


def test_permissions_come_before_claude(app, c):
    c.set_open(False)
    c.open(only_claude=True)
    wait(app, lambda: c.at == "start")
