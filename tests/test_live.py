"""Runs the real watcher, pointer and keyboard against a real window. Needs a display."""
import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest
from pynput.mouse import Button

if sys.platform != "win32" and not os.environ.get("DISPLAY"):
    pytest.skip("no display", allow_module_level=True)

from cky.check import Practice
from cky.lookout import Lookout
from cky.eye import make_eye
from cky.hands import Hands, Stopped, Watcher
from cky.runner import Runner


@pytest.fixture(scope="module")
def eye():
    e = make_eye()
    e.on.set()
    e.start()
    yield e
    e.close()


@pytest.fixture
def desk(eye):
    w = Practice()
    hands = Hands()
    assert eye.wait_for("Continue", 10, hands.stop), eye.scene.describe()
    yield w, Runner(eye, hands, None)
    w.p.kill()
    w.p.wait()
    time.sleep(0.3)


def test_fills_in_and_clicks_a_button_that_appears_later(desk):
    w, r = desk
    r.run([{"do": "click", "target": "Full name"}, {"do": "type", "text": "Ada Lovelace"},
           {"do": "click", "target": "Continue"}, {"do": "click", "target": "Confirm seats"},
           {"do": "wait_for", "target": "Seats confirmed", "seconds": 5}])
    w.expect("text", "Ada Lovelace")
    w.expect("clicked", "Confirm seats")


def test_scroll_and_missing_target(desk):
    w, r = desk
    r.run([{"do": "scroll", "target": "Row number 3 in the list", "direction": "down", "amount": 3}])
    w.expect("scrolled")
    with pytest.raises(ValueError, match="not on screen"):
        r.run([{"do": "click", "target": "Purple elephant"}])


def test_what_shows_that_a_scroll_worked(desk, eye):
    w, r = desk
    r.run([{"do": "click", "target": "Continue"}, {"do": "click", "target": "Confirm seats"},
           {"do": "wait_for", "target": "Seats confirmed", "seconds": 5}, {"do": "click", "target": "Flash"}])
    time.sleep(1.2)
    row = eye.wait_for("Row number 3 in the list", 5, r.hands.stop)[0]
    x, y, began = row.x, row.y, time.perf_counter()
    r.run([{"do": "click", "target": "Full name"}, {"do": "click", "target": "Flash"}])
    time.sleep(1.2)
    assert eye.last_change > began and not eye.scrolled(began, x, y)
    for amount in (1, 3):
        time.sleep(0.4)
        began = time.perf_counter()
        r.run([{"do": "scroll", "x": x, "y": y, "direction": "down", "amount": amount}])
        time.sleep(0.2)
        w.expect("scrolled")
        assert eye.scrolled(began, x, y)


def test_a_scroll_that_was_ignored_is_done_again_with_the_real_pointer(desk, eye):
    """While something else on the screen changes, which must not count as proof that it worked."""
    w, r = desk
    hands, sent = r.hands, []
    row, button = (eye.wait_for(words, 5, hands.stop)[0] for words in ("Row number 3 in the list", "Flash"))
    borrowed = []
    hands.pointer = SimpleNamespace(app=lambda: 7, held=lambda: False, focus=lambda: None, begin=lambda: None)

    def ignored(*_):
        if not sent:  # the late redraw of an earlier act
            hands.mouse.position = button.x, button.y
            hands.mouse.click(Button.left)
        sent.append(1)
        return True
    hands.pointer.scroll = ignored
    hands.scrolled = eye.scrolled
    hands.on_borrow = lambda: borrowed.append(1)
    began = time.perf_counter()
    hands.scroll("down", 3, (row.x, row.y))
    w.expect("scrolled")
    assert sent and borrowed == [1] and eye.last_change > began and hands._deaf == {7}


def test_moving_the_mouse_takes_over_and_our_own_moves_do_not(desk):
    _, r = desk
    hits = []
    watcher = Watcher(r.hands, lambda: hits.append(1), lambda: hits.append("esc"))
    watcher.start()
    time.sleep(0.3)
    r.run([{"do": "click", "target": "Continue"}, {"do": "drag", "x": 300, "y": 700, "to_x": 700, "to_y": 740}])
    time.sleep(0.2)
    assert hits == []
    time.sleep(0.5)
    if sys.platform != "win32":  # someone else's pointer movement
        for x in range(400, 520, 10):
            subprocess.run(["xdotool", "mousemove", str(x), "900"], check=True)
        time.sleep(0.2)
        assert 1 in hits
        subprocess.run(["xdotool", "key", "--delay", "50", "Escape", "Escape"], check=True)
        time.sleep(0.2)
        assert "esc" in hits
    watcher.close()


def test_follows_a_changed_display(desk, eye, monkeypatch):
    full = dict(eye.area)
    item = eye.scene.matches("Continue")[0]
    # As if the main display now started 100 further right and down, and were smaller.
    small = {"left": 100, "top": 100, "width": 1200, "height": 900}
    try:
        monkeypatch.setattr("cky.eye.main_screen", lambda *a: dict(small))
        time.sleep(1.3)
        assert eye.area == small and (eye.width, eye.height) == (1200, 900)
        found = eye.wait_for("Continue", 5, desk[1].hands.stop)
        assert found and abs(found[0].x - item.x) <= 3 and abs(found[0].y - item.y) <= 3
        with pytest.raises(ValueError, match="outside the screen"):
            desk[1].run([{"do": "click", "x": 1500, "y": 500}])
    finally:
        monkeypatch.setattr("cky.eye.main_screen", lambda *a: full)
        time.sleep(1.3)
    assert eye.area == full and eye.wait_for("Continue", 5, desk[1].hands.stop)


def test_stop_is_quick_and_releases_keys(desk):
    _, r = desk
    threading.Timer(0.3, r.hands.halt).start()
    t = time.perf_counter()
    with pytest.raises(Stopped):
        r.run([{"do": "wait", "seconds": 5}])
    assert time.perf_counter() - t < 0.45
    with pytest.raises(Stopped):
        r.run([{"do": "type", "text": "no"}])
    assert not r.hands._held_keys and not r.hands._held_buttons


def test_settles_quickly_next_to_a_spinner(eye):
    from busy import WINDOW
    hands = Hands()
    w = subprocess.Popen([sys.executable, "-c", WINDOW, "10"])
    try:
        assert eye.wait_for("Count 0", 10, hands.stop)
        time.sleep(4)
        took = []
        for n, y in ((1, 250), (2, 650), (3, 250)):  # the second one slides for 0.6 s before it shows its result
            eye.before_act()
            began = time.perf_counter()
            hands.click(400, y)
            eye.settle(hands.stop)
            took.append(time.perf_counter() - began)
            assert eye.scene.matches(f"Count {n}")
            time.sleep(1)
        assert took[0] < 1 and took[2] < 1 and took[1] > 0.6, took
    finally:
        w.kill()
        w.wait()
        time.sleep(0.3)


def test_tells_when_words_show_up_on_the_real_screen(desk, eye):
    w, r = desk
    told = []
    look = Lookout(eye.scene, lambda text: told.append((text, time.perf_counter())))
    before = len(eye.scene.matches("Seats confirmed"))
    assert not before
    assert "I'll tell you" in look.said("Tell me when it says Seats confirmed")
    r.run([{"do": "click", "target": "Continue"}, {"do": "click", "target": "Confirm seats"}])
    clicked = w.expect("clicked", "Confirm seats")
    end = time.monotonic() + 5
    while not told and time.monotonic() < end:
        time.sleep(0.01)
    assert told and told[0][0] == "“Seats confirmed” is on the screen now."
    print(f"told {(told[0][1] - clicked) * 1000:.0f} ms after it showed up")


def test_scrolling_that_goes_on_ends_at_the_end_of_the_list(desk, eye):
    w, r = desk
    r.hands.scrolled = eye.scrolled
    row = eye.wait_for("Row number 3 in the list", 5, r.hands.stop)[0]
    r.run([{"do": "move", "x": row.x, "y": row.y}])
    step = {"do": "roll", "direction": "down", "every": 0.3}
    r.run([step], from_user=True)
    assert step["told"] == "That's the end of the page." and step["count"] > 5
    assert eye.wait_for("Row number 59 in the list", 3, r.hands.stop)
    began = threading.Timer(1.5, r.hands.halt)
    began.start()
    with pytest.raises(Stopped):
        r.run([{"do": "roll", "direction": "up", "every": 0.3}], from_user=True)
    r.hands.ready()
