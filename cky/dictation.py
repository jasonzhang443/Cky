"""Dictation: types what the person says, phrase by phrase, wherever they are working.

It never presses Enter, because that would send a message in many apps. A new line is Shift+Enter.
"""
import queue
import re
import threading
import time

from .commands import CALLED, FILLER, STOP, plain, said_to_us
from .hands import Stopped

START = re.compile(r"(?:(?:start|begin|switch to|turn on) (?:the )?(?:dictating|dictation(?: mode)?|dictated|typing)|dictation(?: mode)?(?: on)?|"
                   r"take (?:a |some )?dictation|dictate|(?:type|write|take)(?: down)? (?:what|everything) i (?:say|am saying|m saying|im saying))")
END = re.compile(r"(?:(?:stop|end|finish|quit|exit|turn off) (?:the )?(?:dictat\w+(?: mode)?|typing(?: what i say)?)|(?:im |i am )?done dictating|"
                 r"dictation (?:off|over))")
TAIL = re.compile(r"[\s,.;]*\b(?:stop|end|finish) (?:the )?dictat(?:ing|ion)[\s.!]*$", re.I)
LINES = {"new line": 1, "newline": 1, "next line": 1, "new paragraph": 2, "next paragraph": 2}
SCRATCH = {"scratch that", "delete that", "erase that", "strike that", "undo that", "remove that", "scrap that", "scratched that", "scratch not"}
HOW = "Dictating. Say “new line”, “scratch that” or “stop dictating”."
NO_SPACES = re.compile(r"[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]$")  # Chinese and Japanese are written without them


def asks_to_start(text: str) -> bool:
    return bool(START.fullmatch(plain(FILLER.sub("", CALLED.sub("", text.strip())))))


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
            steps, typed = [{"do": "key", "keys": "shift+enter", "times": LINES[said]}], "\n" * LINES[said]
        elif said in SCRATCH:
            if getattr(hands.pointer, "person_at", 0) > self._typed_at:
                self.touched()
            if not self._typed:
                return session.ui.status("I can't tell what to delete, because you typed or clicked since. " + HOW
                                         if self._text else HOW)
            last = self._typed.pop()
            self._text = self._text[:len(self._text) - len(last)]
            steps = [{"do": "key", "keys": "backspace", "times": min(50, len(last) - n)} for n in range(0, len(last), 50)]
            typed = ""
        else:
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
