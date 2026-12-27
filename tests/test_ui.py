"""The bar keeps its safety controls on screen in every look."""
import itertools

import pytest
from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication

from cky import ui
from cky.look import Look, Looks, restyled, skin

LONG = "Send the quarterly numbers to everyone on the finance list, with the attachment. " * 9


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def settle(app, bar):
    bar.change.stop()
    bar._part_way(1.0)
    for _ in range(4):
        app.processEvents()


def test_stop_and_approval_are_always_reachable(app):
    bar = ui.Bar()
    bar.show()
    area = app.primaryScreen().availableGeometry()
    for scale, width, text, compact, place in itertools.product((.75, 1, 2), (320, 760), (.85, 1.6), (False, True), ("top right", "middle center", "bottom left")):
        bar.set_look(restyled(Look(), dict(scale=scale, width=width, text_size=text, compact=compact, place=place)), True)
        bar.set_busy(True)
        bar.show_said(LONG)
        bar.show_status(LONG)
        bar.show_question(LONG)
        settle(app, bar)
        for button, words in ((bar.stop, "Stop"), (bar.approve, "Approve"), (bar.decline, "Don't do it")):
            spot = QRect(button.mapToGlobal(QPoint()), button.size())
            assert button.isVisible() and button.text() == words
            assert area.contains(spot), (scale, width, text, compact, place, spot)
            assert button.width() >= button.sizeHint().width() and button.height() >= button.sizeHint().height()
        assert bar.question.height() >= bar.question.heightForWidth(bar.question.width())
        bar.show_question("")
        bar.set_busy(False)
        assert not bar.stop.isVisible() and not bar.approve.isVisible()
    bar.close()


def test_a_change_shows_at_once_and_keeps_what_was_typed(app):
    bar = ui.Bar()
    bar.show()
    bar.entry.setText("half a sentence")
    bar.show_word("listening")
    before = bar.width()
    bar.set_look(restyled(Look(), {"scale": 1.5, "words": {"listening": "All ears", "hint": "Hi"}}), False)
    assert bar.message.text() == "All ears" and bar.entry.placeholderText() == "Hi"
    settle(app, bar)
    assert bar.width() > before * 1.3 and bar.entry.text() == "half a sentence"
    bar.show_status("Working on it")
    bar.set_look(restyled(bar.look, {"words": {"listening": "Yes?"}}), False)
    assert bar.message.text() == "Working on it"
    bar.close()


def test_the_pointer_keeps_its_spot_when_it_changes(app):
    cursor = ui.Cursor()
    cursor.glide([(400, 300)])
    cursor.wear(skin(restyled(Look(), {"pointer_scale": 2.5}), False))
    r = ui.ratio()
    assert (round((cursor.x() + cursor.tip) * r), round((cursor.y() + cursor.tip) * r)) == (400, 300)
    cursor.close()


class Quiet:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *a: self.log.append((name, *a))


def test_a_session_changes_the_look_without_the_model(tmp_path):
    from cky.config import Timings
    from cky.session import Session
    screen, brain = Quiet(), Quiet()
    s = Session(None, screen, Timings(tmp_path / "t"), Looks(tmp_path / "look.json"))
    s.brain, s.is_busy = brain, True  # also while Claude is working
    s.submit("make Cky bigger")
    s.submit("again")
    assert s.looks.now.scale == 1.44 and not brain.log
    assert screen.log[-1] == ("reply", "Size 144%.")
    s.submit("find me a flight")  # after this, "it" is something else again
    s.submit("make it bigger")
    assert s.looks.now.scale == 1.44 and [b[0] for b in brain.log] == ["ask", "ask"]
    s._awaiting = True
    s.submit("make yourself blue")
    s.submit("make it red")
    assert s.looks.now.accent == "#3b82f6" and len(brain.log) == 3
