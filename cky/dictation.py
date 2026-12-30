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
from .inserts import inline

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
NUMBERS = {w: n for n, w in enumerate("one two three four five six seven eight nine ten".split(), 1)}
# Corrections. They only count as such if the words were dictated a moment ago; otherwise they are typed like anything else.
CHANGE = re.compile(r"(?:change|replace|correct) (?:the words? )?[\"“]?(?P<a>.+?)[\"”]? (?:to|with|by|into) [\"“]?(?P<b>.+?)[\"”]?[.!?]*", re.I)
SHAPE = re.compile(r"(?P<how>capitalize|capitalise|uppercase|all caps|lowercase|put|delete|remove|erase) (?:the words? )?[\"“]?(?P<a>.+?)[\"”]?(?P<quotes> in quotes| in quotation marks)?[.!?]*", re.I)
LAST = re.compile(r"(?:delete|erase|remove) the last (?:(?P<n>\w+) )?words?")
FAR = 400  # letters that are typed again at most to correct something before them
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
                self.touched()  # it may have been stopped halfway, so what is there is no longer known
            except ValueError as e:
                self.session.ui.failed(str(e))
        self.session.dictated(self._text)

    def _corrected(self, text: str) -> tuple[int, str] | None:
        """Which phrase a correction is about, and how it should read. None if this is no correction."""
        text = FILLER.sub("", CALLED.sub("", text.strip()))
        if (m := LAST.fullmatch(plain(text))) and self._typed:
            count = NUMBERS.get(m["n"] or "one") or (int(m["n"]) if m["n"].isdigit() else 0)
            if not count:
                return None
            while len(self._typed) > 1 and len(self._typed[-1].split()) < count:
                self._typed[-2:] = ["".join(self._typed[-2:])]  # the words were said in more than one phrase
            words = list(re.finditer(r"\s*\S+", self._typed[-1]))
            return len(self._typed) - 1, self._typed[-1][:words[-min(count, len(words))].start()] if words else ""
        if m := CHANGE.fullmatch(text):
            def to(old):
                return m["b"][:1].upper() + m["b"][1:] if old[:1].isupper() and m["a"][:1].islower() else m["b"]
        elif (m := SHAPE.fullmatch(text)) and (m["how"].lower() == "put") == bool(m["quotes"]):
            how = m["how"].lower()

            def to(old):
                return (f"“{old}”" if how == "put" else old[:1].upper() + old[1:] if how.startswith("capital") else
                        old.lower() if how == "lowercase" else old.upper() if how in ("uppercase", "all caps") else "")
        else:
            return None
        if m["a"].lower() in ("that", "it", "this"):
            if not self._typed or m.re is CHANGE:
                return None
            last = self._typed[-1]
            bare = last.strip()
            return len(self._typed) - 1, last.replace(bare, to(bare), 1) if bare else last
        gone = m.re is SHAPE and not to("x")
        wanted = re.compile((r"\s*" if gone else "") + rf"(?<!\w){re.escape(m['a'])}(?!\w)", re.I)
        for n in reversed(range(len(self._typed))):
            if found := list(wanted.finditer(self._typed[n])):
                at = found[-1]
                return n, self._typed[n][:at.start()] + to(at[0]) + self._typed[n][at.end():]
        return None

    def _correct(self, n: int, new: str) -> list[dict] | None:
        """The steps that turn phrase n into this: back to the first difference, and from there on again. None if it is too far."""
        old, rest = self._typed[n], "".join(self._typed[n + 1:])
        if old == new:
            return []
        same = 0
        while same < min(len(old), len(new)) and old[same] == new[same]:
            same += 1
        same = max(old.rfind(" ", 0, same + 1), 0)  # from a whole word on, so that no letter is cut in two
        gone, again = old[same:] + rest, new[same:] + rest
        if len(gone) > FAR:
            return None
        count = letters(gone)
        self._text = self._text[:len(self._text) - len(gone)] + again
        self._typed[n:n + 1] = [new] if new else []
        lines = [{"do": "key", "keys": LINE_KEYS, "times": len(part)} if part[0] == "\n" else {"do": "type", "text": part}
                 for part in re.findall(r"\n+|[^\n]+", again)]
        return [*({"do": "key", "keys": "backspace", "times": min(50, count - k)} for k in range(0, count, 50)), *lines]

    def _phrase(self, text: str, asked: int):
        session, said = self.session, plain(text)
        hands = session.runner.hands
        if not session.runner.begin(asked):
            return
        if self._typed and getattr(hands.pointer, "person_at", 0) > self._typed_at:
            self.touched()
        if said not in SCRATCH and (fix := self._corrected(text)):
            if (steps := self._correct(*fix)) is None:
                return session.ui.status("That is too far back for me to correct. " + HOW)
            typed = ""
        elif said in LINES:
            if not takes_lines():
                return session.ui.status("This box has no room for a new line, and pressing Enter could send it. " + HOW)
            steps, typed = [{"do": "key", "keys": LINE_KEYS, "times": LINES[said]}], "\n" * LINES[said]
        elif said in SCRATCH:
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
            typed = (" " if space else "") + inline(text.strip())
            steps = [{"do": "type", "text": typed}]
        session.ui.said(text.strip())
        session.runner.run(steps, from_user=True, asked=asked)
        if typed:
            self._typed.append(typed)
            self._text += typed
        self._typed_at = time.monotonic()
        if self.on:
            session.ui.status(HOW)
