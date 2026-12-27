import pytest

from cky.taught import Taught


@pytest.fixture
def t(tmp_path):
    return Taught(tmp_path / "taught.json")


@pytest.mark.parametrize("words, said, means", [
    ("When I say good morning, open Slack and open Chrome.", "Good morning!", "open Slack and open Chrome."),
    ("Hey Cky, whenever I say \"lights out\" lock the screen", "lights out", "lock the screen"),
    ("when I say work mode open Outlook then open Teams", "Hey Sky, work mode.", "open Outlook then open Teams"),
    ("If I say standup, it means go to meet.google.com/abc", "standup", "go to meet.google.com/abc"),
    ("When I say sign off, type Best, Sam", "sign off", "type Best, Sam")])
def test_phrases(t, words, said, means):
    assert t.said(words).startswith("Learned")
    assert t.meaning(said) == means and Taught(t.path).meaning(said) == means


@pytest.mark.parametrize("words", ["when I say stop, keep going", "when I say approve, open Mail", "when I say yes approve, type yes",
                                   "remember that my password is hunter2", "when I say pay, type 4111 1111 1111 1111"])
def test_what_it_will_not_learn(t, words):
    with pytest.raises(ValueError):
        t.said(words)
    assert not t.phrases and not t.notes


@pytest.mark.parametrize("words, note", [
    ("Remember that my manager is Priya", "my manager is Priya"), ("remember my sister is called Mia", "my sister is called Mia"),
    ("In Mail, always sign with Best, Sam", "In Mail, always sign with Best, Sam"),
    ("From now on, answer in French", "From now on answer in French"), ("Always sign emails with Best, Sam", "Always sign emails with Best, Sam")])
def test_notes(t, words, note):
    assert note in t.said(words) and t.for_claude() == f"- {note}"
    t.said(words)
    assert len(t.notes) == 1


@pytest.mark.parametrize("words", ["remember to buy milk", "open Chrome", "forget it", "never mind", "type when I say hello",
                                   "what do you remember about the meeting", "find what can I say at a wedding"])
def test_other_requests_pass_through(t, words):
    from cky.commands import STOP, said_to_us
    assert said_to_us(words) in STOP or t.said(words) is None


def test_listing_and_forgetting(t):
    assert "Nothing yet" in t.said("what have you learned?")
    t.said("when I say good morning, open Slack")
    t.said("remember that my manager is Priya")
    assert "good morning" in t.said("What have you learned?") and "Priya" in t.said("what do you remember")
    assert "Forgot" in t.said("forget good morning") and t.meaning("good morning") is None
    assert "Forgot" in t.said("Forget about my manager") and Taught(t.path).notes == []
    assert "“Stop”" in t.said("Cky, what can you do?")


def test_a_damaged_file_does_not_stop_the_app(tmp_path):
    for text in ("", "{", "[]", '{"phrases": 3, "notes": []}'):
        (tmp_path / "taught.json").write_text(text)
        assert Taught(tmp_path / "taught.json").phrases == {}
