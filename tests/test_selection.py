"""Things done with the text that is selected."""
import threading
import time

import phrases
import pytest
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from cky import commands
from cky.selection import Selection, changed
from cky.ui import Borrowed


@pytest.mark.parametrize("words, how", [
    ("Make this uppercase", "upper"), ("put this in all caps", "upper"), ("turn the selected text into lowercase", "lower"), ("make this title case", "title"),
    ("capitalize this", "sentence"), ("put this in quotes", "quotes"), ("turn this into a bullet list", "bullets"), ("make this a numbered list", "numbers"),
    ("sort these lines alphabetically", "sort"), ("remove the line breaks", "join"), ("count the words", "count"), ("how many words is this?", "count"),
    ("how many words are in the selection", "count"), ("Google this.", "google"), ("look this up", "google"), ("search for the selected text", "google")])
def test_understands(words, how):
    assert phrases.run(words) == [{"do": "selected", "how": how}]


@pytest.mark.parametrize("words", ["make this better", "make this shorter", "google it", "search the web for them", "sort this table by price", "sort this out",
                                   "make this bigger", "count the emails", "make it uppercase", "number this house"])
def test_leaves_the_rest_to_claude(words):
    assert phrases.run(words) is None


@pytest.mark.parametrize("how, text, new", [
    ("upper", " Straße one\n", " STRASSE ONE\n"), ("title", "the lord of the rings: don't look up", "The Lord of the Rings: Don't Look up"),
    ("title", "HELLO THERE", "Hello There"), ("title", "my iPhone case", "My iPhone Case"), ("sentence", "hello there. how are you?", "Hello there. How are you?"),
    ("sentence", "STOP IT. NOW", "Stop it. Now"), ("quotes", "hello ", "“hello” "), ("brackets", "or not", "(or not)"), ("bullets", "milk\n- eggs\n\n2. tea", "• milk\n• eggs\n\n• tea"),
    ("numbers", "a\n• b\n\nc", "1. a\n2. b\n\n3. c"), ("sort", "pear\nApple\n\nfig", "Apple\nfig\npear"), ("join", "one\n two\n\nthree", "one two three"),
    ("bullets", "1.5 liters", "• 1.5 liters")])
def test_changes(how, text, new):
    assert changed(text, how) == new


class Hands:
    """An app with some text selected."""

    def __init__(self, clipboard, selected):
        self.clipboard, self.selected, self.pressed = clipboard, selected, []

    def press(self, keys, times=1):
        self.pressed.append(keys[-1])
        if keys[-1] == "c" and self.selected:
            self.clipboard.give(self.selected)
        elif keys[-1] == "v":
            self.selected = self.clipboard.text()

    def wait(self, seconds):
        time.sleep(min(seconds, 0.02))


@pytest.fixture
def work():
    app = QApplication.instance() or QApplication([])
    borrowed = Borrowed(app.clipboard())

    def run(selected, how, opened=None):
        hands, step, got = Hands(borrowed, selected), {"do": "selected", "how": how}, []

        def there():  # on a thread of its own, as in the app
            try:
                got.append(Selection(borrowed, hands).carry_out(step, opened))
            except ValueError as e:
                got.append(e)
        t = threading.Thread(target=there)
        t.start()
        while t.is_alive():
            app.processEvents()
        return got[0], hands, step
    return app.clipboard(), run


def test_changes_the_selection_and_keeps_the_clipboard(work):
    clipboard, run = work
    data = QMimeData()
    data.setText("mine")
    data.setHtml("<b>mine</b>")
    clipboard.setMimeData(data)
    told, hands, step = run("one two", "upper")
    assert told == "Done." and hands.selected == "ONE TWO" and hands.pressed == ["c", "v"]
    assert clipboard.text() == "mine" and "<b>mine</b>" in clipboard.mimeData().html()
    assert commands.backwards([step]) == [{"do": "key", "keys": commands.SHORTCUTS["undo"], "times": 1}]


def test_a_picture_on_the_clipboard_stays(work):
    clipboard, run = work
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    clipboard.setImage(image)
    assert run("one two, three", "count")[0] == "3 words and 14 characters."
    assert clipboard.image().pixelColor(1, 1) == QColor("red")


def test_nothing_selected(work, monkeypatch):
    monkeypatch.setattr(Selection, "COPY_S", 0.1)
    clipboard, run = work
    clipboard.setText("mine")
    told, hands, step = run("", "upper")
    assert "no text is selected" in str(told) and hands.pressed == ["c"] and clipboard.text() == "mine" and commands.backwards([step]) is None


def test_searches(work):
    opened = []
    assert work[1]("fresh\nbasil & mint", "google", opened.append)[0] == "Here is what Google finds."
    assert opened == ["https://www.google.com/search?q=fresh+basil+%26+mint"]
    assert "too much" in str(work[1]("long " * 100, "google", opened.append)[0]) and len(opened) == 1


def test_leaves_terminals_alone(monkeypatch):
    from types import SimpleNamespace

    from cky import runner
    monkeypatch.setattr(runner.sys, "platform", "win32")
    for title in ("Administrator: Windows PowerShell", "Command Prompt - ping"):
        r = SimpleNamespace(hands=SimpleNamespace(check=lambda: None), on_step=lambda s: None, selection=object(), eye=SimpleNamespace(scene=SimpleNamespace(title=title)))
        with pytest.raises(ValueError, match="terminal"):
            runner.Runner._step(r, {"do": "selected", "how": "upper"}, True)
