"""Things done with the text that is selected."""
import threading
import time

import phrases
import pytest
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from cky import commands
from cky.selection import Selection, changed, numbers
from cky.ui import Borrowed


@pytest.mark.parametrize("words, how", [
    ("Make this uppercase", "upper"), ("put this in all caps", "upper"), ("turn the selected text into lowercase", "lower"), ("make this title case", "title"),
    ("capitalize this", "sentence"), ("put this in quotes", "quotes"), ("turn this into a bullet list", "bullets"), ("make this a numbered list", "numbers"),
    ("sort these lines alphabetically", "sort"), ("remove the line breaks", "join"), ("count the words", "count"), ("how many words is this?", "count"),
    ("how many words are in the selection", "count"), ("Google this.", "google"), ("look this up", "google"), ("search for the selected text", "google"),
    ("add up these numbers", "sum"), ("Add these up.", "sum"), ("what's the total of the selected numbers?", "sum"), ("average of these", "average"),
    ("what is the average of the selection", "average"), ("calculate this", "math"), ("read the selection to me", "aloud"), ("read the selected text out loud", "aloud"),
    ("paste without formatting", "plain"), ("paste this as plain text", "plain"), ("paste and match style", "plain")])
def test_understands(words, how):
    assert phrases.run(words) == [{"do": "selected", "how": how}]


@pytest.mark.parametrize("words", ["make this better", "make this shorter", "google it", "search the web for them", "sort this table by price", "sort this out",
                                   "make this bigger", "count the emails", "make it uppercase", "number this house", "solve this puzzle", "add these to the cart", "calculate this month's rent"])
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
def work(monkeypatch):
    monkeypatch.setattr(Selection, "PASTE_S", 0.05)
    app = QApplication.instance() or QApplication([])
    borrowed = Borrowed(app.clipboard())

    def run(selected, how, opened=None, step=None, **more):
        hands, step, got = Hands(borrowed, selected), {"do": "selected", "how": how, **(step or {})}, []

        selection = Selection(borrowed, hands)
        for name, value in more.items():
            setattr(selection, name, value)

        def there():  # on a thread of its own, as in the app
            try:
                got.append(selection.carry_out(step, opened))
            except ValueError as e:
                got.append(e)
        t = threading.Thread(target=there)
        t.start()
        while t.is_alive() or selection._giving and selection._giving.is_alive():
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


@pytest.mark.parametrize("text, found", [
    ("Rent\t$1,250.00\nPower\t80.5\nRefund\t-20", [1250, 80.5, -20]), ("(45) and 5", [-45, 5]), ("1.234,50 € and 3,5", [1234.5, 3.5]), ("2026-01-05 12:30 4 items", [4]),
    ("up 5% to 20, or 5 % of 3", [20, 3]), ("item3 v2.0 7.", [7]), ("(see 12 people)", [12]), ("1.2.3 and 1/2", []), ("−$5", [-5])])
def test_finds_amounts(text, found):
    assert [float(n) for n in numbers(text)] == found


def test_adds_up_and_keeps_the_result(work):
    from cky.quick import Quick
    quick = Quick()
    assert work[1]("10\n20.5\n-3", "sum", quick=quick)[0] == "The 3 numbers add up to 27.5."
    assert quick.steps("type the answer") == [{"do": "type", "text": "27.5"}]
    assert work[1]("10\n20", "average", quick=quick)[0] == "The average of the 2 numbers is 15."
    assert "several numbers" in str(work[1]("only 5", "sum", quick=quick)[0])
    assert work[1](" 12 * (4+1) = ", "math", quick=quick)[0].endswith("= 60")
    assert "isn't a sum" in str(work[1]("hello", "math", quick=quick)[0])


def test_reads_aloud(work):
    from types import SimpleNamespace

    from cky.reading import Reading
    read = []
    speaker = SimpleNamespace(voice=True, read=lambda parts, begun: read.extend(parts))
    told = work[1]("The title\nIt goes on\nover two lines[3]. Then ends", "aloud", read=Reading(None, speaker).text)[0]
    assert told.startswith("Reading") and " ".join(read) == "The title. It goes on over two lines. Then ends"


def test_pastes_plain(work):
    clipboard, run = work
    data = QMimeData()
    data.setText("mine")
    data.setHtml("<b>mine</b>")
    clipboard.setMimeData(data)
    told, hands, step = run("other", "plain")
    assert hands.pressed == ["v"] and hands.selected == "mine" and step["changed"] and "<b>" in clipboard.mimeData().html()
    clipboard.clear()
    assert "no text on the clipboard" in str(run("other", "plain")[0])


def test_what_is_copied_meanwhile_stays(work):
    clipboard, run = work
    clipboard.setText("before")
    press = Hands.press

    def copies_after(self, keys, times=1):
        press(self, keys, times)
        if keys[-1] == "v":
            self.clipboard.give("new copy")
    try:
        Hands.press = copies_after
        run("one", "upper")
    finally:
        Hands.press = press
    assert clipboard.text() == "new copy"


def test_leaves_terminals_alone(monkeypatch):
    from types import SimpleNamespace

    from cky import runner
    monkeypatch.setattr(runner.sys, "platform", "win32")
    for title in ("Administrator: Windows PowerShell", "Command Prompt - ping"):
        r = SimpleNamespace(hands=SimpleNamespace(check=lambda: None), on_step=lambda s: None, selection=object(), eye=SimpleNamespace(scene=SimpleNamespace(title=title)))
        with pytest.raises(ValueError, match="terminal"):
            runner.Runner._step(r, {"do": "selected", "how": "upper"}, True)
