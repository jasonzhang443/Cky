"""Volume, battery and lock: which words mean them, and what is done."""
import socket
import time
import types

import pytest

from cky import commands, computer
from cky.computer import carry_out, said, steps
from cky.steps import parse_step


@pytest.mark.parametrize("text,level", [("Set the volume to 30.", 30), ("hey cky, volume 45%", 45), ("turn the volume up to 80 percent", 80), ("turn down the volume to 20", 20),
                                        ("volume at half", 50), ("full volume", 100), ("set the volume to max", 100), ("put the sound at fifty", 50), ("volume to zero please", 0)])
def test_an_exact_volume(text, level):
    assert steps(text) == [{"do": "volume", "level": level}]


@pytest.mark.parametrize("text", ["turn the volume up", "set the volume to 130", "what volume is this box", "set the brightness to 30", "mute the group chat", "unmute sam",
                                  "lock the door", "lock", "volume 2 of the book", "write that the battery is low"])
def test_other_things_are_left_alone(text):
    assert steps(text) is None and said(text, Computer()) is None


def test_mute_is_not_the_same_as_unmute():
    assert steps("mute") == [{"do": "mute", "on": True}] and steps("turn off the sound") == steps("mute it")
    assert steps("Unmute the computer") == [{"do": "mute", "on": False}] == steps("turn the sound on")
    assert steps("lock my computer") == [{"do": "lock"}] == steps("Lock the screen please")


class Computer:
    def __init__(self, level=60, muted=False, battery=(81, False)):
        self.level, self.muted, self.full = level, muted, battery

    def sound(self): return self.level, self.muted
    def set_level(self, level): self.level = level
    def set_mute(self, on): self.muted = on
    def battery(self): return self.full


def test_it_is_set_and_taken_back():
    c, step = Computer(muted=True), {"do": "volume", "level": 30}
    carry_out(step, None, c)
    assert c.sound() == (30, False)
    [back] = commands.backwards([step])
    carry_out(back, None, c)
    assert c.level == 60


def test_already_muted_stays_muted():
    c = Computer(muted=True)
    carry_out({"do": "mute", "on": True}, None, c)
    assert c.muted


def test_a_speaker_without_a_volume_still_mutes_by_the_key():
    pressed = []
    carry_out({"do": "mute", "on": True}, types.SimpleNamespace(press=lambda *a: pressed.append(a)), computer.Neither())
    assert pressed == [("mute", 1)]
    with pytest.raises(ValueError):
        carry_out({"do": "volume", "level": 3}, None, computer.Neither())


@pytest.mark.parametrize("text", ["How much battery is left?", "what's my battery level", "how much battery do I have left", "how full is the battery"])
def test_the_battery(text):
    assert said(text, Computer()) == "The battery is at 81%, and not plugged in."
    assert said(text, Computer(battery=None)) == "This computer has no battery that I can see."


def test_how_loud():
    assert said("what's the volume?", Computer(muted=True)) == "The volume is at 60%, but the sound is muted."
    assert said("what's the volume", computer.Neither()).startswith("I can't tell")


def test_the_words_claude_uses():
    assert parse_step("volume 30") == {"do": "volume", "level": 30}
    with pytest.raises(ValueError):
        parse_step("volume 300")


def test_the_battery_as_a_mac_tells_it(monkeypatch):
    told = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t64%; discharging; 5:10 remaining present: true"
    monkeypatch.setattr(computer.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout=told, returncode=0))
    assert computer.Mac().battery() == (64, False)
    monkeypatch.setattr(computer.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout="44 false\n", returncode=0))
    assert computer.Mac().sound() == (44, False)
    monkeypatch.setattr(computer.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout="missing value false\n", returncode=0))
    with pytest.raises(ValueError, match="own volume"):
        computer.Mac().sound()


@pytest.mark.parametrize("text,on", [("Turn on dark mode", True), ("dark mode please", True), ("turn off dark mode", False), ("switch to light mode", False), ("dark mode off", False),
                                     ("turn dark mode on", True), ("use dark mode", True), ("disable dark mode", False), ("switch my mac to dark mode", True), ("turn off light mode", True),
                                     ("go back to light mode", False), ("turn on night mode", True)])
def test_dark_mode(text, on):
    assert steps(text) == [{"do": "dark", "on": on}]


@pytest.mark.parametrize("text", ["what is dark mode", "make the background dark", "turn off the light", "open dark mode settings", "dark", "is sam online", "what computer should i buy",
                                  "how long has the meeting been on", "turn on dark mode in slack"])
def test_dark_and_questions_about_other_things(text):
    assert steps(text) is None and said(text, Computer()) is None


def test_dark_mode_is_taken_back():
    was = []
    c = types.SimpleNamespace(dark=lambda: False, set_dark=was.append)
    step = {"do": "dark", "on": True}
    carry_out(step, None, c)
    [back] = commands.backwards([step])
    carry_out(back, None, c)
    assert was == [True, False]


def test_what_computer_this_is():
    c = types.SimpleNamespace(about=lambda: ("macOS 15.1", "Apple M1", 8 * 2 ** 30), on_for=lambda: 2 * 86400 + 3 * 3600 + 59)
    assert said("What computer is this?", c) == "This computer runs macOS 15.1, has the processor Apple M1 and has 8 GB of memory."
    assert said("how much RAM do I have", c) == said("which version of Windows do I have?", c) == said("what kind of computer is this", c)
    assert said("How long has my computer been on?", c) == "This computer was last started 2 days and 3 hours ago."
    assert computer.lasted(20) == "less than a minute" and computer.lasted(3660) == "1 hour and 1 minute"


@pytest.mark.parametrize("claude,other,answer", [(True, False, "You're online, and"), (False, True, "You're online, but"), (False, False, "I can't reach the internet")])
def test_am_i_online(monkeypatch, claude, other, answer):
    monkeypatch.setattr(computer, "reached", lambda addresses: [claude, other])
    assert said("am I online?", Computer()).startswith(answer) and said("is my wifi working", Computer()).startswith(answer)


def test_an_address_that_never_answers_does_not_hold_us_up():
    with socket.create_server(("127.0.0.1", 0)) as silent:
        began = time.monotonic()
        assert computer.reached(["http://127.0.0.1:1/", f"http://127.0.0.1:{silent.getsockname()[1]}/"], 0.5) == [False, False]
    assert time.monotonic() - began < 1.5
