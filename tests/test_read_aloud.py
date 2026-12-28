"""Reading the screen out loud: what is read, in which order, and how it stops and goes on."""
import threading
import time

import pytest

from cky.eye import Item, Scene
from cky.numbers import Numbers
from cky.reading import Reading, column, lines, pieces
from cky.speaker import Speaker
from tests.test_speaker import Talker, s, until  # noqa: F401, s is a session


def text(words, left, top, h=18, kind="text"):
    w = len(words) * h * 0.5
    return Item(kind, words, int(left + w / 2), int(top + h / 2), int(w), h)


ARTICLE = ["Bees dance to tell each other where", "the flowers are. The angle shows the", "direction, and the length shows how", "far away they are from the hive."]
SECOND = ["Other bees follow the dancer closely", "and then fly out on their own."]


def page():
    items = [text(w, 20 + 90 * n, 10) for n, w in enumerate(("Home", "About", "Contact"))]        # a menu on top
    items += [text(w, 20, 120 + 30 * n) for n, w in enumerate(("Animals", "Plants", "Weather", "Stars"))]  # and one at the side
    items += [text("How bees talk", 300, 60, 36)]
    items += [text(w, 300, 120 + 26 * n) for n, w in enumerate(ARTICLE)]
    items += [text("where", 300 + 270, 121, kind="link")]                                          # a link within the first line
    items += [text(w, 300, 250 + 26 * n) for n, w in enumerate(SECOND)]
    items += [text(w, 900, 120 + 26 * n) for n, w in enumerate(("Buy our new honey today", "It is on sale this week"))]
    return items


@pytest.fixture
def reading():
    scene, talker = Scene(), Talker(0.01)
    scene.update(texts=page())
    speaker = Speaker(talker)
    speaker.ECHO_S = speaker.PAUSE_S = 0.02
    return Reading(scene, speaker), talker, scene


def all_said(r, talker):
    assert until(lambda: r._at == len(r._pieces) and not r.speaker.speaking)
    return " ".join(talker.began)


def test_reads_the_article_and_leaves_the_menus_out(reading):
    r, talker, _ = reading
    assert r.said("Hey Cky, read this to me.").startswith("Reading")
    assert all_said(r, talker) == "How bees talk. " + " ".join(ARTICLE + SECOND)


def test_reads_the_column_under_the_pointer(reading):
    r, talker, _ = reading
    r.pointer = lambda: (980, 140)
    r.said("read it out loud")
    assert all_said(r, talker) == "Buy our new honey today It is on sale this week"


@pytest.mark.parametrize("words", ["read this page", "Please read the article aloud", "read me this email", "read what's on my screen", "read the text to me"])
def test_ways_to_ask(reading, words):
    assert reading[0].said(words).startswith("Reading")


@pytest.mark.parametrize("words", ["read this and tell me what it means", "read my new messages from Ada", "read 12", "keep reading", "stop reading",
                                   "reply to this", "mark this as read", "read the file on my desktop"])
def test_leaves_the_rest_to_claude(reading, words):
    assert reading[0].said(words) is None and not reading[1].began


def test_reads_from_some_words_on(reading):
    r, talker, _ = reading
    r.said("Read from other bees follow")
    assert all_said(r, talker) == " ".join(SECOND)
    assert r.said("read from the penguins") == "I can't find “the penguins” on the screen."


def test_reads_from_a_number_on(reading):
    r, talker, scene = reading
    r.numbers = Numbers(scene, lambda shapes: None)
    r.numbers.said("show numbers on everything")
    at = next(i.id for i in scene.items if i.text == SECOND[0])
    n = next(n for n, item in r.numbers.shown.items() if item == at)
    assert r.said("read 200 to me") == "There's no number 200 on the screen now."
    r.said(f"read {n} to me")
    assert all_said(r, talker) == " ".join(SECOND) and not r.numbers.shown


def test_goes_on_where_it_was_stopped(reading):
    r, talker, _ = reading
    talker.seconds = 5
    r.said("read this")
    assert until(lambda: len(talker.began) == 1)
    r.speaker.hush()
    assert until(lambda: talker.ended == [(talker.began[0], False)])
    assert r.said("stop reading").startswith("I stopped")
    talker.seconds, talker.began = 0.01, []
    r.said("keep reading")
    assert all_said(r, talker) == "How bees talk. " + " ".join(ARTICLE + SECOND)


def test_after_scrolling_it_starts_with_what_is_new(reading):
    r, talker, scene = reading
    r.said("read this")
    all_said(r, talker)
    assert r.said("keep reading").startswith("That was all")
    talker.began = []
    new = ["The dance was described long ago by a", "scientist who watched them for years."]
    scene.update(texts=[text(w, 300, 60 + 26 * n) for n, w in enumerate(SECOND)] + [text(w, 300, 140 + 26 * n) for n, w in enumerate(new)])
    r.said("keep reading")
    assert all_said(r, talker) == " ".join(new)


def test_a_password_is_never_said(reading):
    r, talker, scene = reading
    scene.update(texts=page() + [text("The password: hunter2x is what you need", 300, 310)])
    r.said("read this")
    assert "hunter2x" not in all_said(r, talker)


def test_there_is_a_pause_in_which_stop_can_be_heard():
    talker = Talker(0.1)
    s = Speaker(talker)
    s.ECHO_S, s.PAUSE_S = 0.05, 0.3
    s.read(["one", "two", "three"])
    assert until(lambda: len(talker.ended) == 1)
    assert until(lambda: not s.speaking, 0.2) and talker.began == ["one"]  # the microphone listens now
    s.hearing = lambda: True   # someone starts to talk, so it waits
    time.sleep(0.5)
    assert talker.began == ["one"]
    s.hush()
    s.hearing = lambda: False
    time.sleep(0.4)
    assert talker.began == ["one"]


def test_words_cut_at_the_end_of_a_line_and_long_sentences():
    found = lines([text("This is a hyphen-", 0, 0), text("ated word in a line of text", 0, 26)])
    assert pieces(found) == ["This is a hyphenated word in a line of text"]
    long = lines([text("word " * 30 + "end", 0, 26 * n) for n in range(6)])
    assert all(len(p) <= 300 for p in pieces(long)) and " ".join(pieces(long)).count("end") == 6


def test_nothing_to_read():
    r = Reading(Scene(), Speaker(Talker()))
    assert r.said("read this") == "I can't find any text to read here."
    assert column([text("OK", 0, 0), text("Cancel", 90, 0)]) == []


def test_a_menu_in_one_row_and_a_box_at_the_side_are_left_out():
    menu = text("Guides Reference Tools About Blog Search", 300, 8)
    side = [text("Family: honey bees of all kinds", 660, 172, 14)]
    found = [l.text for l in column([menu, *page()[7:], *side])]
    assert found == ["How bees talk", *ARTICLE, *SECOND]


def test_references_are_not_said():
    assert pieces(lines([text("Bees dance.[2][3] They also sing.[14]", 0, 0)])) == ["Bees dance. They also sing."]


def test_a_session_reads_and_every_way_to_stop_ends_it(reading, s):
    r, talker, _ = reading
    asked = []
    s.brain = type("Brain", (), {"ask": lambda _, text: asked.append(text), "interrupt": lambda _: None})()
    talker.seconds = 5
    r.speaker.ECHO_S = 0.02
    s.reading, s.speaker = r, r.speaker
    for end in (lambda: s.submit("stop"), lambda: s.stop("Stopped."), lambda: s.submit("stop reading"), lambda: s.busy(True)):
        s.is_busy = False
        talker.began, talker.ended = [], []
        s.submit("read this to me")
        assert until(lambda: talker.began)
        end()
        assert until(lambda: talker.ended) and not talker.ended[0][1]
        time.sleep(0.1)
        assert len(talker.began) == 1 and not asked
    assert s.is_busy
    s.submit("read this to me")  # while Claude works, the microphone has to hear "stop", so nothing is read
    time.sleep(0.1)
    assert len(talker.began) == 1 and asked
