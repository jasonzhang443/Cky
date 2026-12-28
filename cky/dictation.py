"""Dictation: types what the person says, phrase by phrase, wherever they are working.

It never presses Enter alone, because that would send a message in many apps. A new line is Shift+Enter, on a Mac with
Option. Where that is known to send too, nothing is pressed.
"""
import queue
import re
import sys
import threading
import time
import unicodedata

from PySide6.QtCore import QTextBoundaryFinder

from .commands import CALLED, FILLER, STOP, plain, said_to_us
from .hands import Stopped

START = re.compile(r"(?:(?:start|begin|switch to|turn on) (?:the )?(?:dictating|dictation(?: mode)?|dictated|typing)|dictation(?: mode)?(?: on)?|"
                   r"take (?:a |some )?dictation|dictate|(?:type|write|take)(?: down)? (?:what|everything) i (?:say|am saying|m saying|im saying))")
END = re.compile(r"(?:(?:stop|end|finish|quit|exit|turn off) (?:the )?(?:dictat\w+(?: mode)?|typing(?: what i say)?)|(?:im |i am )?done dictating|"
                 r"dictation (?:off|over))")
TAIL = re.compile(r"[\s,.;]*\b(?:stop|end|finish) (?:the )?dictat(?:ing|ion)[\s.!]*$", re.I)
LINES = {"new line": 1, "newline": 1, "next line": 1, "new paragraph": 2, "next paragraph": 2}
# A Mac's own text boxes take Shift+Return for Return, which sends in Messages and the like. With Option they add a line,
# and web pages that look for Shift still find it.
LINE_KEYS = "shift+alt+enter" if sys.platform == "darwin" else "shift+enter"
SCRATCH = {"scratch that", "delete that", "erase that", "strike that", "undo that", "remove that", "scrap that", "scratched that", "scratch not"}
HOW = "Dictating. Say “new line”, “scratch that” or “stop dictating”."
NO_SPACES = re.compile(r"[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]$")  # Chinese and Japanese are written without them


def asks_to_start(text: str) -> bool:
    return bool(START.fullmatch(plain(FILLER.sub("", CALLED.sub("", text.strip())))))


FLAG = re.compile("[\U0001f1e6-\U0001f1ff]{2}")  # Qt counts one right after another emoji as two letters


def letters(text: str) -> int:
    """How many backspaces delete this. One takes a whole emoji, however many characters that is made of. It takes
    only one sign from a letter that is written with several, as in Hindi, Thai or Arabic with vowel signs."""
    text = FLAG.sub("x", text)
    finder, count, at = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Grapheme, text), 0, 0
    inside = text.encode("utf-16-le")  # Qt counts in these
    while (end := finder.toNextBoundary()) != -1:
        one, at = inside[at * 2:end * 2].decode("utf-16-le"), end
        signs = any(unicodedata.category(c)[0] == "M" and c not in "\ufe0e\ufe0f\u20e3" for c in one)
        count += len(one) if signs else 1
    return count


def takes_lines() -> bool:
    if sys.platform == "win32":
        from .windows_apps import takes_lines as asked
    elif sys.platform == "darwin":
        from .mac_tree import takes_lines as asked
    else:
        return True
    return asked()


class Dictation:
    def __init__(self, session):
        self.session, self.on = session, True
        self._typed, self._typed_at = [], 0.0  # what each phrase typed, for "scratch that"
        self._text = ""  # all of it, for what Claude is told and for hearing the next phrase in its context
        self._todo = queue.Queue()
        threading.Thread(target=self._work, daemon=True).start()

    @property
    def before(self) -> str:
        """The latest words, which help to hear the next ones right."""
        return self._text[-200:].split(" ", 1)[-1] if len(self._text) > 200 else self._text

    def heard(self, text: str):
        """One phrase. It is typed in turn, so the order stays right however fast someone speaks."""
        said = plain(FILLER.sub("", CALLED.sub("", text.strip())))
        if said_to_us(text) in STOP:
            return self.session.stop("Stopped. No longer dictating.")
        if END.fullmatch(said):
            return self.session.end_dictation()
        rest = TAIL.sub("", text)
        self._todo.put((rest, self.session.runner.hands.stops))
        if rest != text:
            self.session.end_dictation()

    def touched(self):
        """The person typed or clicked, so the last phrase may no longer be right before the cursor."""
        self._typed.clear()

    def close(self):
        """Ends it once everything said so far has been typed."""
        if self.on:
            self.on = False
            self._todo.put(None)

    def _work(self):
        while (got := self._todo.get()) is not None:
            text, asked = got
            try:
                with self.session.acting():
                    self._phrase(text, asked)
            except Stopped:
                pass
            except ValueError as e:
                self.session.ui.failed(str(e))
        self.session.dictated(self._text)

    def _phrase(self, text: str, asked: int):
        session, said = self.session, plain(text)
        hands = session.runner.hands
        if not session.runner.begin(asked):
            return
        if said in LINES:
            if not takes_lines():
                return session.ui.status("This box has no room for a new line, and pressing Enter could send it. " + HOW)
            steps, typed = [{"do": "key", "keys": LINE_KEYS, "times": LINES[said]}], "\n" * LINES[said]
        elif said in SCRATCH:
            if getattr(hands.pointer, "person_at", 0) > self._typed_at:
                self.touched()
            if not self._typed:
                return session.ui.status("I can't tell what to delete, because you typed or clicked since. " + HOW
                                         if self._text else HOW)
            last = self._typed.pop()
            count = letters(last)
            self._text = self._text[:len(self._text) - len(last)]
            steps = [{"do": "key", "keys": "backspace", "times": min(50, count - n)} for n in range(0, count, 50)]
            typed = ""
        else:
            text = unicodedata.normalize("NFC", text)  # é as one letter, because one backspace deletes all of it
            space = self._text and not self._text.endswith("\n") and not NO_SPACES.search(self._text)
            typed = (" " if space else "") + text.strip()
            steps = [{"do": "type", "text": typed}]
        session.ui.said(text.strip())
        session.runner.run(steps, from_user=True, asked=asked)
        if typed:
            self._typed.append(typed)
            self._text += typed
        self._typed_at = time.monotonic()
        if self.on:
            session.ui.status(HOW)
