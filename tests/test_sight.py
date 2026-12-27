"""What Claude gets to see, on a window with a photo, a chart, a drawing, a moving ball and a password."""
import base64
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

if sys.platform != "win32" and not os.environ.get("DISPLAY"):
    pytest.skip("no display", allow_module_level=True)

from cky.eye import Item, make_eye
from cky.sight import Sight, secret_boxes
from tests.gallery import CHART, DRAWING, PHOTO, SECRET, TRACK

AT = 100, 40  # where the window is


@pytest.fixture(params=["still", "moving"])
def seen(request):
    window = subprocess.Popen([sys.executable, Path(__file__).with_name("gallery.py"), request.param], stdout=subprocess.PIPE)
    window.stdout.readline()
    eye = make_eye()
    eye.on.set()
    eye.start()
    assert eye.wait_for("Visitors per month", 15, threading.Event())
    time.sleep(1)
    sight = Sight(eye)
    sight.mode, sight.boxes = request.param, []
    sight.show = sight.boxes.append
    yield sight
    sight.end()
    eye.close()
    window.kill()
    window.wait()


def pictures(blocks):
    return [cv2.imdecode(np.frombuffer(base64.b64decode(b["data"]), np.uint8), cv2.IMREAD_COLOR)
            for b in blocks if b["type"] == "image"]


def middle(box):
    return box[0] + box[2] // 2 + AT[0], box[1] + box[3] // 2 + AT[1]


def on(place):
    x, y, w, h = place
    return [x + AT[0], y + AT[1], x + w + AT[0], y + h + AT[1]]


def ball(picture):
    green = (picture[:, :, 1] > 130) & (picture[:, :, 2] < 80) & (picture[:, :, 0] < 120)
    return np.nonzero(green)[1].mean() if green.sum() > 50 else None


def test_only_during_a_request(seen):
    assert seen.news() == []
    with pytest.raises(ValueError):
        seen.look()
    told = []
    seen.watching = told.append
    seen.begin()
    assert told == [True] and seen.news()
    seen.end()
    assert told == [True, False]
    assert seen.news() == [] and not seen._kept
    seen.on = False
    seen.begin()
    assert seen.news() == [] and not seen._active.is_set()


def test_new_pictures_go_once_and_again_when_they_change(seen):
    if seen.mode == "moving":
        pytest.skip("the ball always changes")
    seen.begin()
    assert pictures(seen.news())
    for place in (PHOTO, CHART, DRAWING):
        x, y = middle(place)
        assert any(l <= x <= l + w and t <= y <= t + h for l, t, w, h in seen.boxes), place
    began = time.perf_counter()
    assert seen.news() == []
    print("nothing new takes", time.perf_counter() - began)
    from pynput.mouse import Button, Controller
    Controller().position = middle(DRAWING)
    Controller().click(Button.left)
    seen.boxes.clear()
    end = time.monotonic() + 3
    while not (news := seen.news()) and time.monotonic() < end:
        time.sleep(0.05)
    x, y = middle(DRAWING)
    assert len(pictures(news)) == 1
    l, t, w, h = seen.boxes[0]
    assert l <= x <= l + w and t <= y <= t + h


def test_movement_shows_in_the_frames(seen):
    if seen.mode == "still":
        pytest.skip("nothing moves")
    seen.begin()
    where = [ball(p) for p in pictures(seen.look(on(TRACK), 1.5))]
    assert len(where) >= 5 and None not in where
    steps = np.diff(where)
    assert (steps > 5).sum() >= len(steps) - 1  # to the right, apart from one jump back to the start
    time.sleep(0.3)  # the ball rolls on
    assert len(pictures(seen.news())) >= 3
    began = time.perf_counter()
    assert seen.look(on(TRACK), 5, "change")[0]["text"] == "It changed." and time.perf_counter() - began < 1


def test_waiting_for_what_does_not_happen(seen):
    seen.begin()
    assert "did not happen" in seen.look(on(PHOTO), 0.5, "change")[0]["text"]
    assert seen.look(on(PHOTO), 3, "still")[0]["text"] == "It is still."


def test_a_password_is_never_in_a_picture(seen):
    seen.begin()
    left, top, right, bottom = on(SECRET)
    whole = pictures(seen.look())[0]
    k = whole.shape[1] / seen.eye.width
    for part in (whole[round(top * k) + 2:round(bottom * k) - 2, round(left * k) + 2:round(right * k) - 2],
                 pictures(seen.look([left, top, right, bottom]))[0][4:30, 4:290]):
        assert part.std() < 3


def test_places_for_secrets():
    field = Item("field", "New password", 300, 100, 200, 30)
    assert secret_boxes([field]) == [(194, 79, 406, 121)]
    for words in ("Passwort", "Card number", "CVV", "Your PIN", "(password)", "API key", "密码"):
        assert secret_boxes([Item("text", words, 100, 100, 60, 20)]), words
    for words in ("Passing by", "Pinterest", "Shopping card", "Keyboard"):
        assert not secret_boxes([Item("text", words, 100, 100, 60, 20)]), words


def test_it_asks_before_the_first_picture(seen):
    asked, answers, told = [], [False, True], []
    seen.watching = told.append
    seen.agree = lambda: (asked.append(1), answers[len(asked) - 1])[1]
    seen.begin()
    assert seen.news() == [] and seen.boxes == [] and told == [False]
    assert seen.news() and len(asked) == 2 and told[-1]
    seen.look()
    assert len(asked) == 2
