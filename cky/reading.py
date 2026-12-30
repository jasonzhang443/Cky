"""Reads what is on the screen out loud: "read this to me", "read 12 to me", "read from Getting started", "keep reading".

It works without Claude, from the text that the watcher has read anyway. Menus and side columns are left out: it reads the
column with the most sentences, or the one that the mouse pointer rests on.
"""
import re
import statistics
from difflib import SequenceMatcher

from .commands import CALLED, FILLER, plain
from .eye import HIDDEN, Item, norm
from .numbers import number

_ALOUD = r"(?: to me| aloud| out loud| for me)"
WHAT = (r"(?:this|it|that|(?:the|this|that|my) (?:whole )?(?:page|screen|text|article|story|e?mail|message|document|post|chapter|paragraph)"
        r"|what it says|what(?:s| is) (?:on (?:the|my) screen|here))")
READ = re.compile(rf"read (?:me )?{WHAT}{_ALOUD}?")
READ_NUMBER = re.compile(rf"read (?:me )?(?:number )?(?P<n>[\w -]+?){_ALOUD}?")
READ_FROM = re.compile(rf"(?:start reading|read)(?: to me| aloud| out loud)? (?:from|starting (?:at|from|with)) (?P<words>.+?){_ALOUD}?")
ON = re.compile(rf"(?:keep|continue|go on) reading{_ALOUD}?|read on|read (?:the rest|more){_ALOUD}?")
ENOUGH = re.compile(r"(?:stop|quit|end|no more) reading(?: this| that| it)?")
BESIDE = {"text", "link", "document"}   # a link within a sentence is part of it
PIECE = 300                              # characters said in one go, after which "stop" can be heard


class Line:
    def __init__(self, item: Item):
        self.ids, self.text, self.parts = {item.id}, item.text.strip(), 1
        self.left, self.right = item.x - item.w / 2, item.x + item.w / 2
        self.top, self.bottom = item.y - item.h / 2, item.y + item.h / 2

    h = property(lambda self: self.bottom - self.top)
    words = property(lambda self: len(re.findall(r"[^\W\d_]{2,}|[\u3040-\u9fff]{2}", self.text)))

    @property
    def prose(self) -> int:
        """Its words, if they look like part of a sentence. A row of short pieces is a menu."""
        return self.words if self.words >= 4 and (self.parts < 3 or self.words > 2.5 * self.parts) else 0

    def join(self, other: "Line"):
        self.parts += other.parts
        self.ids |= other.ids
        self.text += " " + other.text
        self.right = max(self.right, other.right)
        self.top, self.bottom = min(self.top, other.top), max(self.bottom, other.bottom)


def lines(items: list[Item]) -> list[Line]:
    """The screen's lines of text. Pieces of one line that only a normal gap parts belong together."""
    found = sorted((Line(i) for i in items if i.kind in BESIDE and i.text.strip() and i.h <= 80), key=lambda l: l.left - l.right)
    kept = []
    for l in found:  # the widest first, so that a link inside a line is not said twice
        x, y = (l.left + l.right) / 2, (l.top + l.bottom) / 2
        if not any(k.left <= x <= k.right and k.top <= y <= k.bottom for k in kept):
            kept.append(l)
    out = []
    for l in sorted(kept, key=lambda l: l.left):
        before = next((k for k in out if min(k.bottom, l.bottom) - max(k.top, l.top) > 0.6 * min(k.h, l.h)
                       and -4 <= l.left - k.right < 0.7 * max(k.h, l.h)), None)
        if before:
            before.join(l)
        else:
            out.append(l)
    return sorted((l for l in out if HIDDEN not in l.text), key=lambda l: (l.top, l.left))


def blocks(found: list[Line]) -> list[list[Line]]:
    """Lines right below each other, starting about where the one above does: paragraphs, and the headings on them."""
    out = []
    for l in found:
        fits = [b for b in out if -0.5 * l.h < l.top - b[-1].bottom < 1.7 * max(l.h, b[-1].h)
                and min(b[-1].right, l.right) - max(b[-1].left, l.left) > 0.5 * min(b[-1].right - b[-1].left, l.right - l.left)
                and abs(b[-1].left - l.left) < 3 * max(l.h, b[-1].h)]
        if fits:
            min(fits, key=lambda b: abs(b[-1].left - l.left)).append(l)
        else:
            out.append([l])
    return out


def _prose(block: list[Line]) -> int:
    return sum(l.prose for l in block)


def column(items: list[Item], at=None, start: int | None = None) -> list[Line]:
    """What there is to read, in order. at: where the pointer rests. start: the item to begin with, wherever it is."""
    found = lines(items)
    every = blocks(found)
    if start is not None:
        seed = next((b for b in every if any(start in l.ids for l in b)), None)
    else:
        under = [b for b in every if at and min(l.left for l in b) <= at[0] <= max(l.right for l in b)
                 and b[0].top <= at[1] <= b[-1].bottom and _prose(b) >= 8]
        seed = under[0] if under else max(every, key=_prose, default=None)
        if seed and _prose(seed) < 4:
            return []
    if not seed:
        return []
    left, right = min(l.left for l in seed), max(l.right for l in seed)
    size = statistics.median(l.h for l in seed)
    out = list(seed)
    for b in every:
        # The same column: it starts where the seed does, or lies within it with nothing beside it, unlike a box at the side.
        first, last = min(l.left for l in b), max(l.right for l in b)
        beside = any(min(k.bottom, l.bottom) - max(k.top, l.top) > 0.3 * l.h for l in b for k in found if k not in b and k.left < l.left)
        near = abs(first - left) < 2 * size or left - size <= first and last <= right + size and not beside
        heading = b[0].h > 1.2 * size and b[0].words
        if b is not seed and near and (_prose(b) or heading):
            out += b
    out.sort(key=lambda l: (l.top, l.left))
    title = max(range(min(4, len(out))), key=lambda n: out[n].h)
    if start is None and out[title].h > 1.4 * size and not any(re.search(r"[.!?]$", l.text) for l in out[:title]):
        out = out[title:]  # what stands above the title is the site's own menu
    if start is not None:
        out = out[next(n for n, l in enumerate(out) if start in l.ids):]
    return out


def pieces(found: list[Line]) -> list[str]:
    """The lines as sentences, in parts short enough to say in one go. A heading or a paragraph ends with a pause."""
    text, before = "", None
    middles = [(l.top + l.bottom) / 2 for l in found]
    steps = [b - a for a, b in zip(middles, middles[1:]) if b - a > 4]
    usual = statistics.median(steps) if len(steps) > 3 else 0
    for l in found:
        if before:
            step = (l.top + l.bottom - before.top - before.bottom) / 2
            apart = step > min(1.35 * usual or 9e9, 2.4 * min(l.h, before.h)) or abs(l.h - before.h) > 0.45 * before.h
            if text.endswith("-") and text[-2:-1].isalpha() and l.text[:1].islower():
                text = text[:-1]
            elif apart and not re.search(r"[.!?:;,…。]$", text):
                text += ". "
            else:
                text += " "
        text, before = text + l.text, l
    return split(text)


def split(text: str) -> list[str]:
    """A text in parts short enough to say in one go. A line without an end to its sentence gets one."""
    text = re.sub(r"(?<![.!?:;,…。\s])[ \t]*\n\s*(?=[^\sa-z])", ". ", text.strip())
    text = re.sub(r"(?<=\S)(?:\[\d+\])+", "", re.sub(r"\s+", " ", text))  # references, as in an encyclopedia
    out = []
    for sentence in re.split(r"(?<=[.!?…。])\s+", text.strip()):
        while len(sentence) > PIECE:
            cut = max(sentence.rfind(", ", 0, PIECE) + 1, 0) or sentence.rfind(" ", 0, PIECE)
            cut = cut if cut > 0 else PIECE
            out.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if out and len(out[-1]) + len(sentence) < PIECE and len(out[-1]) < PIECE / 2:
            out[-1] += " " + sentence
        elif sentence:
            out.append(sentence)
    return [p for p in out if re.search(r"\w", p)]


class Reading:
    def __init__(self, scene, speaker, pointer=lambda: None, numbers=None):
        self.scene, self.speaker, self.pointer, self.numbers = scene, speaker, pointer, numbers
        self._pieces, self._at, self._last = [], 0, ""  # what is being read, how far, and the last line of it

    def said(self, text: str) -> str | None:
        """Starts reading if that was asked. Gives what to show on the bar, or None if this was about something else."""
        said = plain(FILLER.sub("", CALLED.sub("", text.strip())))
        if self._pieces and ENOUGH.fullmatch(said):  # any request ends it, so it is quiet already
            return "I stopped reading. “Keep reading” goes on from there."
        if ON.fullmatch(said):
            return self._go_on()
        if READ.fullmatch(said):
            return self._read(column(self.scene.items, self.pointer()))
        if m := READ_FROM.fullmatch(said):
            found = self.scene.matches(m["words"])
            return self._read(column(self.scene.items, start=found[0].id)) if found else f"I can't find “{m['words']}” on the screen."
        shown = self.numbers.shown if self.numbers else {}
        if shown and (m := READ_NUMBER.fullmatch(said)) and (n := number(m["n"])):
            if n not in shown:
                return f"There's no number {n} on the screen now."
            item = next((i for i in self.scene.items if i.id == shown[n]), None)
            self.numbers.hide()
            return self._read(column(self.scene.items, start=item.id) or [Line(item)]) if item else "That is no longer on the screen."
        return None

    def text(self, text: str) -> str:
        """Reads this text."""
        parts = split(text)
        if not parts:
            return "There is nothing to read in that."
        self._last = ""
        return self._say(parts)

    def _read(self, found: list[Line]) -> str:
        parts = pieces(found)
        if not parts:
            return "I can't find any text to read here."
        self._last = found[-1].text
        return self._say(parts)

    def _say(self, parts: list[str]) -> str:
        if not self.speaker.voice:
            return "This computer has no voice that I can use."
        self._pieces, self._at = parts, 0

        def begun(n, mine=parts):
            if self._pieces is mine:
                self._at = n
        self.speaker.read(parts, begun)
        return "Reading. Press Esc twice to stop, or say “stop” in a pause. “Keep reading” goes on from there."

    def _go_on(self) -> str | None:
        if not self._pieces:
            return None  # nothing was read yet, so this may be about something else
        if self._at < len(self._pieces):
            return self._say(self._pieces[self._at:])
        found = column(self.scene.items, self.pointer())
        # After scrolling, part of what was read is often still there.
        after = max((n for n, l in enumerate(found) if SequenceMatcher(None, norm(l.text), norm(self._last)).ratio() > 0.9), default=-1)
        if found and after == len(found) - 1:
            return "That was all I can see. Scroll down, then say “keep reading”."
        return self._read(found[after + 1:])
