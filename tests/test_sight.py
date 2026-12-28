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

from cky.eye import HIDDEN, Item, hide_secrets, make_eye
from cky.sight import Sight, secret_boxes
from tests.gallery import CHART, DRAWING, PHOTO, SECRET, TRACK

AT = 100, 40  # where the window is


@pytest.fixture(params=["still", "moving"])
def seen(request):
    yield from show(request.param)


@pytest.fixture
def film():
    yield from show("video")


def show(what):
    window = subprocess.Popen([sys.executable, Path(__file__).with_name("gallery.py"), what], stdout=subprocess.PIPE)
    window.stdout.readline()
    eye = make_eye()
    eye.on.set()
    eye.start()
    assert eye.wait_for("Visitors per month", 15, threading.Event())
    time.sleep(1)
    sight = Sight(eye)
    sight.mode, sight.boxes, sight.window = what, [], window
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
    # In something that always moves, the change is the jump back to the start, which can be a few seconds away.
    assert seen.look(on(TRACK), 6, "change")[0]["text"] == "It changed."


FILM = 110, 90, 960, 540


def cut(film):
    from pynput.mouse import Button, Controller
    Controller().position = 1050, 60  # on the window, beside the film
    Controller().click(Button.left)
    return float(film.window.stdout.readline())


def test_a_new_scene_in_a_playing_video(film):
    box = [FILM[0], FILM[1], FILM[0] + FILM[2], FILM[1] + FILM[3]]
    film.begin()
    time.sleep(1.5)
    assert film.news()
    assert "did not happen" in film.look(box, 3, "change")[0]["text"]  # it plays on, and that is no change
    done = []
    thread = threading.Thread(target=lambda: done.append((film.look(box, 10, "change"), time.perf_counter())))
    thread.start()
    time.sleep(1)
    at = cut(film)
    thread.join()
    out, came = done[0]
    print("a new scene is noticed after", came - at)
    before, after = pictures(out)
    assert out[0]["text"] == "It changed." and came - at < 1
    assert before.mean() > 1.5 * after.mean()
    # One that comes while Claude is thinking counts too.
    time.sleep(1.5)
    cut(film)
    time.sleep(1.5)
    began = time.perf_counter()
    before, after = pictures(film.look(box, 10, "change"))
    assert time.perf_counter() - began < 1 and after.mean() > 1.5 * before.mean()


def test_switched_off_in_the_middle(seen):
    seen.begin()
    seen.news()
    seen.boxes.clear()
    threading.Timer(0.5, lambda: (setattr(seen, "on", False), seen.end())).start()
    began = time.perf_counter()
    with pytest.raises(ValueError, match="switched off"):
        seen.look(on(PHOTO), 8)
    assert time.perf_counter() - began < 1.5 and not seen.boxes and seen.news() == [] and seen._given is None


def test_it_stops_watching_when_told(seen):
    seen.begin()
    began = time.perf_counter()
    seen.look(on(PHOTO), 8, stop=lambda: time.perf_counter() - began > 0.5)
    assert time.perf_counter() - began < 1.5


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


def told(*items):
    return [i.text for i in hide_secrets([Item(k, t, x + w // 2, y, w, 20) for k, t, x, y, w in items])]


def test_readable_passwords_are_not_in_the_text(seen):
    seen.eye.wait_for("Password", 5, threading.Event())
    assert "hunter2" not in seen.eye.scene.describe() and "Password" in seen.eye.scene.describe()


def test_what_is_hidden_in_the_text():
    assert told(("text", "Password: hunter2", 0, 0, 150)) == [f"Password: {HIDDEN}"]
    assert told(("text", "Your verification code is 482913", 0, 0, 300)) == [f"Your verification code is {HIDDEN}"]
    assert told(("text", "PIN 4821", 0, 0, 90)) == [f"PIN {HIDDEN}"]
    assert told(("text", "4111 1111 1111 1111", 0, 0, 200)) == [HIDDEN]
    assert told(("text", "Password:", 0, 0, 90), ("text", "sunshine", 100, 0, 80)) == ["Password:", HIDDEN]
    assert told(("text", "Password", 0, 0, 90), ("text", "blueTiger", 0, 30, 80)) == ["Password", HIDDEN]
    # Everything in a field for one, whatever it looks like
    assert told(("field", "New password", 0, 0, 300), ("text", "sunshine", 5, 0, 80), ("text", "Name", 0, 90, 80)) == \
        ["New password", HIDDEN, "Name"]
    for same in ([("text", "Password", 0, 0, 90), ("text", "Forgot password?", 100, 0, 120), ("button", "Sign in", 0, 40, 80)],
                 [("text", "Email", 0, 0, 60), ("text", "mia@example.com", 0, 30, 120), ("text", "Password", 0, 60, 90)],
                 [("text", "Password", 0, 0, 90), ("text", "Sign in", 0, 40, 80), ("text", "Total 24", 0, 90, 80)],
                 [("text", "Password must contain a number", 0, 0, 300), ("text", "Row 2", 0, 30, 80)],
                 [("button", "Pin", 0, 0, 40), ("text", "Report2026", 50, 0, 90)],
                 [("field", "Search", 0, 0, 300), ("text", "sunshine12", 5, 0, 80)]):
        assert told(*same) == [t for _, t, *_ in same]


def test_it_asks_before_the_first_picture(seen):
    asked, answers, told = [], [False, True], []
    seen.watching = told.append
    seen.agree = lambda: (asked.append(1), answers[len(asked) - 1])[1]
    seen.begin()
    assert seen.news() == [] and seen.boxes == [] and told == [False]
    assert seen.news() and len(asked) == 2 and told[-1]
    seen.look()
    assert len(asked) == 2
