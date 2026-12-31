"""Timers and reminders: what is understood, when they are due, and that they outlast a restart."""
import json
import time
from datetime import datetime

import pytest

from cky.timers import Timers, following, seconds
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


@pytest.mark.parametrize("words,answer", [
    ("Remind me every 30 minutes to stretch.", "I'll remind you to stretch every 30 minutes, first at 2:50 PM."),
    ("remind me to drink water every hour", "I'll remind you to drink water every hour, first at 3:20 PM."),
    ("every hour and a half remind me to walk", "I'll remind you to walk every 90 minutes, first at 3:50 PM."),
    ("remind me every other day to run", "I'll remind you to run every 2 days, first at 2:20 PM on Friday."),
    ("remind me every other hour to stand up", "I'll remind you to stand up every 2 hours, first at 4:20 PM."),
    ("remind me every weekday at 8:45 a.m. to join the call", "I'll remind you to join the call every weekday at 8:45 AM, first at 8:45 AM tomorrow."),
    ("remind me to take my pills every day at 9", "I'll remind you to take your pills every day at 9:00 AM, first at 9:00 AM tomorrow."),
    ("remind me to water the plants at 9 every evening", "I'll remind you to water the plants every day at 9:00 PM, first at 9:00 PM."),
    ("remind me on Mondays and Thursdays at 7 pm to take out the trash", "I'll remind you to take out the trash every Monday and Thursday at 7:00 PM, first at 7:00 PM tomorrow."),
    ("wake me up every weekend at 10", "I'll remind you every Saturday and Sunday at 10:00 AM, first at 10:00 AM on Saturday."),
    ("remind me every Friday to check the report", "At what time? Say it like “remind me every Friday at 8 …”."),
    ("remind me every 10 seconds to blink", "I can remind you once a minute at most."),
    ("remind me on Friday at 10 to call Ada", "I'll remind you to call Ada at 10:00 AM on Friday."),
    ("remind me to call Ada at 3 pm on Monday", "I'll remind you to call Ada at 3:00 PM on Monday."),
    ("remind me next Wednesday at 9 to vote", "I'll remind you to vote at 9:00 AM on Wednesday, March 10.")])
def test_what_comes_back_and_other_days(timers, words, answer):
    assert timers.said(words) == answer


@pytest.mark.parametrize("words", ["remind me every time I open Chrome", "remind me to call everyone on Monday", "snooze", "snooze the alarm app"])
def test_what_is_no_rule(timers, words):
    assert timers.said(words) is None


def test_a_repeating_one_comes_back_until_it_is_ended(tmp_path):
    clock, told = [NOON_ISH], []
    t = Timers(tmp_path / "t.json", lambda text: told.append(text), lambda: clock[0])
    t.said("remind me every 30 minutes to stretch")
    clock[0] += 1801
    assert until(lambda: told and t._all[0]["at"] == NOON_ISH + 3600)
    assert told == ["Reminder: stretch."]
    clock[0] = NOON_ISH + 5 * 3600 + 60  # the computer slept
    assert until(lambda: len(told) == 2 and t._all[0]["at"] > clock[0])
    assert "was due at 3:20 PM" in told[1] and t._all[0]["at"] == NOON_ISH + 5.5 * 3600
    assert t.said("what are my reminders") == "Reminder to stretch every 30 minutes, next at 7:50 PM."
    again = Timers(tmp_path / "t.json", lambda text: False, lambda: clock[0])
    assert again._all == t._all and again._all[0]["every"] == 1800
    assert t.said("stop reminding me to stretch") == "I cancelled the reminder to stretch." and not t._all


def test_weekdays_skip_the_weekend(timers):
    timers.said("remind me every weekday at 9 to plan")
    friday = datetime(2027, 3, 5, 9, 0, 1)
    assert following(timers._all[0], friday) == datetime(2027, 3, 8, 9)


def test_snooze(tmp_path):
    clock, told = [NOON_ISH], []
    t = Timers(tmp_path / "t.json", lambda text: told.append(text), lambda: clock[0])
    t.said("remind me in 5 minutes to call my mother")
    clock[0] += 300
    assert until(lambda: told and not t._all)
    assert t.said("Snooze.") == "I'll remind you to call your mother in 10 minutes, at 2:35 PM."
    assert t.said("remind me again in an hour") == "I'll remind you to call your mother in 1 hour, at 3:25 PM."
    assert t.said("remind me again tomorrow at 9") == "I'll remind you to call your mother at 9:00 AM tomorrow."
    clock[0] += Timers.FRESH_S + 1
    assert t.said("snooze") is None


@pytest.mark.parametrize("kept", [{"every": "often"}, {"days": [9]}, {"every": 0}, {"days": "x", "h": 1, "m": 1}])
def test_a_damaged_file_does_no_harm(tmp_path, kept):
    (tmp_path / "t.json").write_text(json.dumps([{"at": NOON_ISH + 9e5, "what": "x", "kind": "reminder", **kept}]))
    for t in Timers(tmp_path / "t.json", lambda text: False, lambda: NOON_ISH)._all:
        assert t.get("every", 60) >= 60 and not t.get("days")
