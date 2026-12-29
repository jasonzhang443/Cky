"""Sums, units and dates that are answered at once, and what is left to Claude."""
import time
from datetime import datetime

import pytest

from cky.quick import Quick
from tests.test_speaker import s, until  # noqa: F401, s is a session


@pytest.fixture
def q():
    return Quick(lambda: datetime(2027, 3, 3, 14, 5))  # a Wednesday


@pytest.mark.parametrize("words,answer", [
    ("What's 15% of 240?", "15% of 240 = 36"),
    ("Hey Cky, what is 12 times 37", "12 × 37 = 444"),
    ("calculate 1,250 divided by 8", "1,250 ÷ 8 = 156.25"),
    ("what's two hundred and fifty plus seventeen", "250 + 17 = 267"),
    ("240 plus 15 percent", "240 + 15% = 276"),
    ("what is 80 minus 25%", "80 - 25% = 60"),
    ("what's 2 + 3 * 4", "2 + 3 × 4 = 14"),
    ("what is (2 + 3) * 4", "(2 + 3) × 4 = 20"),
    ("square root of 144", "√144 = 12"),
    ("what's the square root of 2", "√2 = about 1.4142"),
    ("what is 10 divided by 3", "10 ÷ 3 = about 3.3333"),
    ("what is 12 squared", "12^2 = 144"),
    ("what is 2 to the power of 10", "2^10 = 1,024"),
    ("half of 90", "45"),
    ("what's a third of 60", "20"),
    ("3 million divided by 12", "3,000,000 ÷ 12 = 250,000"),
    ("what is 5 minus 8", "5 - 8 = -3"),
    ("what's 0.1 plus 0.2", "0.1 + 0.2 = 0.3"),
    ("84 split 3 ways", "84 ÷ 3 = 28"),
    ("what's a 20% tip on 45", "The tip is 9, so 54 in all."),
    ("what percent of 80 is 20", "20 is 25% of 80."),
    ("20 is what percent of 80", "20 is 25% of 80."),
    ("what is 7 divided by 0", "Nothing can be divided by zero."),
    ("Convert 10 miles to kilometers", "10 miles are about 16.093 kilometers."),
    ("how many feet in a mile", "A mile is 5,280 feet."),
    ("what's 72 fahrenheit in celsius", "72 °F is about 22.2 °C."),
    ("-40 c in f", "-40 °C is -40 °F."),
    ("how many ounces are in 2 pounds", "2 pounds are 32 ounces."),
    ("90 minutes in hours", "90 minutes are 1.5 hours."),
    ("60 miles per hour in km/h", "60 miles per hour are about 96.561 km/h."),
    ("What time is it?", "It's 2:05 PM."),
    ("what's the date", "It's Wednesday, March 3, 2027."),
    ("what day is tomorrow", "That is Thursday, March 4."),
    ("what day is the 4th of July", "That is Sunday, July 4."),
    ("what day was January 1, 2000", "That was Saturday, January 1, 2000."),
    ("how many days until Friday", "2 days, until Friday, March 5."),
    ("how many days till Wednesday", "7 days, until Wednesday, March 10."),
    ("how long until Christmas", "297 days, until Saturday, December 25."),
    ("how many weeks until May 1st", "8 weeks and 3 days, until Saturday, May 1."),
    ("what's the date in 3 weeks", "That is Wednesday, March 24.")])
def test_answers(q, words, answer):
    assert q.said(words) == answer


@pytest.mark.parametrize("words", [
    "open the second tab", "what is 24/7", "10-12", "what is 911", "what's on my screen", "what is 5", "scroll down 3 times", "10 pounds in dollars",
    "what time is it in the email", "what is the best of 3", "click 12", "type 5 plus 5", "how many emails are in my inbox", "what day is the meeting",
    "what is 10% off the price in the cart", "reply to 3 of them", "plus 5", "when is Easter", "how many miles in 3 kilograms", "what's 2 to the power of 9999",
    "set the volume to 50%", "50%", "turn it down and 5", "go to page 3 of 10", "how long is this video", "add 20 to the total in the sheet", "3 of 5", "24 / 7 support", "1/2", "2027-03-04", "555-1234"])
def test_the_rest_is_left_to_claude(q, words):
    assert q.said(words) is None


def test_goes_on_with_the_result(q):
    q.said("what's 12 times 12")
    assert q.said("divided by 9") == "16"
    assert q.said("plus 10%") == "17.6"
    assert q.steps("type the answer") == [{"do": "type", "text": "17.6"}]
    q._at = time.monotonic() - q.GO_ON_S - 1
    assert q.said("times 2") is None and q.steps("type the answer") is None


def test_the_answer_is_typed_without_signs_between_the_digits(q):
    q.said("what's 1,000 times 1,250")
    assert q.steps("Write the result here.") == [{"do": "type", "text": "1250000"}]


def test_a_session_answers_at_once_and_claude_hears_of_it_later(q, s):
    asked = []
    s.brain = type("Brain", (), {"ask": lambda _, text: asked.append(text), "interrupt": lambda _: None})()
    s.quick = q
    s.submit("what's 15% of 240?")
    assert ("reply", "15% of 240 = 36") in s.ui.log and not asked
    s.submit("put it into the budget table")
    assert until(lambda: asked) and "with “15% of 240 = 36”" in asked[0]
