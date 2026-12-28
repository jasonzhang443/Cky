"""Cky must notice its own scrolling, and not take another change on the screen for it."""
import threading
import time

import mss
import numpy as np
import pytest

from cky import eye as eyes
from cky.hands import Hands

W, H = 1440, 900
AT = (215, 400)


class Screen:
    """A made-up screen: a list that scrolls, a text cursor that blinks above it, and a clock far away."""

    def __init__(self):
        self.top, self.caret, self.clock, self.lit = 0, False, 0, False
        rng = np.random.default_rng(1)
        self.rows = [rng.integers(0, 2, (14, 200), np.uint8) * 200 for _ in range(200)]

    def draw(self):
        shot = np.full((H, W, 4), 255, np.uint8)
        for n in range(24):
            y = 300 + n * 20
            shot[y:y + 14, 130:330] = self.rows[self.top + n][:, :, None]
        if self.lit:
            shot[394:412, 120:900, 0] = 120
        if self.caret:
            shot[262:284, 300:302] = 0
        shot[4:20, 1300:1400] = 40 * (self.clock % 6)
        return shot


@pytest.fixture
def watched(monkeypatch):
    screen = Screen()

    class Grab:
        monitors = [None, dict(left=0, top=0, width=W, height=H)]

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def grab(self, area):
            return screen.draw()
    monkeypatch.setattr(mss, "MSS", Grab)
    monkeypatch.setattr(eyes, "main_screen", lambda *_: dict(left=0, top=0, width=W, height=H))
    eye = eyes.Eye.__new__(eyes.Eye)
    eyes.Eye.__init__(eye)
    threading.Thread(target=eye._watch, daemon=True).start()
    eye.on.set()
    time.sleep(0.5)
    yield screen, eye
    eye._closed = True


def soon(eye, since, seconds=0.35, sideways=False):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        if eye.scrolled(since, *AT, sideways):
            return True
        time.sleep(0.01)
    return False


def test_a_scrolled_list_is_noticed(watched):
    screen, eye = watched
    since = time.perf_counter()
    screen.top += 3
    assert soon(eye, since)


def test_a_cursor_a_clock_and_a_highlight_are_not_scrolling(watched):
    screen, eye = watched
    since = time.perf_counter()
    screen.caret, screen.lit = True, True
    screen.clock += 1
    assert not soon(eye, since)
    assert eye.last_change > since  # it was seen, and that alone used to count


class Pointer:
    """Our own pointer, for an app that ignores it or not."""

    def __init__(self, act):
        self.act = act

    def app(self):
        return 1

    def scroll(self, x, y, dx, dy):
        self.act()
        return True


def hands_for(eye, act, really):
    hands = Hands.__new__(Hands)
    hands.pointer, hands.stop, hands._deaf = Pointer(act), threading.Event(), set()
    hands.check, hands.glide = lambda: None, lambda x, y: []
    hands._borrow = lambda act: act()
    hands._scroll = lambda *_: really()
    hands.scrolled = eye.scrolled
    return hands


def test_an_app_that_ignores_our_pointer_still_scrolls_while_a_cursor_blinks(watched):
    screen, eye = watched
    real = []

    def blink():
        screen.caret = not screen.caret

    def really():
        real.append(1)
        screen.top += 3
    hands = hands_for(eye, blink, really)
    hands.scroll("down", 3, AT)
    assert real == [1] and screen.top == 3


def test_an_app_that_takes_our_pointer_is_scrolled_only_once(watched):
    screen, eye = watched
    real = []

    def ours():
        screen.top += 1
    hands = hands_for(eye, ours, lambda: real.append(1))
    hands.scroll("down", 3, AT)
    assert not real and screen.top == 3
