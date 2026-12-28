"""Lists by voice: what is understood, what is left to Claude, and that nothing gets lost."""
import pytest

from cky.lists import Lists
from tests.test_speaker import s, until  # noqa: F401, s is a session


@pytest.fixture
def lists(tmp_path):
    return Lists(tmp_path / "lists.json")


def test_a_shopping_list(lists):
    assert lists.said("Hey Cky, add milk, eggs and some bread to my shopping list.") == "Added to your shopping list: milk, eggs, bread. It has 3 things on it."
    assert lists.said("Put Milk on the shopping list") == "That is on your shopping list already."
    assert lists.said("What's on my shopping list?") == "On your shopping list: milk, eggs, bread."
    assert lists.said("what's on the grocery list") == "On your shopping list: milk, eggs, bread."
    assert lists.said("take eggs off it") == "Taken off your shopping list: eggs. 2 left."
    assert lists.said("remove the milk from my shopping list") == "Taken off your shopping list: milk. 1 left."
    assert lists.said("remove cheese from my shopping list") == "“cheese” is not on your shopping list."
    assert Lists(lists.path).all == {"shopping": ["bread"]}
    assert lists.said("clear my shopping list").startswith("Your shopping list is empty now")
    assert lists.undo() and lists.all == {"shopping": ["bread"]}


def test_a_task_stays_in_one_piece(lists):
    lists.said("add call Ada and Bo about the trip to my to-do list")
    assert lists.said("read me my to do list") == "On your to do list: call Ada and Bo about the trip."
    assert lists.said("cross call Ada off my todo list").startswith("Taken off")


def test_a_list_of_ones_own(lists):
    assert lists.said("add tent to my camping list") is None
    assert lists.said("Make a list called camping") == "Your camping list is ready. Say “add … to my camping list”."
    assert lists.said("add the tent to my camping list").startswith("Added to your camping list: the tent")
    assert lists.said("what lists do I have") == "Your lists: camping (1)."


def test_asks_which_one(lists):
    lists.said("add red apples and green apples to my shopping list")
    assert lists.said("take apples off my shopping list") == "Which one: red apples, green apples?"


@pytest.mark.parametrize("words", [
    "add this to my wish list", "add it to my shopping list", "add Ada to my mailing list", "add this song to my playlist", "make a numbered list",
    "add milk to the shopping list", "add a row to the price list", "what's on my screen", "delete the list", "clear the contact list", "add 5 to the total",
    "put the window on the left", "show the file list", "make a list of all my open tabs", "what's on the price list", "type my shopping list"])
def test_the_rest_is_left_to_claude(lists, words):
    assert lists.said(words) is None and lists.all == {}


def test_types_it_on_one_line(lists):
    assert lists.steps("type my shopping list") is None
    lists.said("add milk and eggs to my shopping list")
    assert lists.steps("Type my shopping list here.") == [{"do": "type", "text": "milk, eggs"}]


def test_a_damaged_file_does_no_harm(tmp_path):
    (tmp_path / "l.json").write_text("[1]")
    assert Lists(tmp_path / "l.json").all == {}


def test_in_a_session_it_can_be_taken_back(lists, s):
    asked = []
    s.brain = type("Brain", (), {"ask": lambda _, text: asked.append(text), "interrupt": lambda _: None})()
    s.lists = lists
    s.submit("add milk to my shopping list")
    s.submit("clear my shopping list")
    s.submit("undo that")
    assert lists.all == {"shopping": ["milk"]} and not asked
    s.submit("order what is on it")
    assert until(lambda: asked) and "Added to your shopping list: milk" in asked[0]
