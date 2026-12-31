"""Pages of the computer's settings, the free space, and the clipboard."""
import sys

import phrases
import pytest

from cky import commands, pages


@pytest.mark.parametrize("words, mac, windows", [
    ("Open the Bluetooth settings.", "com.apple.BluetoothSettings", "bluetooth"), ("hey Cky, open Wi-Fi settings", "com.apple.wifi-settings-extension", "network-wifi"),
    ("go to the display settings please", "com.apple.Displays-Settings.extension", "display"), ("open settings for sound", "com.apple.Sound-Settings.extension", "sound"),
    ("open system settings", "", ""), ("show me the computer's privacy & security settings", "com.apple.settings.PrivacySecurity.extension", "privacy"),
    ("open Windows Update settings", "com.apple.Software-Update-Settings.extension", "windowsupdate"), ("open keyboard preferences", "com.apple.Keyboard-Settings.extension", "typing")])
def test_opens_the_page(words, mac, windows, monkeypatch):
    for system, start, page in (("darwin", "x-apple.systempreferences:", mac), ("win32", "ms-settings:", windows)):
        monkeypatch.setattr(sys, "platform", system)
        (step,) = pages.steps(words)
        assert step["do"] == "settings" and pages.address(step["page"]) == start + page


@pytest.mark.parametrize("words", ["open settings", "open the privacy settings", "go to my account settings", "open the Slack settings", "open the bluetooth menu", "change the display settings", "open your settings", "sound settings are wrong"])
def test_leaves_other_settings(words):
    assert pages.steps(words) is None


def test_our_own_settings_stay_ours():
    assert commands.SETTINGS.fullmatch("open your settings") and not commands.SETTINGS.fullmatch("open bluetooth settings")


class Clipboard:
    def __init__(self, text):
        self.held = text

    def text(self):
        return self.held

    def give(self, text):
        self.held = text


def test_the_clipboard():
    board = Clipboard("one\n two")
    assert pages.said("What's on my clipboard?", board) == "“one two”" == pages.said("what did I copy?", board)
    assert pages.said("clear the clipboard", board) and board.held == ""
    assert pages.said("read my clipboard", board) == "There is no text on your clipboard."
    assert len(pages.said("read my clipboard", Clipboard("word " * 200))) < 310
    assert pages.said("paste the clipboard", board) is None


@pytest.mark.parametrize("words", ["How much storage is left?", "how much disk space do I have left", "how much free space is left on my Mac", "is my disk full?", "how full is my drive"])
def test_the_free_space(words):
    assert pages.said(words).endswith(" is free.")


@pytest.mark.parametrize("words", ["how much is left", "how much space is between the lines", "how much time is left", "is my order full", "is my computer", "how much room is left"])
def test_other_questions(words):
    assert pages.said(words) is None


def test_sizes(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    assert [pages._size(n) for n in (5_000_000, 1_500_000_000, 250_000_000_000, 994_000_000_000, 2_000_000_000_000)] == ["5 MB", "1.5 GB", "250 GB", "994 GB", "2 TB"]


@pytest.mark.parametrize("words, said", [("print this page", "print this page"), ("bookmark this site", "bookmark this page"), ("reset the zoom", "reset the zoom"), ("exit full screen", "full screen"),
                                         ("make this full screen", "full screen")])
def test_more_keys(words, said):
    assert phrases.run(words) == [{"do": "key", "keys": commands.SHORTCUTS[said]}]


@pytest.mark.parametrize("words", ["print two copies of this page in color", "bookmark the third result", "print this photo at the shop"])
def test_what_takes_more(words):
    assert phrases.run(words) is None
