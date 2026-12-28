"""A reader that stands in for a faster one rests, but never when the screen is needed."""
import threading
import time

from cky.eye import Eye, Item


class Slow:
    standing_in = True


def rest(eye, took=0.5):
    began = time.perf_counter()
    eye._rest(eye._reader, began, took)
    return time.perf_counter() - began


def test_it_rests_four_times_as_long_as_it_read_when_nothing_is_asked():
    eye = Eye(reader=Slow())
    assert 1.9 < rest(eye) < 2.6
    eye._reader = type("Fast", (), {"standing_in": False})()
    assert rest(eye) < 0.1


def test_a_task_or_someone_speaking_ends_the_rest():
    eye = Eye(reader=Slow())
    eye.working = lambda: True
    assert rest(eye) < 0.1
    eye.working = lambda: False
    threading.Timer(0.2, eye.needed).start()
    assert rest(eye) < 0.6


def test_nothing_is_found_where_it_was_before_the_screen_changed():
    eye, stop = Eye(reader=Slow()), threading.Event()
    eye.scene.update(texts=[Item("text", "Save", 50, 50, 40, 16)])
    eye.last_change = time.perf_counter()

    def read():
        eye.scene.update(texts=[Item("text", "Save", 50, 300, 40, 16)])
        eye.read_up_to = time.perf_counter()
    threading.Timer(0.3, read).start()
    assert eye.wait_for("Save", 3, stop)[0].y == 300


def test_stop_ends_the_wait_for_a_reader_that_is_behind():
    eye, stop = Eye(reader=Slow()), threading.Event()
    eye.last_change = time.perf_counter()
    threading.Timer(0.2, stop.set).start()
    began = time.perf_counter()
    assert eye.wait_for("Save", 3, stop) == []
    assert time.perf_counter() - began < 1
