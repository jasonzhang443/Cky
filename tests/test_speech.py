"""Synthetic speech through the real phrase cutter and recogniser. Needs espeak-ng."""
import io
import queue
import shutil
import subprocess
import time
import wave

import numpy as np
import pytest

from cky import commands
from cky.config import Settings
from cky.voice import BLOCK, RATE, PhraseCutter, Voice, load_model

if not shutil.which("espeak-ng"):
    pytest.skip("espeak-ng is not installed", allow_module_level=True)


def speak(text):
    raw = subprocess.run(["espeak-ng", "-v", "en-us", "-s", "150", "--stdout", text], capture_output=True, check=True).stdout
    with wave.open(io.BytesIO(raw)) as w:
        rate, data = w.getframerate(), np.frombuffer(w.readframes(10**9), "<i2").astype("f4") / 32768
    return np.interp(np.arange(0, len(data), rate / RATE), np.arange(len(data)), data).astype("f4")


def test_speech_becomes_commands():
    v = Voice.__new__(Voice)
    v.settings = Settings()
    v._model = load_model("base.en")
    v.transcribe(np.zeros(RATE, "f4"))
    noise = np.random.default_rng(0).normal(0, 0.001, RATE).astype("f4")
    sound = np.concatenate([noise] + [np.concatenate([speak(t), noise]) for t in ("Scroll down a lot.", "Open notepad.")])
    cutter, heard, took = PhraseCutter(), [], []
    for i in range(0, len(sound) - BLOCK, BLOCK):
        if (phrase := cutter.feed(sound[i:i + BLOCK])) is not None:
            t = time.perf_counter()
            heard.append(v.transcribe(phrase))
            took.append(round((time.perf_counter() - t) * 1000))
    print("heard", heard, "ms", took)
    steps = [commands.parse(h, lambda n: "notepad.exe") for h in heard]
    assert [s[0]["do"] for s in steps] == ["scroll", "open"]
    assert v.transcribe(noise) == ""


def test_microphone_to_text_delay():
    """Plays speech at real speed into the real worker thread and times it from the last word."""
    class T:
        add = staticmethod(lambda *a: None)
    heard = queue.Queue()
    v = Voice(Settings(), lambda t: heard.put((time.perf_counter(), t)), lambda *a: None, T)
    assert v._loaded.wait(40)
    v.on.set()
    noise = np.random.default_rng(0).normal(0, 0.001, RATE * 2).astype("f4")
    delays = []
    for said in ("Scroll down a lot.", "Open notepad.", "Press enter."):
        words = speak(said)
        words = words[:np.flatnonzero(np.abs(words) > 0.02)[-1]]
        sound, began = np.concatenate([noise[:RATE // 2], words, noise]), time.perf_counter()
        for n, i in enumerate(range(0, len(sound) - BLOCK, BLOCK)):
            time.sleep(max(0, began + n * BLOCK / RATE - time.perf_counter()))
            v.audio.put(sound[i:i + BLOCK])
        at, text = heard.get(timeout=5)
        assert commands.plain(text) == commands.plain(said)
        delays.append(round((at - began - 0.5 - len(words) / RATE) * 1000))
    print("ms from last word to text", delays)
    assert max(delays) < 1500


def test_dictation_from_speech():
    """One stream of speech at real speed: the commands around it, and a letter with pauses to think."""
    from cky.runner import Runner
    from cky.session import Session
    from tests.test_dictation import Page
    from tests.test_logic import FakeApps, FakeBrain, FakeEye, FakeHands, FakeUi

    class T:
        add = staticmethod(lambda *a: 0.0)
    ses = Session(Runner(FakeEye(), FakeHands(), FakeApps()), FakeUi(), T)
    ses.brain, ses.runner.hands.pointer = FakeBrain(), None
    heard = []
    v = Voice(Settings(), lambda t: (heard.append(t), ses.heard(t)), lambda *a: None, T)
    ses.on_dictation = lambda on: v.dictate((lambda: ses.dictation.before if ses.dictation else "") if on else None)
    assert v._loaded.wait(40)
    v.on.set()
    noise = np.random.default_rng(0).normal(0, 0.001, RATE * 4).astype("f4")
    parts = [("Start dictating.", .5), ("Hello Maria,", 1), ("New paragraph.", 1), ("Thank you for the flowers.", 1),
             ("They arrived on Monday,", .5), ("and they look wonderful.", 1), ("This sentence is wrong.", 1), ("Scratch that.", 1),
             ("Thank you.", 1), ("Stop dictating.", 2)]
    sound = np.concatenate([noise[:RATE]] + [x for t, gap in parts for x in (speak(t), noise[:int(RATE * gap)])])
    began = time.perf_counter()
    for n, i in enumerate(range(0, len(sound) - BLOCK, BLOCK)):
        time.sleep(max(0, began + n * BLOCK / RATE - time.perf_counter()))
        v.audio.put(sound[i:i + BLOCK])
    end = time.monotonic() + 5
    while ses.dictation and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(0.2)
    text = Page(ses.runner.hands).text
    print("heard", heard, "typed", repr(text))
    assert ses.dictation is None and not ses.brain.asked
    words = commands.plain(text)
    assert text.startswith("Hello, M") and "\n\n" in text and "wrong" not in text
    assert "thank you for the flowers" in words and "look wonderful" in words and words.endswith("thank you")
