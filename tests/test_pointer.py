"""Cky's own pointer: how it moves, and that the person's pointer is left alone."""
import math
import random
import subprocess
import sys
import threading
import time

import pytest

from cky import motion
from cky.hands import Hands, Stopped, Watcher
from cky.steps import parse_step


def test_the_path_is_a_smooth_bent_curve():
    for seed in range(50):
        points = motion.path((100, 100), (900, 500), random.Random(seed))
        assert points[-1] == (900, 500) and len(points) <= 0.42 * 120 + 1
        hops = [math.dist(a, b) for a, b in zip([(100, 100), *points], points)]
        top = hops.index(max(hops)) / len(hops)
        assert 0.2 < top < 0.5, "fastest before half way"
        assert hops[0] < max(hops) / 4 and hops[-1] < max(hops) / 20, "starts and ends gently"
        assert max(abs(a - b) for a, b in zip(hops, hops[1:])) < max(hops) / 4, "no jerks"
        off = max(abs(800 * (y - 100) - 400 * (x - 100)) / math.hypot(800, 400) for x, y in points)
        assert 10 < off < 120, "not a straight line, and not a detour"


def test_short_and_empty_moves():
    assert motion.path((5, 5), (5, 5)) == [(5, 5)] and motion.path((5, 5), (6, 5)) == [(6, 5)]
    assert motion.seconds(30) < 0.2 < motion.seconds(400) <= motion.seconds(5000) <= 0.42


class OwnPointer:
    def __init__(self, works=True):
        self.works, self.did, self.person_at = works, [], 0.0

    def __getattr__(self, name):
        return lambda *a: (self.did.append((name, *a)), self.works)[1]

    def middle(self):
        return 300, 300

    def app(self):
        return 7

    def held(self):
        return False


class RealMouse:
    def __init__(self):
        self.at, self.log = (50, 60), []

    position = property(lambda self: self.at, lambda self, at: (self.log.append(at), setattr(self, "at", at))[1])

    def click(self, *a):
        self.log.append("click")

    def scroll(self, *a):
        self.log.append("scroll")


def hands(works=True):
    h = Hands()
    h.pointer, h.mouse = OwnPointer(works), RealMouse()
    return h


def test_acts_leave_the_real_pointer_alone():
    h, drawn = hands(), []
    h.on_glide = drawn.append
    h.click(200, 220)
    h.scroll("down", 3, (300, 300))
    assert h.mouse.log == [] and [d[0] for d in h.pointer.did] == ["click", "scroll", "scroll", "scroll"]
    assert len(drawn) == 2 and drawn[0][-1] == (200, 220)


def test_the_pointer_goes_back_to_where_the_hand_took_it_and_waits_for_a_drag():
    h = hands(works=False)
    h.mouse.click = lambda *a: setattr(h.mouse, "at", (207, 217))  # the person moves by 7,-3 meanwhile
    holding = [True, True, False]
    h.pointer.held = lambda: holding.pop(0)
    h.click(200, 220)
    assert h.mouse.at == (57, 57) and holding == []


def test_the_real_pointer_is_borrowed_only_when_needed_and_put_back():
    h, said = hands(works=False), []
    h.on_borrow = lambda: said.append(1)
    h.click(200, 220)
    assert h.mouse.log == [(200, 220), "click", (50, 60)] and said == [1]
    h = hands()
    h.click(200, 220, real=True)
    assert h.mouse.log == [(200, 220), "click", (50, 60)] and h.pointer.did == []


def test_putting_the_pointer_back_waits_until_it_is_there():
    h = hands(works=False)

    class Slow(RealMouse):
        """Moves a little after it was told to, like macOS."""
        due = None

        @property
        def position(self):
            if self.due and time.monotonic() > self.due[0]:
                self.at, self.due = self.due[1], None
            return self.at

        @position.setter
        def position(self, at):
            self.due = (time.monotonic() + 0.012, at)

    h.mouse = Slow()
    h.click(200, 220)
    assert h.mouse.at == (50, 60)


def test_an_app_that_takes_no_scrolling_is_remembered():
    h = hands()
    h.scrolled = lambda moment, x, y, sideways: "scroll" in h.mouse.log
    h.scroll("down", 2)
    assert h.mouse.log.count("scroll") == 2 and h.mouse.at == (50, 60) and h._deaf == {7}
    h.pointer.did.clear()
    h.scroll("down", 2)
    assert h.pointer.did == [] and h.mouse.log.count("scroll") == 4


def test_a_stop_during_the_glide_prevents_the_click():
    h = hands()
    h.at = (0, 0)
    threading.Timer(0.05, h.halt).start()
    with pytest.raises(Stopped):
        h.click(1000, 800)
    assert h.pointer.did == [] and h.mouse.log == []


def test_moving_the_mouse_is_no_takeover_but_typing_is():
    h, seen = hands(), []
    w = Watcher.__new__(Watcher)
    w.hands, w.on_takeover, w.on_double_escape = h, lambda: seen.append("pause"), lambda: seen.append("stop")
    w.ignore_click, w.ignore_keys, w._pos, w._esc = lambda x, y: False, lambda: False, None, 0.0
    from collections import deque
    w._travel = deque()
    for x in range(0, 400, 40):
        w._moved(x, 10)
    w._clicked(5, 5, None, True)
    assert seen == [] and time.monotonic() - h.pointer.person_at < 1
    w._pressed(None)
    assert seen == ["pause"]
    w.ignore_keys = lambda: True
    w._pressed(None)
    assert seen == ["pause"]


def test_real_steps():
    assert parse_step("real click 12") == {"do": "click", "target": 12, "real": True}
    assert parse_step("real drag 1 -> 2")["real"] and parse_step("click real estate") == {"do": "click", "target": "real estate"}
    with pytest.raises(ValueError):
        parse_step("real type x")


@pytest.mark.skipif(sys.platform != "linux", reason="this pointer is only for Linux")
def test_on_linux_our_pointer_is_a_picture_and_the_system_pointer_goes_back():
    hands = Hands(own_pointer=True)
    glides, taps, did = [], [], []
    hands.on_glide, hands.on_tap = glides.append, lambda: taps.append(1)
    hands.mouse.position = (40, 50)
    hands._click = lambda x, y, *a: (did.append(("click", x, y)), hands._jump(x, y))
    hands._scroll = lambda dx, dy, amount, at: (did.append(("scroll", *at)), hands._jump(*at))
    hands.click(300, 200)
    hands.scroll("down", 2, (310, 220))  # goes to the system pointer at once, though the screen just changed
    assert did == [("click", 300, 200), ("scroll", 310, 220)] and len(glides) == 2 and taps == [1]
    time.sleep(0.05)
    assert tuple(hands.mouse.position) == (40, 50)
    x, y = hands.pointer.middle()
    assert x >= 0 and y >= 0
    assert Hands().pointer is None, "off unless it is asked for"


@pytest.mark.skipif(sys.platform != "linux", reason="listens to the test desktop")
def test_a_listener_that_died_is_replaced():
    from cky.hands import Stopped, Watcher
    stops, hands = [], Hands()

    def fails():
        stops.append(1)
        if len(stops) == 1:
            raise RuntimeError("the listener dies of this")
    w = Watcher(hands, lambda: None, fails)
    assert not w._answers(), "it has not started yet"
    hands.can_be_stopped = w.hears
    w.start()
    time.sleep(.5)
    assert w.hears()
    first = w._keys
    subprocess.run(["xdotool", "key", "--delay", "60", "Escape", "Escape"], check=True)
    threading.Thread.join(first, 3)
    assert stops == [1] and not first.is_alive()
    hands.check()
    assert w._keys is not first and w._answers()
    time.sleep(.5)
    subprocess.run(["xdotool", "key", "--delay", "60", "Escape", "Escape"], check=True)
    time.sleep(.3)
    assert stops == [1, 1]
    w._listen_for = lambda hotkey: None
    w.start = lambda: None
    w._keys.stop()
    threading.Thread.join(w._keys, 3)
    with pytest.raises(Stopped):
        hands.type("x")
    w.close()
