"""The microphone process, with a stand-in for the sound library."""
import sys
import threading
import time

import pytest

from cky.ear import Microphone

FAKE = """
import sys, threading, time, types
class PortAudioError(Exception): pass
class RawInputStream:
    def __init__(self, callback, blocksize, **_): self.callback, self.size = callback, blocksize * 4
    def start(self):
        if {fail}: raise PortAudioError("No microphone found")
        def run():
            while True:
                self.callback(b"\\0" * self.size, None, None, None); time.sleep(0.005)
        threading.Thread(target=run, daemon=True).start()
sys.modules["sounddevice"] = types.SimpleNamespace(PortAudioError=PortAudioError, RawInputStream=RawInputStream)
from cky import ear
ear.main(int(sys.argv[1]), int(sys.argv[2]))
"""


def start(fail=False, command=None):
    blocks, ends, first = [], [], threading.Event()
    ear = Microphone(16000, 480, lambda b: (blocks.append(b), first.set()), lambda w: (ends.append(w), first.set()),
                     command or [sys.executable, "-c", FAKE.format(fail=fail)])
    return ear, blocks, ends, first


def test_sound_arrives_and_closing_ends_the_process():
    ear, blocks, ends, first = start()
    assert first.wait(10) and len(blocks[0]) == 1920
    ear.close()
    ear.process.wait(3)
    time.sleep(0.05)
    assert ends == []


def test_a_missing_microphone_is_reported():
    ear, blocks, ends, first = start(fail=True)
    assert first.wait(10) and ends == ["No microphone found"] and blocks == []


def test_closing_works_even_when_the_process_is_stuck():
    ear, *_ = start(command=[sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(99)"])
    while not ear.process:
        time.sleep(0.01)
    time.sleep(0.2)
    began = time.perf_counter()
    ear.close()
    assert time.perf_counter() - began < 0.05
    ear.process.wait(3)


def test_closing_before_it_has_started_leaves_nothing_running():
    ear, blocks, ends, _ = start()
    ear.close()
    end = time.monotonic() + 5
    while not ear.process and time.monotonic() < end:
        time.sleep(0.01)
    ear.process.wait(3)
    time.sleep(0.05)
    assert blocks == [] and ends == []


def test_a_program_that_cannot_start_is_reported():
    _, _, ends, first = start(command=["/no/such/program"])
    assert first.wait(5) and len(ends) == 1


def test_the_process_ends_with_the_app():
    ear, _, _, first = start()
    assert first.wait(10)
    ear.process.stdin.close()  # what happens when the app is gone
    ear.process.wait(3)


def test_the_voice_turns_on_and_off(monkeypatch):
    from cky import voice
    from cky.config import Settings
    monkeypatch.setattr(voice, "load_model", lambda name: type("M", (), {"SPARE": 0, "transcribe": lambda *a, **k: ([], None)})())
    monkeypatch.setattr(voice, "Microphone", lambda *a, **k: Microphone(*a, **k, command=[sys.executable, "-c", FAKE.format(fail=False)]))
    states = []
    v = voice.Voice(Settings(), lambda t: None, lambda *s: states.append(s[0]), None)
    assert v._loaded.wait(5)
    for _ in range(3):
        v.set_on(True)
        end = time.monotonic() + 10
        while states[-1] != "listening" and time.monotonic() < end:
            time.sleep(0.01)
        v.set_on(False)
    assert states == ["loading", "listening", "off"] * 3
