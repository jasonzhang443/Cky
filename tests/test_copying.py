"""Copying what can be seen: addresses, numbers, codes, lines and whole pages."""
import types

import pytest

from cky.copying import Copying, find
from cky.eye import BAR, Item, Scene
from tests.test_speaker import s, until  # noqa: F401, s is a session


def at(y, text, x=300, w=None, kind="text", h=18):
    w = w or 8 * len(text)
    return Item(kind, text, x + w // 2, y, w, h)


class Clip:
    def __init__(self):
        self.text, self.before = "", ""

    def __call__(self, text):
        text = self.before if text is None else text
        if text:
            self.before, self.text = self.text, text
        return bool(text)


@pytest.fixture
def screen():
    scene, clip = Scene(), Clip()

    def show(*items):
        scene.update(texts=list(items), controls=[])
        return Copying(scene, clip)
    return types.SimpleNamespace(show=show, clip=clip, scene=scene)


@pytest.mark.parametrize("kind,line,found", [
    ("email address", "Write to ada.l+news@example.co.uk, or call.", ["ada.l+news@example.co.uk"]),
    ("email address", "ada @ example.com and bob@example.org", ["ada@example.com", "bob@example.org"]),
    ("link", "More at https://example.com/a?b=1.", ["https://example.com/a?b=1"]),
    ("link", "see docs.example.io/start or mail ada@example.com", ["docs.example.io/start"]),
    ("link", "Version 2.10 is out, e.g. today", []),
    ("phone number", "Call +44 20 7946 0958 today", ["+44 20 7946 0958"]),
    ("phone number", "Tel. (555) 010-0199", ["(555) 010-0199"]),
    ("phone number", "On 2026-12-29, 1999-2004, 12/29/2026 for $1,200,000 at 192.168.10.20", []),
    ("code", "Your code is 482913.", ["482913"]),
    ("code", "Use code 482 913 to sign in before 2027", ["482913"]),
    ("code", "Coupon code: SAVE-20-NOW", ["SAVE-20-NOW"]),
    ("code", "G-481920 is your verification code", ["481920"]),
    ("code", "Booking code: K-20931", ["K-20931"]),
    ("code", "Total 48213 for 1200 items", []),
])
def test_what_counts_as_one(kind, line, found):
    assert find(kind, [at(100, line)]) == found


def test_a_code_below_the_words_that_announce_it():
    items = [at(100, "Enter this verification code:"), at(140, "731 204", h=40), at(700, "Order 99812")]
    assert find("code", items) == ["731204"]


@pytest.mark.parametrize("words", ["Copy the email address.", "hey cky, copy the email on this page", "copy that e-mail please"])
def test_the_only_one_is_copied(screen, words):
    c = screen.show(at(100, "Contact: ada@example.com"))
    assert c.said(words) == "Copied “ada@example.com”. Say “paste” to use it."
    assert screen.clip.text == "ada@example.com" and c.changed() and not c.changed()


def test_several_are_listed_and_one_is_picked(screen):
    c = screen.show(at(100, "ada@example.com"), at(140, "bob@example.com"), at(180, "Ada@example.com"))
    assert c.said("copy the email address").startswith("I see 2 email addresses: 1. ada@example.com; 2. bob@example.com.")
    assert not screen.clip.text
    assert "bob@example.com" in c.said("the second one") and screen.clip.text == "bob@example.com"
    assert c.said("the first one") is None
    c.said("copy the first email address")
    assert screen.clip.text == "ada@example.com"
    assert c.said("copy the fifth email address") == "I see only 2 here."


def test_a_line_by_a_word_in_it(screen):
    c = screen.show(at(100, "Subtotal 40.00"), at(140, "Total 48.00"))
    c.said("copy the line that says total")
    assert screen.clip.text == "Total 48.00"


def test_the_text_of_the_page_keeps_its_paragraphs(screen):
    page = [at(100, "Home   Shop   Cart", 40), at(200, "The harbour at night", h=34),
            at(260, "Every evening the boats come back to the har-"), at(284, "bour, and the lamps are lit one by one."),
            at(350, "Later the town grows quiet and the water is still.")]
    c = screen.show(*page)
    c.said("copy the text on this page")
    assert "come back to the harbour, and the lamps are lit one by one.\n\nLater the town" in screen.clip.text and "Cart" not in screen.clip.text
    c.said("copy everything on the screen")
    assert "Cart" in screen.clip.text


@pytest.mark.parametrize("words", ["copy", "copy that", "copy this", "copy the second paragraph into Notes", "copy the email address and paste it in Notes",
                                   "copy the file", "copy everything", "copy the text", "the second one", "copy the email address"])
def test_the_rest_is_left_to_others(screen, words):
    c = screen.show(at(100, "Nothing of the kind here, only a sentence or two of plain text"))
    if words != "copy the text":
        assert c.said(words) is None and not screen.clip.text


def test_hidden_words_and_the_taskbar_are_never_copied(screen):
    c = screen.show(at(100, "Verification code: (hidden)"), Item(BAR, "Mail ada@example.com", 50, 1000, 40, 40))
    assert c.said("copy the code") is None and c.said("copy the email address") is None


def test_in_a_session_claude_hears_that_but_not_what(screen, s):
    asked = []
    s.brain = types.SimpleNamespace(ask=asked.append, interrupt=lambda: None)
    s.copying = screen.show(at(100, "Your code is 482913."))
    screen.clip.text = "before"
    s.submit("copy the code")
    assert screen.clip.text == "482913" and not asked
    s.submit("undo that")
    assert screen.clip.text == "before"
    s.submit("write a poem about the sea")
    assert until(lambda: asked) and "copied that from the screen" in asked[0] and "482913" not in asked[0]


def test_the_clipboard_brings_back_what_it_had(qapp=None):
    from PySide6.QtWidgets import QApplication

    from cky.ui import Clipboard
    app = QApplication.instance() or QApplication([])
    real, clip = app.clipboard(), None
    real.setText("mine")
    clip = Clipboard(real)
    assert clip.put("new") and (app.processEvents() or real.text()) == "new"
    assert clip.put(None) and (app.processEvents() or real.text()) == "mine"
