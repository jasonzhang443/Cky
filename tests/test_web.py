"""Websites by name: what opens, and what is left to Claude."""
import phrases
import pytest

G, MAPS = "https://www.google.com/", "https://www.google.com/maps/"


@pytest.mark.parametrize("words, url", [
    ("Open YouTube.", "https://www.youtube.com"), ("Hey Cky, go to Google Mail", "https://mail.google.com"), ("open up Google Maps", "https://www.google.com/maps"),
    ("take me to the Wikipedia website", None), ("open Wikipedia", "https://www.wikipedia.org"),
    ("Search Amazon for noise cancelling headphones", "https://www.amazon.com/s?k=noise+cancelling+headphones"),
    ("look up Ada Lovelace on Wikipedia", "https://en.wikipedia.org/w/index.php?search=Ada+Lovelace"),
    ("Play lofi beats on YouTube", "https://www.youtube.com/results?search_query=lofi+beats"),
    ("search Google Mail for lunch with Ana", "https://mail.google.com/mail/u/0/#search/lunch%20with%20Ana"),
    ("search for C++ & Rust on GitHub", "https://github.com/search?q=C%2B%2B+%26+Rust"),
    ("Open YouTube and search for lofi beats", "https://www.youtube.com/results?search_query=lofi+beats"),
    ("Directions to the airport", MAPS + "dir/?api=1&destination=the+airport"),
    ("give me walking directions from Central Park to Times Square", MAPS + "dir/?api=1&origin=Central+Park&destination=Times+Square&travelmode=walking"),
    ("get directions to Boston by train", MAPS + "dir/?api=1&destination=Boston&travelmode=transit"),
    ("directions from here to Boston", MAPS + "dir/?api=1&destination=Boston"),
    ("Find coffee near me", MAPS + "search/?api=1&query=coffee+near+me"), ("show me Lisbon on the map", MAPS + "search/?api=1&query=Lisbon"),
    ("Create a new Google Doc", "https://docs.new"), ("new google sheet", "https://sheets.new")])
def test_opens(words, url):
    assert phrases.run(words) == (url and [{"do": "open", "target": url}])


@pytest.mark.parametrize("words", [
    "search Amazon for it", "find my order on Amazon", "look up this word on Wikipedia", "play the video on YouTube", "find the bill on Google Mail",
    "directions to his office", "search Instagram for cats", "open the YouTube tab", "open YouTube and play the first video", "show me the price on Amazon",
    "search for shoes on that site", "find the notes in Notion", "directions", "follow the directions to install it"])
def test_leaves_the_rest_to_claude(words):
    assert phrases.run(words) is None


def test_an_installed_app_comes_first():
    assert phrases.run("open Spotify") == [{"do": "open", "target": "Spotify"}]
    assert phrases.run("play jazz on Spotify") is None and phrases.run("play jazz on SoundCloud")


def test_more_in_one_sentence():
    assert phrases.run("open YouTube and scroll down") == [{"do": "open", "target": "https://www.youtube.com"}, {"do": "settle"},
                                                           {"do": "scroll", "direction": "down", "amount": 6}]
