"""Texts kept under a name, and pasted again."""
import json

import pytest

from cky import commands
from cky.quick import Quick
from cky.snippets import Snippets
from tests.test_selection import work  # noqa: F401
from tests.test_speaker import s  # noqa: F401, s is a session


@pytest.fixture
def kept(tmp_path):
    k = Snippets(tmp_path / "snippets.json")
    k._keep({"address": "1 Sample Street\nSpringfield", "work email": "ada@example.com"})
    return k


@pytest.mark.parametrize("words, step", [
    ("Save this as my signature.", {"how": "keep", "name": "signature", "copied": False}), ("Hey Cky, remember the selected text as my bio", {"how": "keep", "name": "bio", "copied": False}),
    ("save what I copied as my address", {"how": "keep", "name": "address", "copied": True}), ("Insert my address", {"how": "insert", "name": "address"}),
    ("type my address here, please", {"how": "insert", "name": "address"}), ("Fill in my work email", {"how": "insert", "name": "work email"})])
def test_understands(kept, words, step):
    assert kept.steps(words) == [{"do": "selected", **step}]


@pytest.mark.parametrize("words", ["type my name", "save this", "save this as budget", "save this as my desktop background", "insert my phone number", "add my address to the list", "remember that my sister is called Mia"])
def test_leaves_the_rest(kept, words):
    assert kept.steps(words) is None and kept.said(words) is None


def test_shows_and_forgets(kept):
    assert kept.said("what's my work email?") == "Your work email: ada@example.com"
    assert "your address, your work email" in kept.said("What have I saved?")
    assert kept.said("forget my address") == "I forgot your address." and kept.said("forget my address") is None
    assert list(json.loads(kept.path.read_text("utf-8"))) == ["work email"] == list(Snippets(kept.path).all)


def test_saves_the_selection_and_pastes_it(kept, work):  # noqa: F811
    clipboard, run = work
    clipboard.setText("mine")
    told, hands, step = run(" Best,\nAda ", "keep", snippets=kept, step={"name": "address", "copied": False})
    assert told == "Changed. “Insert my address” pastes it." and kept.all["address"] == "Best,\nAda" and hands.pressed == ["c"]
    told, hands, _ = run("", "insert", snippets=kept, step={"name": "address"})
    assert told == "Done." and hands.selected == "Best,\nAda" and hands.pressed == ["v"] and clipboard.text() == "mine"
    (back,) = commands.backwards([step])
    told, hands, _ = run("", back["how"], snippets=kept, step=back)
    assert not hands.pressed and kept.all["address"] == "1 Sample Street\nSpringfield"
    assert run("", "keep", snippets=kept, step={"name": "motto", "copied": True})[0].startswith("Saved") and kept.all["motto"] == "mine"


@pytest.mark.parametrize("name, text", [("password", "hunter2"), ("card", "4111 1111 1111 1111"), ("note", "my password is hunter2")])
def test_keeps_no_secrets(kept, name, text):
    with pytest.raises(ValueError, match="passwords"):
        kept.keep({"name": name}, text)


def test_the_whole_way(kept, s, work):  # noqa: F811
    """From the words to the step, before the taught phrases and lists get to see them."""
    ran = []
    s.quick, s.snippets = Quick(), kept
    s._run_local = lambda text, steps, *_: ran.append(steps)
    s.submit("insert my address")
    s._local = 0
    s.submit("scroll down and then insert my address")
    s._local = 0
    s.submit("remember this as my bio")
    from tests.test_speaker import until
    until(lambda: len(ran) == 3)
    assert ran[0] == [{"do": "selected", "how": "insert", "name": "address"}] == ran[1][-1:]
    assert ran[2] == [{"do": "selected", "how": "keep", "name": "bio", "copied": False}]
