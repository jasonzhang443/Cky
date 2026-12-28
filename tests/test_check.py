"""The self-test's Claude part must get its own practice window and nothing else of the screen."""
import subprocess
import sys
import threading
import time

import numpy as np
import pytest

from cky.check import Fence, Practice
from cky.eye import make_eye
from cky.hands import Hands
from cky.runner import Runner

OTHER = """
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel
app = QApplication([])
w = QLabel("Private letter to a friend")
w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
w.setStyleSheet("font-size: 40px; background: #fff; color: #000")
w.setGeometry(%d, %d, 700, 120)
w.show()
print("up", flush=True)
app.exec()
"""


def test_only_the_practice_window_is_seen_even_with_another_window_over_it():
    window = Practice(view=True)
    x, y, image = window.view
    # Over the lower part of the practice window and past its edge, below the buttons.
    other = subprocess.Popen([sys.executable, "-c", OTHER % (x + image.shape[1] - 300, y + image.shape[0] - 200)],
                             stdout=subprocess.PIPE, text=True)
    real, eye = make_eye(), make_eye(window.picture)
    try:
        assert other.stdout.readline() == "up\n"
        for e in (real, eye):
            e.on.set()
            e.start()
        stop = threading.Event()
        assert real.wait_for("Private letter to a friend", 20, stop)  # it is on the screen
        assert eye.wait_for("Flash", 20, stop)
        said = eye.scene.describe()
        assert "Travel booking form" in said and "Private" not in said and "letter" not in said
        frame, area = eye._frame, eye.area
        left, top = x - area["left"], y - area["top"]
        outside = np.ones(frame.shape[:2], bool)
        outside[top:top + image.shape[0], left:left + image.shape[1]] = False
        assert (frame[outside] == 128).all()
        # A click lands where the picture says, and its effect shows in the picture.
        Runner(eye, Hands(), None).run([{"do": "click", "target": "Flash"}])
        window.expect("clicked", "Flash")
        assert eye.wait_for("Changed 1 times", 5, stop)
    finally:
        real.close()
        eye.close()
        other.kill()
        other.wait()
        window.close()
        time.sleep(0.2)


class Pointer:
    """Our own pointer, noting what it was let to do."""

    def __init__(self, during):
        self.done, self.during = [], during

    def held(self):
        return False

    def focus(self):
        pass

    def app(self):
        return 1

    def middle(self):
        return 50, 60

    def click(self, x, y, *_):
        self.done.append(("click", x, y))
        return True

    def scroll(self, x, y, *_):
        self.done.append(("scroll", x, y))
        return True

    def drag(self, *place):
        self.done.append(("drag", *place))
        return True


@pytest.fixture
def fenced():
    hands = Hands()
    hands.keys = type("Keys", (), {"press": lambda s, k: sent.append(k), "release": lambda s, k: None, "type": lambda s, c: sent.append(c)})()
    sent, top = [], {"at": 7, "front": 7}
    hands.pointer = Pointer(top)
    fence = Fence(hands, lambda: 7, lambda x, y: top["at"], lambda: top["front"])
    return hands, top, sent, fence


def test_the_self_test_acts_in_its_own_window(fenced):
    hands, top, sent, fence = fenced
    hands.click(10, 20)
    hands.scroll("down", 2)
    hands.type("ab")
    hands.press("enter")
    assert hands.pointer.done == [("click", 10, 20), ("scroll", 50, 60), ("scroll", 50, 60)] and len(sent) == 3
    assert not fence.refused


def test_the_self_test_does_nothing_where_another_window_is(fenced):
    hands, top, sent, fence = fenced
    top["at"] = 8
    for act in (lambda: hands.click(10, 20), lambda: hands.click(10, 20, real=True), lambda: hands.scroll("down", 2),
                lambda: hands.scroll("down", 2, (5, 5)), lambda: hands.drag(1, 2, 3, 4)):
        with pytest.raises(ValueError, match="Another window covers"):
            act()
    top["front"] = 8
    for act in (lambda: hands.type("ab"), lambda: hands.press("enter")):
        with pytest.raises(ValueError, match="has the keyboard"):
            act()
    assert not hands.pointer.done and not sent and "10,20" not in fence.refused


def test_a_window_that_comes_while_the_pointer_is_on_its_way_stops_the_self_test(fenced):
    hands, top, sent, fence = fenced
    hands.on_glide = lambda points: top.update(at=8)
    with pytest.raises(ValueError, match="Another window covers"):
        hands.click(10, 20)
    top["at"] = 7
    hands.on_glide = lambda points: None
    hands.on_borrow = lambda: top.update(at=8)
    before = tuple(hands.mouse.position)
    clicked = []
    hands.mouse = type("Mouse", (), {"position": before, "click": lambda s, *a: clicked.append(a)})()
    with pytest.raises(ValueError, match="Another window covers"):
        hands.click(10, 20, real=True)
    assert not hands.pointer.done and not clicked


def test_typing_ends_when_another_window_takes_the_keyboard(fenced):
    hands, top, sent, fence = fenced
    hands.keys = type("Keys", (), {"type": lambda s, c: (sent.append(c), len(sent) == 2 and top.update(front=8))})()
    with pytest.raises(ValueError, match="has the keyboard"):
        hands.type("abcdef")
    assert sent == ["a", "b"]
