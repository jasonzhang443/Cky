"""Closing and hiding apps by name, and commands in one sentence that different parts of the app carry out."""
import sys
import types

import pytest

from cky import commands, computer
from cky.apps import Apps, windows_of
from tests.test_logic import s  # noqa: F401, a session with a real runner
from tests.test_speaker import until


def meant(text, on_screen=lambda words: 0):
    return commands.parse(text, lambda n: n.lower().strip(" .") in ("chrome", "slack", "notes", "spotify") and n, on_screen, computer.steps)


@pytest.mark.parametrize("text,steps", [
    ("Close Chrome.", [("close", "Chrome")]), ("hey cky, quit the Slack app please", [("close", "Slack")]), ("minimize Spotify", [("hide", "Spotify")]),
    ("close Chrome and Slack", [("close", "Chrome"), ("close", "Slack")]), ("hide Slack, and then open Notes", [("hide", "Slack"), ("open", "Notes")])])
def test_which_app(text, steps):
    assert [(x["do"], x["target"]) for x in meant(text)] == steps


@pytest.mark.parametrize("text", ["close everything", "close the milk", "close Chrome without saving", "close Cky", "hide the second row", "close Chrome and write to Ada"])
def test_the_rest_is_left_to_claude(text):
    assert meant(text) is None


def test_a_button_with_that_very_name_comes_first():
    assert meant("close Notes", lambda words: words == "close notes") is None
    assert meant("close this window")[0]["do"] == "key"


def test_different_kinds_in_one_sentence():
    assert [x["do"] for x in meant("Set the volume to 30 and open Spotify")] == ["volume", "open"]
    assert [x["do"] for x in meant("close Slack and lock the screen")] == ["close", "lock"]


def test_only_windows_of_the_app_itself():
    windows = [("Notes on Chrome - Mozilla Firefox", "firefox", 1), ("Inbox - Google Chrome", "chrome", 2), ("Docs - Google Chrome", "chrome", 3),
               ("Calculator", "ApplicationFrameHost", 4), ("Settings", "ApplicationFrameHost", 5), ("Program Manager", "explorer", 6), ("Downloads - File Explorer", "explorer", 7)]
    assert windows_of(windows, "Chrome") == [2, 3] and windows_of(windows, "calculator") == [4]
    assert windows_of(windows, "notes") == [] and windows_of(windows, "explorer") == [7]


@pytest.fixture
def desk(monkeypatch):
    """Windows, as far as closing goes: Slack closes, and Notes has something to ask."""
    open_now, did = [("Inbox | Slack", "slack", 1), ("Unsaved - Notes", "notes", 2)], []

    def close(window):
        did.append(window)
        if window == 1:
            open_now.pop(0)
    fake = types.SimpleNamespace(open_windows=lambda: list(open_now), ask_to_close=close, minimize=lambda w: did.append(-w))
    monkeypatch.setitem(sys.modules, "cky.windows_apps", fake)
    monkeypatch.setattr("cky.apps.sys", types.SimpleNamespace(platform="win32"))
    return did


def test_it_says_what_became_of_it(desk):
    apps = Apps({})
    assert apps.close("Slack", lambda s: None) == "Slack is closed."
    assert apps.close("Slack", lambda s: None) == "Slack isn't open."
    assert apps.close("Notes", lambda s: None).startswith("I asked Notes to close, but it is still open.")
    assert apps.hide("Notes") == "Notes is out of the way." and desk == [1, 2, -2]


def test_undo_brings_it_back_unless_it_was_not_open():
    done = {"do": "close", "target": "Slack", "told": "Slack is closed."}
    assert commands.backwards([done]) == [{"do": "switch", "target": "Slack"}]
    assert commands.backwards([done | {"told": "Slack isn't open."}]) is None


def test_in_a_session(s):
    told = []
    s.ui.reply = told.append
    s.runner.apps = types.SimpleNamespace(find=lambda n: n.lower() == "slack" and n, close=lambda t, wait: f"{t} is closed.")
    s.submit("close Slack")
    assert until(lambda: told) and told == ["Slack is closed."]
