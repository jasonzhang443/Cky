"""The time in other places."""
import time
from datetime import datetime

import pytest

from cky.quick import Quick


@pytest.fixture
def ask(monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield Quick(lambda: datetime(2027, 1, 12, 18, 5)).said
    monkeypatch.undo()
    time.tzset()


@pytest.mark.parametrize("words, answer", [
    ("What time is it in Tokyo?", "It's 8:05 AM on Wednesday in Tokyo, 14 hours ahead of you."),
    ("What's the time in London right now?", "It's 11:05 PM in London, 5 hours ahead of you."),
    ("Hey Cky, what time is it in L.A.?", "It's 3:05 PM in LA, 3 hours behind you."),
    ("time in India", "It's 4:35 AM on Wednesday in India, 10 hours and 30 minutes ahead of you."),
    ("What time is it in Boston?", "It's 6:05 PM in Boston, the same time as here."),
    ("What's the current time in São Paulo?", "It's 8:05 PM in Sao Paulo, 2 hours ahead of you."),
    ("What time is it in Buenos Aires?", "It's 8:05 PM in Buenos Aires, 2 hours ahead of you."),
    ("What's 3 PM London time here?", "3:00 PM in London is 10:00 AM here."),
    ("What is 9:30 a.m. in Tokyo in my time?", "9:30 AM in Tokyo is 7:30 PM the day before here."),
    ("What's three pm in Berlin?", "3:00 PM here is 9:00 PM in Berlin."),
    ("What time is it in Sydney when it's 5 p.m. here?", "5:00 PM here is 9:00 AM the next day in Sydney."),
    ("What's noon Pacific time in Paris?", "12:00 PM in Pacific is 9:00 PM in Paris."),
    ("What's the time difference between Paris and New York?", "Paris is 6 hours ahead of New York now."),
    ("time difference with Seattle", "Seattle is 3 hours behind you now."),
    ("How far ahead is Dubai?", "Dubai is 9 hours ahead of you now.")])
def test_answers(ask, words, answer):
    assert ask(words) == answer


@pytest.mark.parametrize("words", ["What time is it in the meeting invite?", "What time is my flight in Tokyo?", "What's the time in this video?",
                                   "What's 13 pm in Tokyo?", "What is 5 in Paris?", "time in lieu", "What's 25:10 in London?"])
def test_leaves_the_rest_to_claude(ask, words):
    assert ask(words) is None


def test_summer_time(monkeypatch, ask):
    q = Quick(lambda: datetime(2027, 3, 20, 12, 0))  # summer time has begun in New York, and not yet in London
    assert q.said("what time is it in London") == "It's 4:00 PM in London, 4 hours ahead of you."


def test_every_place_has_a_zone():
    from PySide6.QtCore import QTimeZone

    from cky.clocks import _MORE
    assert [z for z in _MORE if not QTimeZone(z.encode()).isValid()] == []
