"""Numbers on everything that can be clicked, for "show numbers" and then "click 12", or only "12".

This works without Claude, and also for icons that have no name and for the third of five buttons called Edit. The numbers
follow what they stand on. They go away after a click, and are never in what the watcher sees.
"""
import re
import threading
import time

from .commands import CALLED, FILLER, plain
from .eye import Item

SHOW = re.compile(r"(?:(?:show|give|put|draw)(?: me)?(?: the)?|turn on)(?: click)? (?:numbers|labels)(?P<all> on everything)?"
                  r"|(?:number|label) (?:the (?:buttons|screen)|(?P<every>everything))")
HIDE = re.compile(r"(?:hide|remove|clear|take away|turn off|no(?: more)?)(?: the)? (?:numbers|labels)")
SMALL = {w: n for n, words in enumerate(("one won", "two to too", "three", "four for", "five", "six", "seven", "eight ate", "nine", "ten", "eleven",
                                         "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"), 1)
         for w in words.split()}
TENS = {w: n * 10 for n, w in enumerate(("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"), 2)}
PICK = re.compile(r"(?:(?P<how>double[- ]?click|right[- ]?click|click|tap|press|select|open|choose|pick)(?: on)? )?(?:number |the )?(?P<n>[\w -]+?)(?P<twice> twice)?")
PLAIN = {"text", "document", "window", "pane"}  # what is only there to be read
MOST = 250


def number(words: str) -> int | None:
    """12, "twelve" or "forty two"."""
    if words.isdigit():
        return int(words)
    parts = re.split(r"[ -]+", words)
    if len(parts) == 2 and parts[0] in TENS and SMALL.get(parts[1], 99) < 10:
        return TENS[parts[0]] + SMALL[parts[1]]
    return SMALL.get(words) or TENS.get(words)


class Numbers:
    EVERY_S = 0.15   # how often they may follow what moves
    LAST_S = 120     # nobody needs them for longer

    def __init__(self, scene, draw):
        self.scene, self._draw = scene, draw
        self.shown: dict[int, int] = {}   # number -> the item's own number
        self._all, self._until = False, 0.0
        self._highest, self._shapes = 0, []
        self._lock, self._thread = threading.Lock(), None

    def _wanted(self) -> list[Item]:
        items = [i for i in self.scene.items if self._all or i.kind not in PLAIN]
        out, taken = [], set()
        for i in sorted(items, key=lambda i: (i.kind == "text", i.y // 12, i.x)):
            spot = (i.x // 10, i.y // 10)  # a link and the text in it are one thing to click
            if spot not in taken:
                taken.add(spot)
                out.append(i)
        return sorted(out[:MOST], key=lambda i: (i.y // 12, i.x))

    def said(self, text: str) -> str | None:
        """Shows or hides them. Also says so when there is no such number. None if this was about something else."""
        said = plain(FILLER.sub("", CALLED.sub("", text.strip())))
        if m := SHOW.fullmatch(said):
            return self.show(bool(m["all"] or m["every"]))
        if HIDE.fullmatch(said):
            return "The numbers are gone." if self.hide() else "There are no numbers on the screen."
        if self.shown and (picked := self._picked(said)) and picked[0] not in self.shown:
            return f"There's no number {picked[0]} on the screen now."
        return None

    def show(self, everything: bool = False) -> str:
        with self._lock:
            self._all, self.shown = everything, {}
            items = self._wanted()
            if not items and not everything:  # an app that doesn't tell what its buttons are
                self._all = True
                items = self._wanted()
            if not items:
                return "I can't find anything to number on the screen."
            self._until = time.monotonic() + self.LAST_S
            self._place(items)
            if not self._thread:
                self._thread = threading.Thread(target=self._follow, daemon=True)
                self._thread.start()
        return "Say a number to click it, such as “5” or “right-click 5”. “Hide numbers” takes them away."

    def _place(self, items):
        """Each thing keeps its number for as long as it is there. New ones get numbers that nothing had."""
        having = {item: n for n, item in self.shown.items()}
        following = self._highest if self.shown else 0
        shapes, shown = [], {}
        for i in items:
            if (n := having.get(i.id)) is None:
                following += 1
                n = following
            shown[n] = i.id
            shapes.append({"kind": "number", "x": i.x, "y": i.y, "w": i.w, "h": i.h, "text": str(n)})
        self.shown, self._highest, self._shapes = shown, following, shapes
        self._draw(shapes)

    def _follow(self):
        while True:
            with self.scene.changed:
                self.scene.changed.wait(0.5)
            time.sleep(self.EVERY_S)
            with self._lock:
                if not self.shown:
                    self._thread = None
                    return
                if time.monotonic() > self._until:
                    self._clear()
                    continue
                items = self._wanted()
                now = [(i.x, i.y, i.w, i.h, i.id) for i in items]
                before = [(s["x"], s["y"], s["w"], s["h"], self.shown[int(s["text"])]) for s in self._shapes]
                if now != before:
                    self._place(items) if items else self._clear()

    def _clear(self):
        self.shown = {}
        self._draw([])

    def hide(self) -> bool:
        with self._lock:
            had = bool(self.shown)
            if had:
                self._clear()
        return had

    @staticmethod
    def _picked(said: str) -> tuple | None:
        m = PICK.fullmatch(said)
        n = m and number(m["n"])
        return (n, m["how"] or "", bool(m["twice"])) if n else None

    def steps(self, text: str) -> list[dict] | None:
        """The click that a number stands for, while numbers are shown."""
        picked = self._picked(plain(FILLER.sub("", CALLED.sub("", text.strip())))) if self.shown else None
        with self._lock:
            item = picked and self.shown.get(picked[0])
        if not item:
            return None
        step = {"do": "click", "target": item}
        if picked[1].startswith("double") or picked[2]:
            step["count"] = 2
        if picked[1].startswith("right"):
            step["button"] = "right"
        return [step]

    def for_claude(self, text: str) -> str:
        """What the numbers in a longer request stand for. Claude knows the items by other numbers."""
        with self._lock:
            shown = dict(self.shown)
        named = [n for w in re.findall(r"\d+", text) if (n := int(w)) in shown]
        if not named:
            return ""
        return ("(The user sees numbers drawn on the screen, which are not your item numbers. For the user, "
                + ", ".join(f"{n} is your item {shown[n]}" for n in dict.fromkeys(named)) + ".)\n")
