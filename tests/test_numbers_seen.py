"""The numbers must stay put even where the system lets the watcher see them. X11 always does, so this is the worst case."""
import time

import numpy as np
import pytest
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QApplication

from cky import ui
from cky.check import Practice
from cky.eye import make_eye
from cky.hands import Hands
from cky.numbers import Numbers
from cky.runner import Runner


@pytest.fixture
def desk():
    app = QApplication.instance() or QApplication([])
    window, eye, overlay, bridge = Practice(), make_eye(), ui.Overlay(), ui.Bridge()
    overlay.area = lambda: eye.area
    eye.tags = overlay.tags

    def draw(shapes):
        # Without a compositor the see-through part would be black, so the window gets the shape of its tags.
        cut = QRegion()
        overlay.set_shapes(shapes)
        for x, y, w, h in overlay._tags[0]:
            cut = cut.united(QRegion(x + 2, y + 2, w - 4, h - 4))
        overlay.setMask(cut)
    overlay.setMask(QRegion(-9, -9, 1, 1))  # before it first shows, or one black frame gets through
    bridge.draw.connect(draw)
    eye.on.set()
    eye.start()
    numbers = Numbers(eye.scene, bridge.draw.emit)

    def pass_time(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)
    before, end = None, time.monotonic() + 40
    while time.monotonic() < end:  # until the whole window has been read; a busy machine takes longer
        pass_time(1.5)
        now = [(i.id, i.text) for i in eye.scene.items]
        if now == before and any(text == "Flash" for _, text in now):
            break
        before = now
    yield window, eye, overlay, numbers, pass_time
    numbers.hide()
    pass_time(0.3)
    overlay.hide()
    eye.close()
    window.close()


def test_numbers_that_can_be_seen_stay_put_and_click_the_right_thing(desk):
    window, eye, overlay, numbers, pass_time = desk
    numbers.said("show numbers on everything")
    first = {s["text"]: (s["x"], s["y"]) for s in numbers._shapes}
    flash = next(i for i in eye.scene.items if i.text == "Flash")
    which = next(n for n, item in numbers.shown.items() if item == flash.id)
    pass_time(4)
    now = {s["text"]: (s["x"], s["y"]) for s in numbers._shapes}
    kept = [n for n in first if n in now and abs(first[n][0] - now[n][0]) < 3 and abs(first[n][1] - now[n][1]) < 3]
    print(len(first), "numbers,", len(kept), "stayed,", len(set(now) - set(first)), "new")
    assert len(kept) == len(first) and set(now) == set(first)
    steps = numbers.steps(str(which))
    numbers.hide()
    pass_time(0.1)
    Runner(eye, Hands(), None).run(steps, from_user=True)
    window.expect("clicked", "Flash")


def _tagged(page, box, color):
    """The page as a system that doesn't hide our windows shows it."""
    shot = page.copy()
    x, y, w, h = box
    shot[y:y + h, x:x + w, :3] = color
    return shot


def test_a_tag_is_taken_out_also_when_the_page_below_changes():
    eye = make_eye(lambda area: np.zeros((area["height"], area["width"], 4), np.uint8))
    color, box, area = (55, 103, 217), (100, 100, 24, 22), {"left": 0, "top": 0}
    eye._frame_area, eye.tags = area, lambda: ([box], color)
    page = np.full((300, 400, 4), 255, np.uint8)
    page[105:115, 110:140] = 0  # a word that starts under the tag
    eye._frame = page.copy()
    shot = _tagged(page, box, color)
    eye._without_tags(shot, area)
    assert (shot == page).all() and eye.saw_tags
    other = np.full((300, 400, 4), 90, np.uint8)
    for _ in range(3):
        shot = _tagged(other, box, color)
        eye._without_tags(shot, area)
        assert (shot == other).all(), "the old page was left under the tag"


def test_nothing_is_changed_where_the_system_hides_the_tags():
    eye = make_eye(lambda area: np.zeros((area["height"], area["width"], 4), np.uint8))
    area = {"left": 0, "top": 0}
    eye._frame_area, eye._frame = area, np.full((300, 400, 4), 255, np.uint8)
    eye.tags = lambda: ([(100, 100, 24, 22), (-30, 5, 24, 22), (390, 290, 24, 22)], (55, 103, 217))
    page = np.random.default_rng(1).integers(0, 40, (300, 400, 4), np.uint8)
    shot = page.copy()
    eye._without_tags(shot, area)
    assert (shot == page).all() and not eye.saw_tags
