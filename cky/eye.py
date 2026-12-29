"""The live watcher. It follows the screen as continuous video and keeps a list of what is on it.

Three threads run while a session is on:
  watch  grabs frames without pause and marks which parts changed and which are in motion
  read   finds lines of text in the newest frame and recognises only the ones not seen before
  tree   asks Windows for the names and positions of the controls in the front window
Frames stay in memory, on this PC. Only the text description ever goes to the model.
"""
import difflib
import os
import re
import sys
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import mss
import numpy as np

TILE = 16
SCROLL_ROWS, SCROLL_COLUMNS = 15, 20  # how far around the pointer a scroll has to show, in tiles


@dataclass(frozen=True)
class Item:
    kind: str      # "text", or a control type such as "button"
    text: str
    x: int         # centre, in screen pixels
    y: int
    w: int
    h: int
    id: int = 0

    def line(self) -> str:
        return f'{self.id} {self.kind} "{self.text}" at {self.x},{self.y}'


MANY = {"text", "cell", "list item", "tree item", "link"}  # kinds that a screen can hold hundreds of
BAR = "bar"  # the kind of a taskbar, Dock or menu bar icon


def label(*names, identifier=None) -> str:
    """The best name an app gives a control. The app's internal name is a last resort, marked as such."""
    for name in names:
        if isinstance(name, str):
            # Icon fonts put private symbols where the name should be.
            name = " ".join(re.sub(r"[\ue000-\uf8ff\u200b-\u200f\ufeff\ufffc]", " ", name).split())
            if name:
                return name[:120]
    if isinstance(identifier, str) and re.search(r"[A-Za-z]{3}", identifier) and not re.match(r"_NS:|.*\d{4}", identifier):
        return f"(id {identifier[:60]})"
    return ""


def norm(text: str) -> str:
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


SECRET = re.compile(r"\b(?:pass ?(?:word|code|phrase|key)s?|pin|pin code|cvv|cvc|security code|card number|social security|"
                    r"(?:secret|ap[il]|private) ?key|(?:recovery|verification|one time|2fa|authenticator) (?:code|phrase|key)s?|"
                    r"passwort|kennwort|contrase[nñ]a|mot de passe|senha|wachtwoord)\b|密码|密碼|パスワード|비밀번호")
HIDDEN = "(hidden)"
VALUE = re.compile(r"(\s*[:=]\s*)(\S.*)$")
CARD = re.compile(r"\b\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{1,7}\b|\b\d{4}[ -]\d{6}[ -]\d{5}\b")


def _code(word: str) -> bool:
    """Whether this could be a password or a code: digits, or signs or capitals in the middle. Not a word or an address."""
    core = word.strip(".,;:!?()\"'")
    return len(core) >= 3 and not re.search(r"\w@\w+\.\w|://|^www\.", core) and \
        bool(re.search(r"\d", core) or len(core) > 5 and re.search(r"[^\W_][^\w\s'’./&-]|[a-z][A-Z]", core))


def without_codes(text: str) -> str:
    return re.sub(r"\S+", lambda m: HIDDEN if _code(m[0]) else m[0], text)


def hide_secrets(items: list[Item]) -> list[Item]:
    """Takes passwords and the like that can be read on the screen out of the text: within a field for one, after its
    label, and right beside or below that. The labels stay."""
    labels = [i for i in items if i.kind in ("text", "field", "cell") and len(i.text) <= 80 and SECRET.search(norm(i.text))]
    new = {}
    for i in items:
        if i.kind in ("text", "cell") and CARD.search(i.text):
            new[id(i)] = CARD.sub(HIDDEN, i.text)
    for l in labels:
        if l.kind != "field" and (said := list(SECRET.finditer(l.text.lower()))):
            end = said[-1].end()
            before, after = l.text[:end], l.text[end:]
            value = VALUE.match(after)
            if value or without_codes(after) != after:
                new[id(l)] = before + (value[1] + HIDDEN if value else without_codes(after))
                continue
        below = None
        for i in items:
            if i is l or i.kind not in ("text", "cell"):
                continue
            if l.kind == "field" and abs(i.x - l.x) <= l.w / 2 and abs(i.y - l.y) <= l.h / 2:
                if not SECRET.search(norm(i.text)):
                    new[id(i)] = HIDDEN
            elif l.kind != "field" and len(l.text.split()) <= 5:
                gap, down = i.x - i.w / 2 - (l.x + l.w / 2), i.y - l.y
                if abs(down) <= max(i.h, l.h) * 0.6 and -4 <= gap < 300:
                    colon = l.text.rstrip().endswith((":", "="))
                    if colon and gap < 120 or without_codes(i.text) != i.text:
                        new[id(i)] = HIDDEN if colon else without_codes(i.text)
                elif 0 < down <= 60 and abs(i.x - i.w / 2 - (l.x - l.w / 2)) < 60 and (below is None or i.y < below.y):
                    below = i
        if below and id(below) not in new and len(below.text.split()) <= 4:
            new[id(below)] = without_codes(below.text)
    return [replace(i, text=new[id(i)]) if id(i) in new else i for i in items] if new else items


def text_lines(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Boxes around lines of text, for normal text and for headings."""
    small = _lines(gray)
    third = cv2.resize(gray, None, fx=1 / 3, fy=1 / 3, interpolation=cv2.INTER_AREA)
    corners = np.array([(x, y, x + w, y + h) for x, y, w, h in small], np.int32).reshape(-1, 4)
    keep, large = np.ones(len(small), bool), []
    for x, y, w, h in _lines(third):
        x, y, w, h = x * 3, y * 3, w * 3, h * 3
        if h < 27:
            continue
        inside = (corners[:, 0] >= x - 6) & (corners[:, 1] >= y - 6) & \
            (corners[:, 2] <= x + w + 6) & (corners[:, 3] <= y + h + 6)
        # At this size a paragraph also looks like one box, but its own lines are much lower than the box.
        heights = (corners[:, 3] - corners[:, 1])[inside]
        if len(heights) == 0 or heights.max() > 0.5 * h:
            large.append((x, y, w, h))
            keep &= ~inside
    return [b for b, k in zip(small, keep) if k] + large


def _lines(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Boxes that look like runs of text: dense fine edges, wider than a gap between words."""
    edges = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    edges = (edges > 32).astype(np.uint8)
    # Borders of buttons, fields and tables are long straight steps in brightness. Letters have gaps.
    # Without removing them, a border joins everything inside it into one box.
    down = np.zeros_like(gray)
    across = np.zeros_like(gray)
    cv2.absdiff(gray[1:], gray[:-1], dst=down[1:])
    cv2.absdiff(gray[:, 1:], gray[:, :-1], dst=across[:, 1:])
    lines = cv2.morphologyEx((down > 8).astype(np.uint8), cv2.MORPH_OPEN, np.ones((1, 45), np.uint8)) | \
        cv2.morphologyEx((across > 8).astype(np.uint8), cv2.MORPH_OPEN, np.ones((28, 1), np.uint8))
    edges[cv2.dilate(lines, np.ones((3, 3), np.uint8)) > 0] = 0
    marks = cv2.dilate(edges, np.ones((1, 11), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(marks)
    return [(int(x), int(y), int(w), int(h)) for x, y, w, h, area in stats[1:]
            if 7 <= h <= 72 and w >= 12 and w >= 0.6 * h and area > 0.25 * w * h]


def rows(items: list[Item]) -> str:
    """Items as the model reads them: one line per row of the screen, left to right."""
    out, row, at = [], [], None
    for i in sorted(items, key=lambda i: (i.y, i.x)):
        if at is None or i.y - at > 8:
            if row:
                out.append((at, row))
            row, at = [], i.y
        row.append(i)
    if row:
        out.append((at, row))
    return "\n".join(f"y{y}: " + " | ".join(
        f"{i.id}@{i.x} {'' if i.kind == 'text' else i.kind + ' '}{i.text}".rstrip()
        for i in sorted(row, key=lambda i: i.x)) for y, row in out)


class Reader:
    """Text recognition with a memory, so an unchanged line costs nothing."""
    BATCH = 8  # lines to read before showing them and looking whether the screen moved on
    standing_in = False  # true while this does the work of a faster one that is not ready yet

    def __init__(self, remember: int = 6000):
        from rapidocr import RapidOCR
        from rapidocr.ch_ppocr_rec.typings import TextRecInput

        def engine(threads, **more):
            return RapidOCR(params={"Global.log_level": "error", **more,
                                    "EngineConfig.onnxruntime.intra_op_num_threads": threads})._load_rec_model()
        # A few lines are quickest with every core on it. Many lines are quickest with one core each.
        self._few, self._many, self._input = engine(-1), engine(1), TextRecInput
        # About four times as fast and nearly as accurate, for windows full of new text.
        self._quick = engine(1, **{"Rec.model_path": str(Path(__file__).parent / "models" / "PP-OCRv6_rec_tiny.onnx")})
        self.doubtful = OrderedDict()  # lines read only by the quick one, to be read again when there is time
        self._pool = ThreadPoolExecutor(min(4, os.cpu_count() or 1), "read")
        self.seen, self.remember = OrderedDict(), remember

    def read(self, crops: list[np.ndarray]) -> list[str]:
        keys = [(c.shape[:2], hash(c.tobytes())) for c in crops]
        new = {k: c for k, c in zip(keys, crops) if k not in self.seen}
        if new:
            self.seen.update(zip(new, self._recognise(list(new.values()))))
        for key in keys:
            self.seen.move_to_end(key)
        out = [self.seen[k] for k in keys]
        while len(self.seen) > self.remember:
            self.seen.popitem(last=False)
        return out

    def _recognise(self, crops: list[np.ndarray]) -> list[str]:
        if len(crops) <= 4:
            return [self._one(self._few, c) for c in crops]
        texts = []
        for crop, (text, sure) in zip(crops, self._pool.map(self._quickly, crops)):
            texts.append(text)
            if not sure:
                self.doubtful[crop.shape[:2], hash(crop.tobytes())] = None
        while len(self.doubtful) > self.remember:
            self.doubtful.popitem(last=False)
        return texts

    def _one(self, recognise, crop: np.ndarray) -> str:
        text, score = self._scored(recognise, crop)
        return text if score >= 0.6 else ""

    def _scored(self, recognise, crop: np.ndarray) -> tuple[str, float]:
        got = recognise(self._input(img=[crop], return_word_box=False))
        return got.txts[0].strip(), float(got.scores[0])

    def _quickly(self, crop: np.ndarray) -> tuple[str, bool]:
        """The text, and whether it is as good as the careful recogniser would give."""
        text, score = self._scored(self._quick, crop)
        # A misread digit in a price or a date does the most harm, so those must be clearer.
        if score < (0.98 if re.search(r"\d", text) else 0.95):
            return self._one(self._many, crop), True
        return text, score >= 0.99

    def in_doubt(self, crop: np.ndarray) -> bool:
        return (crop.shape[:2], hash(crop.tobytes())) in self.doubtful

    def check(self, crops: list[np.ndarray]) -> list[tuple[str, str]]:
        """Read doubtful lines again carefully. Gives the text before and after for each."""
        out = []
        for crop, text in zip(crops, self._pool.map(lambda c: self._one(self._many, c), crops)):
            key = (crop.shape[:2], hash(crop.tobytes()))
            out.append((self.seen.get(key, ""), text))
            self.seen[key] = text
            self.doubtful.pop(key, None)
        return out

    def knows(self, crop: np.ndarray) -> bool:
        return (crop.shape[:2], hash(crop.tobytes())) in self.seen


class Quicker:
    """Which of two readers to give a few lines to. The system's reader is the first choice, and the quickest for a whole
    window. But on some computers it takes a third of a second for even one line, where ours takes a hundredth."""
    SLOW_S, AGAIN_S = 0.1, 60  # what is too slow, and how soon to give the system's another chance

    def __init__(self):
        self.took = {"system": deque(maxlen=5), "ours": deque(maxlen=5)}
        self.times = {"system": 0, "ours": 0}
        self._ask_again, self._warm = 0.0, False

    def _usual(self, which: str) -> float | None:
        times = sorted(self.took[which])
        return times[len(times) // 2] if times else None

    def ours(self, now: float) -> bool:
        """Whether ours should read the next few lines."""
        system, mine = self._usual("system"), self._usual("ours")
        if len(self.took["system"]) < 3 or system < self.SLOW_S or mine is not None and mine > system / 2:
            return False
        if now > self._ask_again:
            self._ask_again, first = now + self.AGAIN_S, not self._ask_again
            return first
        return True

    def add(self, which: str, seconds: float):
        self.times[which] += 1
        if which == "ours" and not self._warm:
            self._warm = True  # the first time takes longer, and says nothing about the next ones
            return
        self.took[which].append(seconds)

    def __str__(self):
        said = [f"{which} {self._usual(which) * 1000:.0f} ms ({self.times[which]} times)" for which in self.took if self.took[which]]
        return ", ".join(said) or "not timed yet"


class Scene:
    """What is on screen now. Items keep their number while they stay in place."""

    def __init__(self):
        self.items: list[Item] = []
        self.title = ""
        self._texts: list[Item] = []
        self._controls: list[Item] = []
        self._next = 1
        self.changed = threading.Condition()

    def update(self, texts=None, controls=None, title=None, corrected=None):
        """corrected maps misread text to what it really says, so that those items keep their numbers."""
        with self.changed:
            if corrected:
                self.items = [replace(i, text=corrected[i.text]) if i.kind == "text" and i.text in corrected else i
                              for i in self.items]
            if texts is not None:
                self._texts = texts
            if controls is not None:
                self._controls = controls
            if title is not None:
                self.title = title
            self.items = self._number(self._merge())
            self.changed.notify_all()

    def _merge(self) -> list[Item]:
        out = [self._named_by_text(c) for c in self._controls]
        named = [(c, norm(c.text)) for c in out]
        for t in self._texts:
            said = norm(t.text)
            covered = any(abs(t.x - c.x) <= c.w / 2 and abs(t.y - c.y) <= c.h / 2 and said in name
                          for c, name in named)
            if said and not covered:
                out.append(t)
        return sorted(hide_secrets(out), key=lambda i: (i.y // 12, i.x))

    def _named_by_text(self, c: Item) -> Item:
        """A button whose app gives it no name takes the words seen on it."""
        if c.kind == "field" or c.h > 80 or c.text and not c.text.startswith("(id "):
            return c
        words = " ".join(t.text for t in self._texts if abs(t.x - c.x) <= c.w / 2 and abs(t.y - c.y) <= c.h / 2)
        return replace(c, text=words[:120]) if words else c

    def _number(self, fresh: list[Item]) -> list[Item]:
        old = {}
        for i in self.items:
            old.setdefault((i.kind, i.text), []).append(i)
        out = []
        for i in fresh:
            same = old.get((i.kind, i.text), [])
            match = next((o for o in same if abs(o.x - i.x) <= 12 and abs(o.y - i.y) <= 12), None)
            if match:
                same.remove(match)
                number = match.id
            else:
                number, self._next = self._next, self._next + 1
            out.append(Item(i.kind, i.text, i.x, i.y, i.w, i.h, number))
        return out

    def matches(self, target) -> list[Item]:
        """Items a target refers to. A number means that item; words mean the closest text."""
        items = self.items
        if isinstance(target, int) or re.fullmatch(r"\[?\d+\]?", str(target).strip()):
            number = int(str(target).strip(" []"))
            found = [i for i in items if i.id == number]
            if found or isinstance(target, int):
                return found
        want = norm(str(target))
        if not want:
            return []
        # Taskbar and Dock icons share names with windows and buttons, and are always there, so words would
        # find them while the real thing is still on its way. They answer to their number only.
        items = [i for i in items if i.kind != BAR]
        for test in (lambda t: t == want, lambda t: t.startswith(want + " "),
                     lambda t: f" {want} " in f" {t} ",
                     lambda t: t.replace(" ", "") == want.replace(" ", ""),
                     # Forgive misread letters, never numbers: "Row 2" is not a misread "Row 3".
                     lambda t: re.findall(r"\d", t) == re.findall(r"\d", want)
                     and difflib.SequenceMatcher(None, t, want).ratio() >= 0.86):
            found = [i for i in items if test(norm(i.text))]
            if found:
                controls = [i for i in found if i.kind not in ("text", "document", "window", "pane")]
                return controls or found
        return []

    def describe(self, limit: int = 400, from_y: float | None = None) -> str:
        """What is on screen. When that is a lot, buttons and the like come first, then text and cells from the top."""
        items = [i for i in self.items if from_y is None or i.y >= from_y]
        extra = len(items) - limit
        if extra > 0:
            order = sorted(items, key=lambda i: (i.kind in MANY, i.y, i.x))
            items, left_out = order[:limit], order[limit:]
        text = f"Front window: {self.title or 'unknown'}\n" + rows(items)
        if extra > 0:
            text += (f"\n({extra} more items are not listed, from y {min(i.y for i in left_out)} to "
                     f"{max(i.y for i in left_out)}. Words still find them. To list them, look with from_y.)")
        return text if items else text + "(no readable text or controls)"

    def appeared(self, words: str, before: list[Item], title_before: str) -> bool:
        """Whether exactly these words are on screen now and were not before."""
        want = norm(words)

        def has(items, title):
            return any(f" {want} " in f" {t} " for t in (norm(title or ""), *(norm(i.text) for i in items if i.kind != BAR)))
        return len(want) > 2 and has(self.items, self.title) and not has(before, title_before)

    def changes(self, before: list[Item], title_before: str) -> str:
        items = self.items
        old, new = {(i.id, i.text) for i in before}, {i.id for i in items}
        added = [i for i in items if (i.id, i.text) not in old]  # new, or read better than before
        gone = [i for i in before if i.id not in new]
        if len(added) > 0.6 * max(1, len(items)) or self.title != title_before:
            return "The screen now:\n" + self.describe()
        if not added and not gone:
            return "Nothing readable changed on screen."
        text = "New on screen:\n" + (rows(added) or "(nothing)")
        if gone:
            text += "\nNo longer there: " + ", ".join(str(i.id) for i in gone[:80])
        return text


def inside(area: dict, point) -> bool:
    return area["left"] <= point[0] < area["left"] + area["width"] and \
        area["top"] <= point[1] < area["top"] + area["height"]


def main_screen(front=None, current=None) -> dict:
    """The display to watch, in the units the pointer uses: the one that front, a point, is on.

    Without that it stays with the current one, or takes the primary one.
    """
    with mss.MSS() as grabber:
        mons = grabber.monitors[1:]
        areas = [{k: m[k] for k in ("left", "top", "width", "height")} for m in mons]
        return pick_screen(areas, front, current)


def pick_screen(areas: list[dict], front, current) -> dict:
    if front and (found := next((a for a in areas if inside(a, front)), None)):
        return found
    # The primary display is the one at the origin.
    return current if current in areas else next((a for a in areas if a["left"] == a["top"] == 0), areas[0])


class Eye:
    RETRY_S = 1.0
    RESTLESS_S = 0.2  # how often to read a screen on which only restless areas change
    RECHECK_S = 1.0  # how often to look whether the display was changed; one look takes about 1 ms

    def __init__(self, reader=None, tree=None, fps: int = 30, make_reader=Reader):
        self.scene = Scene()
        self.fps, self._reader, self._tree, self._make_reader = fps, reader, tree, make_reader
        self.area = main_screen()
        self.front = None            # the middle of the front window, when known
        self.on, self._closed = threading.Event(), False
        self._news = threading.Condition()
        self._frame, self._frame_at, self._frame_area = None, 0.0, self.area
        self.last_change = 0.0       # last change outside restless areas
        self.last_any = 0.0          # last change anywhere
        self._restless = self._held = None  # areas that kept changing lately, and as they were before an act
        self._held_until = 0.0
        self.read_up_to = 0.0        # the scene covers every change before this moment
        self.moving = np.zeros((1, 1), bool)
        self._changes = deque(maxlen=60)  # (when, changed tiles except in video, area) of the last frames
        self._frame_times = deque(maxlen=120)
        self.took = {step: deque(maxlen=60) for step in ("picture", "compare", "find lines", "read them")}  # seconds
        self.on_error = lambda text: None
        self.working = lambda: False  # whether a task runs
        self._needed_until = 0.0     # someone needs the screen now, or is about to
        self.ignore = list           # returns boxes (x, y, w, h) to leave out: our own windows
        self.tags = lambda: ([], (0, 0, 0))  # places (x, y, w, h) of our number tags and their color in BGR
        self._under = {}             # what was there before each tag
        self.saw_tags = False       # the system did not leave them out of the picture
        self.others = None          # takes a picture without our own windows, where the system doesn't leave them out by itself
        self.left_out = self.left_in = 0  # pictures taken without our own windows, and with them, while one was showing
        self.tags_left_out, self._without = 0, False  # how often a number was seen in a picture that should not have one
        self.drawn = lambda: False  # whether something of ours is on the screen that ignore() does not name
        self._drawn_at, self._trust, self._tries, self._try_at, self.trust_note = 0.0, None, 0, 0.0, ""
        self.picture = None          # gives what to watch instead of the real screen, for an area

    @property
    def width(self) -> int:
        return self.area["width"]

    @property
    def height(self) -> int:
        return self.area["height"]

    def start(self):
        for work in (self._watch, self._read, *([self._follow_tree] if self._tree else [])):
            threading.Thread(target=self._guard, args=(work,), daemon=True).start()

    def _guard(self, work):
        """Keep a watcher going. A locked screen or a system prompt makes capture fail for a while."""
        failed = 0
        while not self._closed:
            began = time.monotonic()
            try:
                work()
            except Exception as e:  # capture, recognition and accessibility errors have no common type
                # Forget what was on screen, so that nothing gets clicked where it used to be.
                # Trouble with the controls does not make the text wrong, and the other way round.
                self.scene.update(controls=[], texts=None if work == self._follow_tree else [])
                failed = 1 if time.monotonic() - began > 10 else failed + 1
                if failed == 3:
                    self.on_error(f"I can't follow the screen right now, but I keep trying: {type(e).__name__}: {e}")
                time.sleep(self.RETRY_S)

    def close(self):
        self._closed = True
        self.on.set()

    @property
    def frame_rate(self) -> float:
        times = list(self._frame_times)
        return (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 0.0

    def _watch(self):
        last, bursts, busy, area, checked = None, None, None, self.area, 0.0
        with mss.MSS() as grabber:
            while not self._closed:
                if not self.on.is_set():
                    last = None
                    self._frame_times.clear()
                    self.on.wait()
                started = time.perf_counter()
                front = self.front
                away = front is not None and not inside(area, front)
                if started - checked > (0.2 if away else self.RECHECK_S):
                    checked, now = started, main_screen(front, area)
                    if now != area:
                        # Another display, size or scale: every old position is wrong now.
                        self.area = area = now
                        last = None
                        self.scene.update(texts=[], controls=[])
                shot = self._shot(grabber, area)
                if shot.shape[1] != area["width"]:  # a Retina screen: work in the units the pointer uses
                    shot = cv2.resize(shot, (area["width"], area["height"]), interpolation=cv2.INTER_AREA)
                self._without_tags(shot, area)
                for x, y, w, h in self.ignore():
                    x, y = x - area["left"], y - area["top"]
                    shot[max(0, y):max(0, y + h), max(0, x):max(0, x + w)] = 0
                gray, red = cv2.cvtColor(shot, cv2.COLOR_BGRA2GRAY), cv2.extractChannel(shot, 2)
                self._frame_times.append(started)
                got = time.perf_counter()
                self.took["picture"].append(got - started)
                if last is None or last.shape != gray.shape:
                    tiles = np.ones((-(-gray.shape[0] // TILE), -(-gray.shape[1] // TILE)), bool)
                    bursts, busy = np.zeros(tiles.shape, np.float32), np.zeros(tiles.shape, np.float32)
                    self._restless, self._held_until = busy > 1, 0.0
                else:
                    # Red next to brightness, or a change from red to an equally bright blue would go unseen.
                    diff = (cv2.max(cv2.absdiff(gray, last), cv2.absdiff(red, last_red)) > 12).astype(np.uint8)
                    diff = cv2.copyMakeBorder(diff, 0, -gray.shape[0] % TILE, 0, -gray.shape[1] % TILE,
                                              cv2.BORDER_CONSTANT)
                    h, w = diff.shape[0] // TILE, diff.shape[1] // TILE
                    tiles = cv2.resize(diff.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) > 0
                    # A tile that keeps changing for about a second is video or animation.
                    bursts = bursts * 0.96 + tiles
                    # Spinners, tickers and text that streams in change less often, and move on a little each time.
                    # What happens during an act is its own doing, so that does not count.
                    if started >= self._held_until:
                        near = cv2.dilate(tiles.astype(np.uint8), np.ones((9, 9), np.uint8))
                        busy = busy * 0.98 + near * 0.02
                        # Text that streams in goes on beside where it was a moment ago.
                        self._restless = cv2.dilate((busy > 0.12).astype(np.uint8), np.ones((5, 25), np.uint8)) > 0
                last, last_red, moving = gray, red, bursts > 14
                self.took["compare"].append(time.perf_counter() - got)
                if tiles.any():
                    with self._news:
                        self._frame, self._frame_at, self.moving, self._frame_area = shot, started, moving, area
                        self.last_any = started
                        restless = self._held if started < self._held_until else self._restless
                        if (tiles & ~moving & ~restless).any():
                            self.last_change = started
                        self._changes.append((started, tiles & ~moving, area))  # scrolling often makes a place restless
                        self._news.notify_all()
                time.sleep(max(0.001, 1 / self.fps - (time.perf_counter() - started)))

    LEAKS = 3  # so many pictures that show our windows, though they should not, end the trust in them
    TRIES, TRY_S = 20, 1.0  # how often to compare before giving up, since something may move meanwhile, and how soon again

    def _shot(self, grabber, area: dict) -> np.ndarray:
        self._without = False
        if self.picture:
            return self.picture(area)
        now = time.perf_counter()
        if self.others and self._trust is not False:
            if self.drawn():
                self._drawn_at = now
            if self._trust and now - self._drawn_at > 0.5:
                shot = np.array(grabber.grab(area))
                if not self.drawn():
                    return shot
                self._drawn_at = now  # it came up while the picture was taken, so take another without it
            if now - self._drawn_at > 0.5:
                if self._trust is None and now >= self._try_at:
                    self._try_at = now + self.TRY_S
                    return self._compare(grabber, area)
            elif self._trust:
                try:
                    if (shot := self.others(area)) is not None:
                        self.left_out += 1
                        self._without = True
                        return shot
                except Exception as e:  # the system's errors have no common type
                    self._trust, self.trust_note = False, f"not used, because of {e!r}"
            self.left_in += now - self._drawn_at <= 0.5
        return np.array(grabber.grab(area))

    def _compare(self, grabber, area: dict) -> np.ndarray:
        """Both ways to take a picture, while nothing of ours is in it. Only if they agree is the other one trusted."""
        self._tries += 1
        a = time.perf_counter()
        before = np.array(grabber.grab(area))
        b = time.perf_counter()
        try:
            other = self.others(area)
        except Exception as e:
            self._trust, self.trust_note = False, f"not used, because of {e!r}"
            return before
        c = time.perf_counter()
        after = np.array(grabber.grab(area))
        for x, y, w, h in self.ignore():
            scale = before.shape[1] / area["width"]
            x, y, w, h = (round(v * scale) for v in (x - area["left"], y - area["top"], w, h))
            for shot in (before, other, after):
                if shot is not None:
                    shot[max(0, y):max(0, y + h), max(0, x):max(0, x + w)] = 0
        if other is not None and other.shape == before.shape:
            def differ(one, two):
                return float((cv2.absdiff(one[:, :, :3], two[:, :, :3]).max(axis=2) > 12).mean())
            wrong, still = differ(before, other), differ(before, after) < 0.001
            times = f"{(c - b) * 1000:.0f} ms, the ordinary way {(b - a) * 1000:.0f} ms, {wrong:.2%} different"
            if still and wrong < 0.002 and c - b < max(0.03, 2.5 * (b - a)):
                self._trust, self.trust_note = True, f"used, {times}"
            else:
                self.trust_note = f"not used, {times}"
        else:
            self.trust_note = f"not used, it gave {'nothing' if other is None else other.shape} for {before.shape}"
        if self._trust is None and self._tries >= self.TRIES:
            self._trust = False
        return after

    def _without_tags(self, shot: np.ndarray, area: dict):
        """Where a number tag can be seen in the picture, put back what was there before. The system is asked to leave our
        windows out, but not every system does, and then the numbers would be read as text and get numbers themselves."""
        boxes, color = self.tags()
        before = self._frame if self._frame_area is area else None
        if not boxes or before is None or before.shape != shot.shape:
            self._under = {}
            return
        tall, wide = shot.shape[:2]
        under, seen = {}, []
        for box in boxes:
            left, top = max(0, box[0] - area["left"]), max(0, box[1] - area["top"])
            right, bottom = min(wide, box[0] - area["left"] + box[2]), min(tall, box[1] - area["top"] + box[3])
            if right <= left or bottom <= top:
                continue
            spot = shot[top:bottom, left:right]
            clean, edge = self._under.get(box) or (before[top:bottom, left:right].copy(), None)
            under[box] = clean, edge
            if self._share(spot, color) > self._share(clean, color) + 0.03:
                spot[:] = clean
                seen.append((box, spot, (left, top, right, bottom)))
        self.saw_tags |= bool(seen)
        if self._without and len(seen) > max(2, len(boxes) / 2):  # most of the numbers are there, so this can't be chance
            self.tags_left_out += 1
            if self.tags_left_out >= self.LEAKS and self._trust:
                self._trust, self.trust_note = False, f"not used, because {len(seen)} of {len(boxes)} numbers were in it all the same"
        for box, spot, (left, top, right, bottom) in seen:
            # The page may have changed since. Then the old piece is wrong, and the color around the tag is a better guess.
            edge = np.concatenate([shot[max(0, top - 1), left:right], shot[min(tall - 1, bottom), left:right],
                                   shot[top:bottom, max(0, left - 1)], shot[top:bottom, min(wide - 1, right)]])
            clean, old = under[box]
            if old is not None and (np.abs(edge.astype(np.int16) - old).max(axis=1) > 24).mean() > 0.3:
                spot[:] = np.median(edge, axis=0).astype(np.uint8)
                clean = spot.copy()
                old = None
            under[box] = clean, edge if old is None else old
        self._under = under

    @staticmethod
    def _share(spot: np.ndarray, color) -> float:
        return float((np.abs(spot[:, :, :3].astype(np.int16) - color).max(axis=2) < 50).mean())

    def scrolled(self, moment: float, x: int, y: int, sideways: bool = False) -> bool:
        """Whether what is around a place has moved since then. That changes many lines, also those right at the place.
        A blinking text cursor, a pressed button or a new line of text elsewhere does not."""
        seen = np.zeros((2 * SCROLL_ROWS + 1, 2 * SCROLL_COLUMNS + 1), bool)
        for at, tiles, area in list(self._changes):
            if at > moment:
                row, column = int(y - area["top"]) // TILE, int(x - area["left"]) // TILE
                top, left = row - SCROLL_ROWS, column - SCROLL_COLUMNS
                part = tiles[max(0, top):max(0, row + SCROLL_ROWS + 1), max(0, left):max(0, column + SCROLL_COLUMNS + 1)]
                seen[max(0, -top):, max(0, -left):][:part.shape[0], :part.shape[1]] |= part
        at_place = seen[SCROLL_ROWS - 3:SCROLL_ROWS + 4]
        return bool(at_place.any() and (seen.any(axis=1).sum() >= 5 or sideways and at_place.any(axis=0).sum() >= 8))

    def needed(self, seconds: float = 20):
        """Someone is speaking or typing to us, so the screen must be read without rests for a while."""
        self._needed_until = time.perf_counter() + seconds

    def catch_up(self, seconds: float = 1.5, stop=None):
        """Wait until what is on screen now has been read. Only a reader that stands in is ever behind for long."""
        self.needed()
        if not getattr(self._reader, "standing_in", False):
            return
        change, end = self.last_change, time.perf_counter() + seconds
        while self.read_up_to < change and time.perf_counter() < end and not (stop and stop.is_set()):
            time.sleep(0.01)

    def _rest(self, reader, ended: float, took: float):
        """A reader that stands in for a faster one is hard work, so without a task it mostly rests."""
        end = ended + min(10, max(1, 4 * took))
        while reader.standing_in and not self._closed and (now := time.perf_counter()) < end \
                and now > self._needed_until and not self.working():
            time.sleep(0.05)

    def _read(self):
        reader = self._reader = self._reader or self._make_reader()
        done_at = began = ended = 0.0
        while not self._closed:
            if done_at:
                ended = time.perf_counter()
                self._rest(reader, ended, ended - began)
            with self._news:
                self._news.wait_for(lambda: self._closed or self._frame_at > done_at, timeout=1)
                if self._closed or self._frame_at <= done_at:
                    continue
                # A ticker or streaming text would otherwise keep the reader going without pause.
                self._news.wait_for(lambda: self._closed or self.last_change > done_at
                                    or time.perf_counter() - done_at > self.RESTLESS_S, timeout=self.RESTLESS_S)
                frame, at, moving, area = self._frame, self._frame_at, self.moving, self._frame_area
            began = time.perf_counter()
            bgr = frame[:, :, :3]
            gray = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
            boxes = [b for b in text_lines(gray)
                     if not moving[min((b[1] + b[3] // 2) // TILE, moving.shape[0] - 1),
                                   min((b[0] + b[2] // 2) // TILE, moving.shape[1] - 1)]]
            crops = [np.ascontiguousarray(bgr[max(0, y - 2):y + h + 2, max(0, x - 1):x + w + 1])
                     for x, y, w, h in boxes]
            known = [i for i, c in enumerate(crops) if reader.knows(c)]
            fresh = [i for i, c in enumerate(crops) if not reader.knows(c)]
            fresh.sort(key=lambda i: crops[i].shape[1])
            texts = dict(zip(known, reader.read([crops[i] for i in known])))
            found_at, overtaken = time.perf_counter(), False
            self.took["find lines"].append(found_at - began)
            for start in range(0, len(fresh), reader.BATCH):
                batch = fresh[start:start + reader.BATCH]
                texts.update(zip(batch, reader.read([crops[i] for i in batch])))
                self._publish(boxes, texts, area)
                if self.last_change > at and start + reader.BATCH < len(fresh):
                    overtaken = True  # the screen moved on; what was read so far is remembered
                    break
            if not fresh:
                self._publish(boxes, texts, area)
            done_at = at
            if fresh:
                self.took["read them"].append(time.perf_counter() - found_at)
            if overtaken:
                continue
            self.read_up_to = at
            doubtful = [i for i, c in enumerate(crops) if reader.in_doubt(c)]
            for start in range(0, len(doubtful), 4):
                batch = doubtful[start:start + 4]
                pairs = reader.check([crops[i] for i in batch])
                texts.update({i: now for i, (_, now) in zip(batch, pairs)})
                if corrected := {was: now for was, now in pairs if was != now}:
                    self._publish(boxes, texts, area, corrected)
                if self._frame_at > at:
                    break  # something new to read first; the rest stays in doubt until then

    def _publish(self, boxes, texts, area, corrected=None):
        if area is not self.area:
            return  # read from a display that has changed since
        left, top = area["left"], area["top"]
        self.scene.update(corrected=corrected, texts=[
            Item("text", text, x + w // 2 + left, y + h // 2 + top, w, h)
            for i, text in sorted(texts.items()) if len(norm(text)) >= 1
            for x, y, w, h in (boxes[i],)])

    def _follow_tree(self):
        seen, title, area, again, read_at = -1.0, None, None, [], 0.0
        self._tree.open()
        while not self._closed:
            if not self.on.is_set():
                self.on.wait()
            now_title, self.front = self._tree.title(), self._tree.middle()
            now = time.monotonic()
            changed = self.last_change != seen or now_title != title or area is not self.area
            if self.last_any > read_at + 1:
                again = again or [0]  # a restless area may hold controls too, but once a second is enough
            if changed or again and now > again[0]:
                # Apps can list their controls later than they draw them, so look again twice.
                again = [now + 0.6, now + 2.5] if changed else again[1:]
                seen, title, area, read_at = self.last_change, now_title, self.area, time.perf_counter()
                self.scene.update(controls=self._tree.controls(area), title=title)
            time.sleep(0.05)

    def before_act(self):
        """Remember what keeps changing by itself, so settle() can tell it from what the act causes."""
        self._held = self._restless
        self._held_until = float("inf") if self._held is not None else 0.0

    def after_act(self):
        """The act's effects may still be showing for a moment, unless settle() sees them out first."""
        self._held_until = min(self._held_until, time.perf_counter() + 2)

    def settle(self, stop, quiet: float = 0.12, limit: float = 1.5, start: float = 0.25) -> None:
        """Wait for an action to take effect: a change begins, then stops, and has been read."""
        try:
            self._settle(stop, quiet, limit, start)
        finally:
            self._held_until = 0.0

    def _settle(self, stop, quiet, limit, start):
        began = time.perf_counter()
        while not stop.is_set():
            now, change = time.perf_counter(), self.last_change
            if now - began > limit:
                return
            if change < began:
                # Any change so far was in a restless area. Read that too, but do not wait for it to rest.
                if now - began > start and (self.last_any < began or self.read_up_to > began or now - began > 2 * start):
                    return
            elif now - change > quiet and self.read_up_to >= change:
                return
            time.sleep(0.008)

    def wait_for(self, target, seconds: float, stop) -> list[Item]:
        """React as soon as something appears, without asking the model."""
        self.catch_up(seconds, stop)  # it may have moved while the reader rested
        end = time.perf_counter() + seconds
        while not stop.is_set():
            found = self.scene.matches(target)
            left = end - time.perf_counter()
            if found or left <= 0:
                return found
            with self.scene.changed:
                self.scene.changed.wait(min(left, 0.05))
        return []


def make_eye(picture=None) -> Eye:
    """The watcher for this computer. With a picture it watches that, and asks no app what is on the screen."""
    if picture:
        reader = Reader
        if sys.platform == "darwin":
            from .mac_reader import MacReader as reader
        eye = Eye(make_reader=reader)
        eye.picture = picture
        return eye
    if sys.platform == "win32":
        from .windows_tree import WindowsTree
        return Eye(tree=WindowsTree())
    if sys.platform == "darwin":
        from .mac_reader import MacReader
        from .mac_tree import MacTree
        eye = Eye(tree=MacTree(), make_reader=MacReader)
        try:
            from .mac_screen import Others
            eye.others = Others().picture
        except (ImportError, OSError, AttributeError) as e:  # a macOS without these calls
            eye.trust_note = f"not used, because of {e!r}"
        return eye
    return Eye()
