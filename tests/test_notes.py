"""Notes by voice: what is understood, what is left to others, and that nothing gets lost."""
from datetime import datetime
from types import SimpleNamespace

import pytest

from cky import commands, selection
from cky.notes import Notes
from tests.test_speaker import s, until  # noqa: F401, s is a session


class Clock:
    at = datetime(2027, 3, 3, 14, 5)  # a Wednesday

    def __call__(self):
        return self.at


@pytest.fixture
def notes(tmp_path):
    return Notes(tmp_path / "notes.json", Clock())


@pytest.mark.parametrize("said, kept", [
    ("Hey Cky, take a note: the spare key is with Ada.", "The spare key is with Ada"),
    ("Take a note, buy stamps", "Buy stamps"),
    ("Take a note buy stamps", "Buy stamps"),
    ("Make a note that the meeting moved to Friday", "The meeting moved to Friday"),
    ("make a note to call Bo", "Call Bo"),
    ("note to self: water the plants", "Water the plants"),
    ("Note to self water the plants", "Water the plants"),
    ("add another note saying the code review is late", "The code review is late"),
    ("Jot down: 4 metres of rope", "4 metres of rope"),
    ("new note: ideas for the garden", "Ideas for the garden"),
    ("Write a note to self: call Ada", "Call Ada")])
def test_takes_a_note(notes, said, kept):
    assert notes.said(said) == f"Noted: {kept}" and notes.changed()
    assert Notes(notes.path).all == [{"at": "2027-03-03T14:05", "text": kept}]


@pytest.mark.parametrize("said", [
    "write a note to Ada", "take a note in Word", "write a thank-you note in Notes", "leave a note for Bo", "add a note to the calendar event",
    "write a note about climate change", "open Notes", "open my notes", "take a note of this", "jot down this", "note that I like short answers",
    "make a note to my boss", "find my note about the key", "delete my last note", "delete all my notes", "make a notebook", "what did I note about rent",
    "remind me to take a note", "write down the address"])
def test_leaves_the_rest_to_others(notes, said):
    assert notes.said(said) is None and not notes.all


def test_reads_and_finds_them(notes):
    assert notes.said("read my notes").startswith("You have no notes here yet")
    notes.now.at = datetime(2027, 2, 20, 9, 0)
    notes.said("take a note: the spare key is with Ada")
    notes.now.at = datetime(2027, 3, 2, 0, 30)
    notes.said("take a note: rent goes up in May")
    notes.now.at = datetime(2027, 3, 3, 14, 5)
    notes.said("take a note: two keys for the shed")
    assert notes.said("Read my notes") == ("Today at 2:05 PM: Two keys for the shed\nYesterday at 12:30 AM: Rent goes up in May\n"
                                           "20 February at 9:00 AM: The spare key is with Ada")
    assert notes.said("what did I note yesterday?") == "Yesterday at 12:30 AM: Rent goes up in May"
    assert notes.said("what's my last note") == "Today at 2:05 PM: Two keys for the shed"
    assert notes.said("find my note about the spare key") == "20 February at 9:00 AM: The spare key is with Ada"
    assert notes.said("what did I note about rents?") == "Yesterday at 12:30 AM: Rent goes up in May" and not notes.changed()
    assert notes.said("find my note about cheese") == "I have no note about “cheese”."
    assert notes.steps("type my note about rent") == [{"do": "type", "text": "Rent goes up in May"}]
    assert notes.steps("insert my last note here") == [{"do": "type", "text": "Two keys for the shed"}]
    assert notes.steps("type my address") is None


def test_deletes_only_what_is_meant(notes):
    for text in ("the spare key is with Ada", "two keys for the shed", "rent goes up"):
        notes.said("take a note: " + text)
    assert notes.said("delete my note about key").startswith("Which one?") and len(notes.all) == 3
    assert notes.said("delete my last note") == "Deleted: Rent goes up" and len(notes.all) == 2
    assert notes.undo() and len(notes.all) == 3
    assert "undo that" in notes.said("delete all my notes") and not Notes(notes.path).all
    notes.undo()
    assert len(Notes(notes.path).all) == 3


def test_tells_only_the_newest(notes):
    for n in range(8):
        notes.said(f"take a note: idea number {n}")
    told = notes.said("read my notes")
    assert "number 7" in told and "number 2" not in told and "There are 3 more." in told


def test_keeps_no_secrets(notes):
    with pytest.raises(ValueError):
        notes.said("take a note: my password is lighthouse")
    assert not notes.all


def test_a_damaged_file_is_set_aside(notes):
    notes.path.write_text("[{", "utf-8")
    again = Notes(notes.path)
    again.said("take a note: hello there")
    assert notes.path.with_suffix(".damaged").read_text("utf-8") == "[{" and len(again.all) == 1


@pytest.mark.parametrize("said", ["make a note of this", "note this down", "save this as a note"])
def test_a_note_of_the_selection(said, notes):
    step, = selection.steps(said)
    assert step == {"do": "selected", "how": "note"}
    clipboard = SimpleNamespace(take=dict, text=lambda: "Rent goes up", back=lambda kept: None)
    chosen = selection.Selection(clipboard, SimpleNamespace(press=lambda *a: None, wait=lambda s: None))
    chosen.notes = notes
    assert chosen.carry_out(step, None) == "Noted: Rent goes up"
    back, = commands.backwards([step])
    assert chosen.carry_out(back, None) and not notes.all


def test_in_the_app(s, notes):  # noqa: F811
    s.notes = notes
    assert s.learn("take a note: call Ada") and notes.all
    s.submit("undo that")
    assert not notes.all
