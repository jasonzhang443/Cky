"""Timers and reminders: what is understood, when they are due, and that they outlast a restart."""
import time
from datetime import datetime

import pytest

from cky.timers import Timers, seconds
from tests.test_speaker import s, until  # noqa: F401, s is a session

NOON_ISH = datetime(2027, 3, 3, 14, 20).timestamp()  # a Wednesday, 2:20 in the afternoon


@pytest.fixture
def timers(tmp_path):
    t = Timers(tmp_path / "timers.json", lambda text: False, lambda: NOON_ISH)
    t._start = lambda: None
    return t


@pytest.mark.parametrize("words,wanted", [
    ("10 minutes", 600), ("an hour and a half", 5400), ("half an hour", 1800), ("1 hour 20 minutes", 4800), ("90 seconds", 90),
    ("two and a half minutes", 150), ("a quarter of an hour", 900), ("twenty five minutes", 1500), ("2 hours and 5 minutes", 7500), ("1.5 hours", 5400)])
def test_lengths(words, wanted):
    assert seconds(words) == wanted


@pytest.mark.parametrize("words,answer", [
    ("Set a timer for 10 minutes.", "Timer: 10 minutes, until 2:30 PM."),
    ("Hey Cky, start a five minute timer", "Timer: 5 minutes, until 2:25 PM."),
    ("Timer for 90 seconds", "Timer: 1 minute and 30 seconds, until 2:21 PM."),
    ("set a timer for 12 minutes for the pasta", "Timer for pasta: 12 minutes, until 2:32 PM."),
    ("Remind me in half an hour to call my mother", "I'll remind you to call your mother in 30 minutes, at 2:50 PM."),
    ("Remind me to take the bread out in 25 minutes, please.", "I'll remind you to take the bread out in 25 minutes, at 2:45 PM."),
    ("Remind me at 3 p.m. to join Ada's call", "I'll remind you to join Ada's call at 3:00 PM."),
    ("remind me at 3 to stretch", "I'll remind you to stretch at 3:00 PM."),
    ("remind me at 1 to stretch", "I'll remind you to stretch at 1:00 AM tomorrow."),
    ("remind me to leave at half past four", "I'll remind you to leave at 4:30 PM."),
    ("remind me to leave at a quarter to 5", "I'll remind you to leave at 4:45 PM."),
    ("remind me at 15:05 to leave", "I'll remind you to leave at 3:05 PM."),
    ("remind me tomorrow at 9 to pay the rent", "I'll remind you to pay the rent at 9:00 AM tomorrow."),
    ("remind me to pay the rent tomorrow at 4", "I'll remind you to pay the rent at 4:00 PM tomorrow."),
    ("remind me to call Bo at 8 in the evening", "I'll remind you to call Bo at 8:00 PM."),
    ("remind me at noon to eat", "I'll remind you to eat at 12:00 PM tomorrow."),
    ("remind me at midnight to sleep", "I'll remind you to sleep at 12:00 AM tomorrow."),
    ("wake me up at 7 am", "I'll remind you at 7:00 AM tomorrow."),
    ("set an alarm for 6:30 am", "I'll remind you at 6:30 AM tomorrow.")])
def test_what_is_understood(timers, words, answer):
    assert timers.said(words) == answer


@pytest.mark.parametrize("words", ["remind me to call Ada", "remind me of what we said", "remind me at 25 to leave", "open the timer app", "what time is it",
                                   "set the oven timer in the recipe to 10", "remind me at the end to save", "how long is this video", "stop", "cancel",
                                   "delete the first paragraph", "send Ada a reminder in Slack", "wait 10 minutes", "remind me in a while to eat"])
def test_the_rest_is_left_alone(timers, words):
    assert timers.said(words) is None


def test_lists_and_ends_them(timers):
    assert timers.said("how much time is left?") == "No timers or reminders are set."
    timers.said("set a timer for 10 minutes for the pasta")
    timers.said("set a timer for 20 minutes")
    timers.said("remind me at 5 pm to call Ada")
    assert timers.said("what timers are running") == ("Timer for pasta: 10 minutes left, until 2:30 PM. Timer: 20 minutes left, until 2:40 PM. "
                                                      "Reminder to call Ada: 2 hours and 40 minutes left, until 5:00 PM.")
    assert timers.said("cancel the pasta timer") == "I cancelled the timer for pasta."
    assert timers.said("cancel the pasta timer") == "No timer or reminder like that is set."
    assert timers.said("cancel the reminder to call Ada") == "I cancelled the reminder to call Ada."
    timers.said("set a timer for 5 minutes")
    assert timers.said("cancel all timers") == "I cancelled 2 timers."


def test_they_are_told_once_and_wait_while_a_question_is_open(tmp_path):
    told, free = [], [False]

    def tell(text):
        if free[0]:
            told.append(text)
        return free[0]
    t = Timers(tmp_path / "t.json", tell)
    t.said("set a timer for 0.3 seconds for tea")
    time.sleep(0.6)
    assert not told
    free[0] = True
    assert until(lambda: told == ["Time's up for tea."])
    time.sleep(0.8)
    assert len(told) == 1 and Timers(tmp_path / "t.json", tell)._all == []


def test_they_outlast_a_restart(tmp_path):
    clock, told = [time.time()], []
    Timers(tmp_path / "t.json", lambda text: False, lambda: clock[0]).said("remind me in 10 minutes to call my mother")
    clock[0] += 3600
    Timers(tmp_path / "t.json", told.append, lambda: clock[0])
    assert until(lambda: told) and told[0].startswith("Reminder: call your mother. That was due at")


def test_two_at_once_are_told_together(tmp_path):
    clock, told = [time.time()], []
    t = Timers(tmp_path / "t.json", lambda text: False, lambda: clock[0])
    t.said("set a timer for 5 minutes for the eggs")
    t.said("remind me in 5 minutes to call Ada")
    clock[0] += 301
    Timers(tmp_path / "t.json", told.append, lambda: clock[0])
    assert until(lambda: told) and told == ["Time's up for eggs. Reminder: call Ada."]


def test_a_damaged_file_does_no_harm(tmp_path):
    (tmp_path / "t.json").write_text('[{"at": "x"}]')
    assert Timers(tmp_path / "t.json", print)._all == []


def test_a_session_sets_one_and_shows_the_bar_when_it_is_due(tmp_path, s):
    asked = []
    s.brain = type("Brain", (), {"ask": lambda _, text: asked.append(text), "interrupt": lambda _: None})()
    s.timers = Timers(tmp_path / "t.json", s.due)
    s.submit("set a timer for 0.2 seconds")
    assert until(lambda: ("reply", "Time's up.") in s.ui.log) and ("appear",) in s.ui.log and ("beep",) in s.ui.log and not asked
    s.shut = True
    assert s.due("x") is False
