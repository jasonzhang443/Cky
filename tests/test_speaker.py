"""Answers said out loud: when, when not, and without hearing itself."""
import threading
import time

import numpy as np
import pytest

from cky import voice as voices
from cky.config import Settings
from cky.session import Session
from cky.speaker import LONGEST, NoSound, Speaker, _Program, speakable
from cky.taught import Taught


class Talker:
    """Takes a while to say something, as a voice does."""

    def __init__(self, seconds=0.2):
        self.seconds, self.began, self.ended = seconds, [], []

    def say(self, text, cancelled):
        self.began.append(text)
        self.ended.append((text, not cancelled.wait(self.seconds)))


def until(true, seconds=3):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.005)
    return true()


def test_leaves_out_what_sounds_odd():
    assert speakable("**Done.** See [the page](https://a.b/c) at https://www.example.com/x?y=1") == "Done. See the page at example.com"
    assert speakable("[[volm 1]] <b>hi</b>") == "volm 1 bhi/b"
    long = speakable("This is a sentence of some length. " * 40)
    assert len(long) <= LONGEST and long.endswith(".")


def test_the_newest_answer_wins_and_can_be_cut_short():
    talker = Talker(5)
    s = Speaker(talker)
    s.say("one")
    assert until(lambda: talker.began == ["one"]) and s.speaking
    s.say("two")
    assert until(lambda: talker.began == ["one", "two"]) and talker.ended == [("one", False)]
    s.hush()
    assert until(lambda: len(talker.ended) == 2) and s.speaking  # the last sound is still in the air
    assert until(lambda: not s.speaking)


def test_waits_until_the_person_has_finished():
    talker, busy = Talker(0), [True]
    s = Speaker(talker)
    s.hearing = lambda: busy[0]
    s.say("hello")
    time.sleep(0.2)
    assert not talker.began and not s.speaking
    busy[0] = False
    assert until(lambda: talker.began == ["hello"])


def test_a_voice_that_fails_is_reported():
    told = []
    s = Speaker(type("Broken", (), {"say": lambda *a: 1 / 0})())
    s.on_trouble = told.append
    s.say("hello")
    assert until(lambda: told) and "can't speak" in told[0]


def test_a_computer_without_speakers_is_told_plainly():
    def say(*_):
        raise NoSound("it has no speakers or headphones")
    told = []
    s = Speaker(type("Mute", (), {"say": say})())
    s.on_trouble = told.append
    s.say("hello")
    assert until(lambda: told) and told == ["I can't speak on this computer, because it has no speakers or headphones"]


def test_a_speaking_program_gets_the_words_and_ends_when_told():
    import sys
    cancelled = threading.Event()
    threading.Timer(0.3, cancelled.set).start()
    began = time.monotonic()
    _Program(sys.executable, "-c", "import sys, time; sys.stdin.read(); time.sleep(20)").say("hi", cancelled)
    assert time.monotonic() - began < 2
    with pytest.raises(OSError, match="error 3"):
        _Program(sys.executable, "-c", "import sys; sys.stdin.read(); sys.exit(3)").say("hi", threading.Event())


def test_the_microphone_gets_silence_while_it_speaks(monkeypatch):
    monkeypatch.setattr(voices.Voice, "_work", lambda self: None)
    v = voices.Voice(Settings(), None, lambda *_: None, None)
    loud = np.ones(480, np.float32)
    v._sound(loud.tobytes())
    v.deafened = lambda: True
    v._sound(loud.tobytes())
    first, second = v.audio.get(), v.audio.get()
    assert first.any() and len(second) == 480 and not second.any()


class Ui:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *a: self.log.append((name, *a))


class Hands:
    def __init__(self):
        self.stop, self.stops, self.pointer = threading.Event(), 0, None

    def halt(self):
        self.stop.set()


@pytest.fixture
def s(tmp_path):
    runner = type("Runner", (), {"roll": None, "hands": Hands(), "clear_approval": lambda s: None, "by_model": 0, "begin": lambda s, n: True})()
    runner.apps = type("Apps", (), {"find": lambda s, n: None})()
    scene = type("Scene", (), {"matches": lambda s, w: []})()
    runner.eye = type("Eye", (), {"scene": scene})()
    s = Session(runner, Ui(), None, taught=Taught(tmp_path / "taught.json"))
    s.brain = type("Brain", (), {"ask": lambda *_: None, "interrupt": lambda *_: None})()
    on = [False]

    def aloud(to=None):
        on[0] = on[0] if to is None else to
        return on[0]
    s.aloud, s.talker = aloud, Talker(0.05)
    s.speaker = Speaker(s.talker)
    return s


def test_speaks_only_when_told_to(s):
    s.reply("It is noon.")
    time.sleep(0.1)
    assert not s.talker.began
    s.submit("Speak your answers.")
    assert s.aloud() and until(lambda: len(s.talker.began) == 1)
    s.reply("It is noon.")
    assert until(lambda: s.talker.began[-1] == "It is noon.")
    s.submit("Hey Cky, stop talking.")
    count = len(s.talker.began)
    s.reply("It is one.")
    time.sleep(0.1)
    assert not s.aloud() and len(s.talker.began) == count
    s.submit("say that again")
    assert until(lambda: s.talker.began[-1] == "It is one.")


def test_an_answer_waits_until_the_work_is_done(s):
    s.aloud(True)
    s.busy(True)
    s.reply("Sent.")
    time.sleep(0.1)
    assert not s.talker.began  # until then the microphone has to hear “stop”
    s.busy(False)
    assert until(lambda: s.talker.began == ["Sent."])


def test_a_stop_or_a_new_request_keeps_it_quiet(s):
    s.aloud(True)
    s.talker.seconds = 5
    s.busy(True)
    s.reply("Half done.")
    s.stop("Stopped.")
    s.reply("I was stopped.")
    s.busy(False)
    time.sleep(0.1)
    assert not s.talker.began
    s.reply("A long answer.")
    assert until(lambda: s.talker.began == ["A long answer."])
    s.submit("What is on my screen?")
    assert until(lambda: s.talker.ended == [("A long answer.", False)])


def test_says_so_when_there_is_no_voice(s):
    s.speaker.voice = None
    s.submit("speak your answers")
    assert not s.aloud() and "no voice" in s.ui.log[-1][1]
