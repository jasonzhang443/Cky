"""The bar keeps its safety controls on screen in every look."""
import itertools
import sys
import time

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QRegion
from PySide6.QtWidgets import QApplication

from cky import ui
from cky.look import Look, Looks, restyled, skin

LONG = "Send the quarterly numbers to everyone on the finance list, with the attachment. " * 9


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wear(bar, look, dark=False):
    bar.set_look(look, skin(look, dark))


def settle(app, bar):
    bar.change.stop()
    bar._part_way(1.0)
    until = time.monotonic() + 0.5  # the desktop places a new window a moment later
    app.processEvents()
    while (bar._waiting.isActive() or bar.pos() != bar._spot()) and time.monotonic() < until:
        app.processEvents()
        time.sleep(0.002)
    app.processEvents()


def test_stop_and_approval_are_always_reachable(app):
    bar = ui.Bar()
    bar.show()
    area = app.primaryScreen().availableGeometry()
    for scale, width, text, compact, place in itertools.product((.75, 1, 2), (320, 760), (.85, 1.6), (False, True), ("top right", "middle center", "bottom left")):
        wear(bar, restyled(Look(), dict(scale=scale, width=width, text_size=text, compact=compact, place=place)), True)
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
    wear(bar, restyled(Look(), {"scale": 1.5, "words": {"listening": "All ears", "hint": "Hi"}}), False)
    assert bar.message.text() == "All ears" and bar.entry.placeholderText() == "Hi"
    settle(app, bar)
    assert bar.width() > before * 1.3 and bar.entry.text() == "half a sentence"
    bar.show_status("Working on it")
    wear(bar, restyled(bar.look, {"words": {"listening": "Yes?"}}), False)
    assert bar.message.text() == "Working on it"
    bar.close()


def test_the_pointer_keeps_its_spot_when_it_changes(app):
    cursor = ui.Cursor()
    cursor.glide([(400, 300)])
    cursor.wear(skin(restyled(Look(), {"pointer_scale": 2.5}), False), False)
    r = ui.ratio()
    assert (round((cursor.x() + cursor.tip) * r), round((cursor.y() + cursor.tip) * r)) == (400, 300)
    cursor.close()


def drag(app, bar, spot, by):
    """The same events that a real mouse gives, first to whatever is under it."""
    target, start = bar.childAt(spot) or bar, bar.mapToGlobal(spot)
    kinds = QEvent.Type
    for kind, part in ((kinds.MouseButtonPress, 0), (kinds.MouseMove, .4), (kinds.MouseMove, 1), (kinds.MouseButtonRelease, 1)):
        at = QPointF(start + QPoint(round(by[0] * part), round(by[1] * part)))
        down = Qt.MouseButton.NoButton if kind == kinds.MouseButtonRelease else Qt.MouseButton.LeftButton
        app.sendEvent(target, QMouseEvent(kind, target.mapFromGlobal(at), at, Qt.MouseButton.LeftButton, down, Qt.KeyboardModifier.NoModifier))
    settle(app, bar)


def test_dragging_moves_it_and_it_stays(app):
    bar, told = ui.Bar(), []
    bar.moved.connect(lambda x, y: (told.append((x, y)), wear(bar, restyled(bar.look, {"spot": f"{x},{y}"}))))
    bar.show()
    bar.show_status("Ready")
    settle(app, bar)
    if sys.platform.startswith("linux"):  # its desktop can report the first place of a new window as late as this
        until = time.monotonic() + 0.4
        while time.monotonic() < until:
            app.processEvents()
            time.sleep(0.01)
        bar.place()
        settle(app, bar)
    # On the text, which is most of the bar, and on the edge.
    for spot in (bar.message.geometry().center(), QPoint(bar.width() // 2, bar.EDGE + 3)):
        assert bar.childAt(spot) in (None, bar.message)
        start = bar.pos()
        drag(app, bar, spot, (-300, 200))
        assert abs(bar.x() - start.x() + 300) <= 2 and abs(bar.y() - start.y() - 200) <= 2
        assert told[-1] == (bar.x() + bar.EDGE, bar.y() + bar.EDGE)
        assert bar.box == ui.pixels(QRect(*told[-1], bar.width() - 2 * bar.EDGE, bar.height() - 2 * bar.EDGE))
    here = bar.pos()
    bar.show_status("Another text")
    settle(app, bar)
    assert bar.pos() == here
    wear(bar, restyled(bar.look, {"place": "top left"}))
    settle(app, bar)
    assert bar.pos() == app.primaryScreen().availableGeometry().topLeft()
    bar.close()


def test_a_place_on_a_screen_that_is_gone_comes_back_into_view(app):
    bar = ui.Bar()
    bar.show()
    for spot in ("-5000,300", "9000,9000", "400,-900"):
        wear(bar, restyled(Look(), {"spot": spot}))
        settle(app, bar)
        assert app.primaryScreen().availableGeometry().contains(bar.geometry()), spot
    bar.close()


def test_it_makes_room_and_goes_back(app):
    bar = ui.Bar()
    bar.show()
    wear(bar, restyled(Look(), {"spot": "300,300"}))
    settle(app, bar)
    here, box = bar.pos(), bar.box
    x, y = box[0] + box[2] // 2, box[1] + box[3] // 2
    bar.move_aside(x, y)
    assert not bar.covers(x, y) and bar.back.isActive()
    bar.set_busy(True)
    bar._go_back()
    assert bar.pos() != here
    bar.set_busy(False)
    bar._go_back()
    settle(app, bar)
    assert bar.pos() == here
    bar.close()


@pytest.mark.parametrize("dark", [True, False])
def test_text_is_readable_when_the_background_is_almost_gone(app, dark):
    """Every letter has the bar's own color solidly around it, so it does not matter what window is behind."""
    bar = ui.Bar()
    bar.show()
    wear(bar, restyled(Look(), {"opacity": 0.07}), dark)
    bar.show_status("Opening the page")
    bar.set_busy(True)
    settle(app, bar)
    bar.entry.clearFocus()
    picture = QImage(bar.size(), QImage.Format.Format_ARGB32_Premultiplied)
    picture.fill(Qt.GlobalColor.transparent)
    bar.render(picture, QPoint(), QRegion(), ui.QWidget.RenderFlag.DrawChildren)
    s = bar.skin

    def near(x, y, color):
        c = picture.pixelColor(x, y)
        return c.alpha() > 200 and sum(abs(a - b) for a, b in zip(c.getRgb()[:3], QColor(color).getRgb()[:3])) < 90
    for w in (bar.message, bar.entry, bar.stop):
        area, ink, good = w.geometry(), 0, 0
        strong, back = (s.paper, s.ink) if w is bar.stop else (s.ink, s.paper)
        for x in range(area.left() + 3, area.right() - 2):
            for y in range(area.top() + 3, area.bottom() - 2):
                if near(x, y, strong):
                    ink += 1
                    good += sum(near(x + a, y + b, back) for a in range(-2, 3) for b in range(-2, 3)) >= 4
        assert ink > 20 and good / ink > .9, (w, ink, good)
    empty = picture.pixelColor(bar.width() - bar.EDGE - 30, bar.message.geometry().center().y())
    assert 10 < empty.alpha() < 30  # almost gone, but enough of it left for the system to give it clicks
    bar.close()


def test_every_pointer_clicks_where_it_seems_to(app):
    from cky import pointer_art as art
    from cky.look import SHAPES, TEXTURES
    for kind in SHAPES:
        for texture in TEXTURES:
            made = art.picture("#f0713c", "#8b3df0", 1, 2, kind, texture, halo=False).toImage()
            solid = [(x / 2 - art.TIP, y / 2 - art.TIP) for x in range(made.width()) for y in range(made.height())
                     if made.pixelColor(x, y).alpha() > 200]
            left, top, right, bottom = min(x for x, _ in solid), min(y for _, y in solid), max(x for x, _ in solid), max(y for _, y in solid)
            if art.middle(kind):
                assert min(abs(x) + abs(y) for x, y in solid) < 5 and -1 < left and -1 < top, kind
            else:
                assert abs(left + right) < 3 and abs(top + bottom) < 4, kind
            assert right - left < 40 and bottom - top < 40


class Quiet:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *a: self.log.append((name, *a))


def test_a_taught_phrase_can_change_the_look_and_comes_first(tmp_path):
    from cky.config import Timings
    from cky.session import Session
    from cky.taught import Taught
    screen, brain = Quiet(), Quiet()
    s = Session(None, screen, Timings(tmp_path / "t"), Looks(tmp_path / "look.json"), Taught(tmp_path / "taught.json"))
    s.brain, s.is_busy = brain, True
    s.submit("when I say party time, make your cursor a star")
    s.submit("when I say bigger, open Chrome")
    assert s.looks.now == Look() and len(s.taught.phrases) == 2
    s.submit("party time")
    assert s.looks.now.pointer_shape == "star" and not brain.log and ("said", "party time") in screen.log
    s.submit("bigger")  # taught, so it is not a guess about the pointer
    assert s.looks.now.pointer_scale == 1 and brain.log == [("ask", brain.log[0][1])] and "open Chrome" in brain.log[0][1]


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


def test_the_eye_is_there_while_claude_can_see(app):
    bar, clicks = ui.Bar(), []
    bar.show()
    assert not bar.eye.isVisible()
    bar.set_watching(True)
    assert bar.eye.isVisible()
    bar.eye_clicked.connect(lambda: clicks.append(1))
    bar.eye.click()
    bar.set_watching(False)
    assert clicks and not bar.eye.isVisible()
    bar.close()
