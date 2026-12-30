"""“Tell me when it says Done”: words that are waited for on this computer, without Claude."""
import time

import pytest

from cky import lookout
from cky.eye import Item, Scene
from cky.lookout import Lookout, amount, beside, follows, says, understood
from cky.session import Session
from cky.taught import Taught


@pytest.mark.parametrize("text, words, gone", [
    ("Tell me when it says Done.", ["Done"], False),
    ("Hey Cky, let me know when it says 99 percent", ["99%"], False),
    ("tell me when it says Done or Failed", ["Done", "Failed"], False),
    ("Can you tell me when the page shows Order confirmed?", ["Order confirmed"], False),
    ("tell me when “Save and close” shows up", ["Save and close"], False),
    ("tell me when you see the word Delivered on the screen", ["Delivered"], False),
    ("tell me when the word Uploading disappears", ["Uploading"], True),
    ("let me know when it no longer says Loading", ["Loading"], True),
    ("let me know when it doesn’t say Loading anymore", ["Loading"], True)])
def test_understands_exact_words(text, words, gone):
    assert understood(text) == (words, gone)


@pytest.mark.parametrize("text", [
    "tell me when the download is finished", "tell me when it says that the order shipped", "tell me when a new email appears",
    "tell me when it says Done and close it", "tell me when it says Done, then close it", "tell me what it says", "tell me when it shows a cat",
    "tell me when Anna shows up", "tell me if it says something bad", "tell me when it says", "click Done", "it says Done"])
def test_leaves_the_rest_to_claude(text):
    assert understood(text) is None


def test_whole_words_and_signs_count():
    assert says("Done", "All done!") and not says("Done", "Abandoned") and not says("99%", "99 items") and says("99%", "99% of 3 GB")


def item(text):
    return Item("text", text, 100, 100, 50, 12)


def until(true, seconds=3):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.01)
    return true()


@pytest.fixture
def wait(monkeypatch):
    monkeypatch.setattr(Lookout, "GONE_S", 0.3)
    scene, told = Scene(), []
    scene.update(texts=[item("Uploading"), item("Cancel")])
    return scene, told, Lookout(scene, lambda text: told.append(text))


def test_tells_once_when_words_show_up(wait):
    scene, told, look = wait
    assert "“Done” or “Failed” shows up" in look.said("Tell me when it says Done or Failed")
    assert "“Done” or “Failed”" in look.said("What are you watching for?")
    scene.update(texts=[item("Not abandoned")])
    time.sleep(0.4)
    assert not told
    began = time.perf_counter()
    scene.update(texts=[item("Upload failed")])
    assert until(lambda: told == ["“Failed” is on the screen now."]) and time.perf_counter() - began < 0.2
    scene.update(texts=[item("Done")])
    time.sleep(0.4)
    assert len(told) == 1 and look.said("what are you watching for") == "I'm not watching for anything."


def test_tells_when_words_have_gone_for_good(wait):
    scene, told, look = wait
    assert "is gone" in look.said("tell me when it stops saying Uploading")
    scene.update(texts=[item("Cancel")])
    time.sleep(0.1)
    scene.update(texts=[item("Uploading"), item("Cancel")])  # read again after a moment
    time.sleep(0.4)
    scene.update(texts=[])  # a locked screen can't be read
    time.sleep(0.5)
    assert not told
    scene.update(texts=[item("Cancel")])
    assert until(lambda: told == ["“Uploading” is gone from the screen."])


def test_says_when_there_is_nothing_to_wait_for(wait):
    _, told, look = wait
    assert "already" in look.said("tell me when it says Uploading")
    assert "don't see" in look.said("tell me when it no longer says Loading")
    assert look.said("scroll down") is None and look.said("stop watching") == "I'm not watching for anything."


def test_can_be_ended(wait):
    scene, told, look = wait
    look.said("tell me when it says Done")
    assert "no longer" in look.said("Stop watching")
    scene.update(texts=[item("Done")])
    time.sleep(0.4)
    assert not told


class Ui:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *a: self.log.append((name, *a))


class Hands:
    halts = 0

    def __init__(self):
        import threading
        self.stop, self.pointer = threading.Event(), None

    def halt(self):
        self.stop.set()


@pytest.fixture
def session(tmp_path):
    runner = type("Runner", (), {"roll": None, "hands": Hands(), "clear_approval": lambda s: None})()
    s = Session(runner, Ui(), None, taught=Taught(tmp_path / "taught.json"))
    s.scene = Scene()
    s.scene.update(texts=[item("Uploading")])
    s.lookout = Lookout(s.scene, s.spotted)
    return s


def test_in_a_session_it_needs_no_claude_and_waits_for_an_open_question(session):
    session.heard("Tell me when it says Done.")
    assert session.brain is None and "I'll tell you" in session.ui.log[-1][1]
    session._awaiting = True
    session.scene.update(texts=[item("Done")])
    time.sleep(0.6)
    assert ("beep",) not in session.ui.log
    session._awaiting = False
    assert until(lambda: ("beep",) in session.ui.log) and ("reply", "“Done” is on the screen now.") in session.ui.log


def test_stop_ends_it_but_typing_does_not(session):
    session.submit("tell me when it says Done")
    with session.acting():
        session.takeover()  # the person typed while something ran
    assert session.runner.hands.stop.is_set() and session.lookout._waits
    session.submit("stop")
    assert not session.lookout._waits


@pytest.mark.parametrize("text, want", [
    ("Tell me when the total changes.", ("total", "changed", None)), ("let me know when the price drops below 50", ("price", "below", 50)),
    ("tell me when the price goes under $1,200", ("price", "below", 1200)), ("alert me when Bitcoin goes above 100000", ("Bitcoin", "above", 100000)),
    ("tell me when my score reaches 20", ("score", "at", 20)), ("tell me when Apple goes up", ("Apple", "up", None)),
    ("tell me when the battery drops to 20 percent", ("battery", "at", 20)), ("tell me when the items left falls", ("items left", "down", None))])
def test_understands_what_number_to_follow(text, want):
    assert follows(text) == want


@pytest.mark.parametrize("text", ["tell me when it changes", "tell me when the page changes", "tell me when the weather changes",
                                  "tell me when the price drops and buy it", "tell me when something goes up", "the total changes"])
def test_other_changes_are_for_claude(text):
    assert follows(text) is None


@pytest.mark.parametrize("shown, n", [("$1,234.50", 1234.5), ("1.234,50 €", 1234.5), ("85%", 85), ("1,234", 1234), ("0,75", 0.75), ("-3.2", -3.2), ("12.5", 12.5),
                                      ("1,234,567", 1234567), ("1.2 M", 1200000), ("€ 9,99", 9.99)])
def test_amounts(shown, n):
    assert amount(shown) == n


def at(text, x, y, w=60, h=14):
    return Item("text", text, x, y, w, h)


def test_finds_the_number_that_belongs_to_a_name():
    form = [at("Subtotal", 100, 100), at("$40.00", 400, 101), at("Total", 100, 130), at("$45.20", 400, 131), at("Visitors", 100, 200), at("1,204", 100, 225),
            at("3 items left", 100, 300), at("Progress: 45% of 3 GB", 100, 330), at("Updated 12:30", 100, 360), at("Plan $12/month", 100, 390)]
    assert [beside(n, form) for n in ("total", "Subtotal", "visitors", "items left", "progress", "updated", "tax", "plan")] == [
        "$45.20", "$40.00", "1,204", "3", "45%", None, None, "$12"]
    assert beside("price", [at("$5 shipping", 100, 50, h=10), at("$129.99", 100, 100, h=30)]) == "$129.99"


def test_follows_a_number(wait, monkeypatch):
    monkeypatch.setattr(Lookout, "SURE_S", 0.2)
    scene, told, look = wait
    scene.update(texts=[at("Total", 100, 130), at("$45.20", 400, 131)])
    assert "“total” is $45.20 now" in look.said("Tell me when the total drops below 40")
    assert "until it is below 40" in look.said("what are you watching for")
    scene.update(texts=[at("Total", 100, 130), at("$42.00", 400, 131)])
    time.sleep(0.6)
    assert not told
    scene.update(texts=[at("Total", 100, 130)])  # the page loads again
    time.sleep(0.4)
    scene.update(texts=[at("Total", 100, 130), at("$39.99", 400, 131)])
    assert until(lambda: told) and told == ["“total” went from $45.20 to $39.99."]
    assert look.said("tell me when the total is below 40") == "“total” is $39.99 already."
    assert look.said("tell me when the tax changes") is None


def test_a_number_misread_for_a_moment_is_no_news(wait, monkeypatch):
    monkeypatch.setattr(Lookout, "SURE_S", 0.5)
    scene, told, look = wait
    scene.update(texts=[at("Total: 45", 100, 130)])
    look.said("Tell me when the total changes")
    scene.update(texts=[at("Total: 46", 100, 130)])
    time.sleep(0.2)
    scene.update(texts=[at("Total: 45", 100, 130)])
    time.sleep(0.8)
    assert not told
