"""Waits for words to appear on the screen, or to go away, and says so. For "tell me when it says Done". It also follows a
number: "tell me when the total changes", "let me know when the price drops below 50".

This happens on this computer alone: the watcher reads the screen anyway, and nothing goes to Claude. It only tells, it
never acts. Anything that is not about exact words, such as "tell me when the download is finished", is left to Claude.
"""
import re
import threading
import time

from .commands import CALLED, FILLER, plain
from .eye import BAR, norm

_ASK = r"(?:tell me|let me know|alert me|notify me|warn me|ping me|beep|say so) (?:when(?:ever)?|once|as soon as|if) "
_HERE = r"(?: on (?:the|my|this) (?:screen|page))?"
_NAMED = r"(?:the )?(?:words?|text) "
_IT = r"(?:it|this|that|the (?:screen|page|window|app|button|status|bar))"
# What is waited for, and whether it has to go away. Without "it says", only quotes or "the word" mean exact words.
ASKS = [(re.compile(_ASK + p, re.I), gone) for p, gone in (
    (rf"{_IT} (?:no longer|doesn't|does not|stops?) (?:say|show|read|saying|showing|reading)s? (?:{_NAMED})?(?P<w>.+?)(?: any ?more)?{_HERE}", True),
    (rf"{_IT} (?:finally )?(?:says|shows|reads|changes to|turns to|switches to) (?:{_NAMED})?(?P<w>.+?){_HERE}", False),
    (rf"(?:{_NAMED}(?P<w>.+?)|(?P<q>[\"“].+?[\"”])) (?:disappears|vanishes|goes away|is gone|has gone|is no longer there){_HERE}", True),
    (rf"(?:{_NAMED}(?P<w>.+?)|(?P<q>[\"“].+?[\"”])) (?:appears|shows up|comes up|pops up|is there|is){_HERE}", False),
    (rf"(?:you (?:can )?see|there is|there's) (?:{_NAMED}(?P<w>.+?)|(?P<q>[\"“].+?[\"”])){_HERE}", False))]
# "Tell me when it says that the order has shipped" is about a meaning, and "... and close it" asks for more than telling.
MEANT = re.compile(r"(?:that|how|what|which|who|where|when|why|if|something|anything|someone|a|an|some|any|my|another|new)\b", re.I)
MORE = re.compile(r"[,;]|\b(?:and|then|so|but|because)\b", re.I)
END = {"stop watching", "stop waiting", "stop looking out", "stop watching for that", "stop waiting for that", "stop watching for it",
       "stop waiting for it", "forget about that alert", "cancel the alert", "cancel that alert"}
LIST = {"what are you watching for", "what are you waiting for", "what are you looking out for"}


def understood(text: str) -> tuple[list[str], bool] | None:
    """The words to wait for, any of which will do, and whether they have to go away."""
    text = FILLER.sub("", CALLED.sub("", text.strip())).strip().rstrip(".!?").replace("’", "'")
    for pattern, gone in ASKS:
        if m := pattern.fullmatch(text):
            words = m["w"] or m["q"]
            quoted = re.fullmatch(r"[\"“](.+)[\"”]", words)
            if not quoted and (MEANT.match(words) or MORE.search(words)):
                return None
            words = quoted[1] if quoted else words
            any_of = [words] if quoted else re.split(r" or (?:it says )?", words)
            any_of = [re.sub(r"(?<=\d) ?per ?cent\b", "%", w).strip(" \"“”") for w in any_of]
            return (any_of, gone) if all(map(norm, any_of)) else None
    return None


def says(words: str, text: str) -> bool:
    return f" {norm(words)} " in f" {norm(text)} " and all(sign in text for sign in words if sign in "%$€£+#")


_SIZE = r"(?:[$€£] ?)?(?P<n>\d+(?:\.\d+)?) ?(?:%|per ?cent|dollars?|euros?|pounds?|bucks|degrees)?"
_WHAT = r"(?:the |my )?(?P<w>[^,;]+?)"
FOLLOWS = [(re.compile(_ASK + _WHAT + p + _HERE, re.I), how) for p, how in (
    (rf" (?:(?:goes|drops|falls|gets|is|sinks|dips) )?(?:down )?(?:to )?(?:below|under|less than|lower than) {_SIZE}", "below"),
    (rf" (?:(?:goes|rises|climbs|gets|is|jumps) )?(?:up )?(?:to )?(?:above|over|more than|higher than|past) {_SIZE}", "above"),
    (rf" (?:reaches|hits|gets to|is at|goes (?:up |down )?to|drops to|falls to|rises to) {_SIZE}", "at"),
    (r" (?:goes up|rises|increases|climbs)", "up"), (r" (?:goes down|drops|falls|decreases)", "down"), (r" (?:changes|is different|updates)", "changed"))]
VAGUE = re.compile(r"(?:it|this|that|something|anything|(?:the )?(?:screen|page|window|site|website|app|text|status|weather|time))", re.I)
AMOUNT = re.compile(r"(?<![\w:.,/])[-−]?(?:[$€£] ?)?\d+(?:[.,]\d+)*(?: ?[%€£]| [KMB]\b)?(?!\w|[:/.,]\d)")
PRICE = {"price", "cost"}


def amount(shown: str) -> float:
    """The number in "$1,234.50", "1.234,50 €" or "85%"."""
    digits = re.sub(r"[^\d.,]", "", shown)
    last = max(digits.rfind("."), digits.rfind(","))
    if last >= 0:
        one_kind = len(set(digits) & {".", ","}) == 1
        thousands = one_kind and (len(digits) - last == 4 and digits[:last] != "0" or digits.count(digits[last]) > 1)
        digits = re.sub(r"[.,]", "", digits) if thousands else re.sub(r"[.,]", "", digits[:last]) + "." + digits[last + 1:]
    return float(digits) * {"K": 1e3, "M": 1e6, "B": 1e9}.get(shown[-1], 1) * (-1 if shown[0] in "-−" else 1)


def beside(name: str, items: list) -> str | None:
    """The number that belongs to a name on the screen: on its line, to the right of it, below it or above it."""
    items = [i for i in items if i.kind != BAR and i.text]
    for named in (i for i in items if says(name, i.text)):
        at = re.search(r"\W+".join(map(re.escape, norm(name).split())), named.text, re.I)
        found = list(AMOUNT.finditer(named.text))
        if at and found:
            return min(found, key=lambda m: (m.start() < at.end(), abs(m.start() - at.end())))[0]
        near = []
        for i in items:
            if i is named or not (m := AMOUNT.search(i.text)) or len(i.text) > len(m[0]) + 6:
                continue
            right, down = (i.x - i.w / 2) - (named.x + named.w / 2), i.y - named.y
            tall = max(named.h, i.h, 1)
            if abs(down) < 0.6 * tall and -4 <= right < 60 * tall:
                near.append((0, right, m[0]))
            elif abs(i.x - named.x) < (i.w + named.w) / 2 and 0 < abs(down) < 3 * tall:
                near.append((1 if down > 0 else 2, abs(down), m[0]))
        if near:
            return min(near)[2]
    if norm(name) in PRICE:  # a shop shows it large, and doesn't write "price" next to it
        prices = [(i.h, m[0]) for i in items if (m := AMOUNT.search(i.text)) and re.search(r"[$€£]", m[0])]
        return max(prices, key=lambda p: p[0])[1] if prices else None
    return None


def follows(text: str) -> tuple[str, str, float | None] | None:
    """What number to follow, how it has to change, and up to where."""
    text = FILLER.sub("", CALLED.sub("", text.strip())).strip().rstrip(".!?").replace("’", "'")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    for pattern, how in FOLLOWS:
        if m := pattern.fullmatch(text):
            name = m["w"].strip(" \"“”")
            if not norm(name) or VAGUE.fullmatch(name) or MORE.search(name) or len(name.split()) > 5:
                return None
            return name, how, float(m["n"]) if "n" in m.groupdict() else None
    return None


class Lookout:
    SURE_S = 0.8   # a new number counts once it has been read like this for so long
    GONE_S = 1.5   # the text is read in parts, so words must be missing for this long
    MOST = 10

    def __init__(self, scene, tell):
        self.scene, self.tell = scene, tell   # tell(text) says it, or gives False when this is no time for it
        self._waits: list[dict] = []
        self._lock, self._thread = threading.Lock(), None

    def _seen(self, any_of) -> str | None:
        """Which of these words are on the screen."""
        texts = [self.scene.title or "", *(i.text for i in self.scene.items if i.kind != BAR)]
        return next((w for w in any_of if any(says(w, t) for t in texts)), None)

    def said(self, text: str) -> str | None:
        """Starts, ends or lists what is waited for. None if this was about something else."""
        said = plain(CALLED.sub("", text.strip()))
        if said in LIST:
            with self._lock:
                names = [self._name(w) for w in self._waits]
            return f"I'm watching for {', '.join(names)}." if names else "I'm not watching for anything."
        if said in END:
            return "I'm no longer watching for that." if self.clear() else "I'm not watching for anything."
        if not (asked := understood(text)):
            return self._follow(*number) if (number := follows(text)) else None
        any_of, gone = asked
        seen = self._seen(any_of)
        if gone and not seen:
            return f"I don't see {self._list(any_of)} on the screen now."
        if seen and not gone:
            return f"“{seen}” is on the screen already."
        if full := self._add({"any": any_of, "gone": gone, "missing": None}):
            return full
        return (f"I'll tell you when {self._list(any_of)} {'is gone' if gone else 'shows up'}, "
                "as long as my bar is open. Claude isn't needed for this.")

    def _add(self, wait) -> str | None:
        with self._lock:
            if len(self._waits) >= self.MOST:
                return f"I can watch for {self.MOST} things at a time. Say “stop watching” to start over."
            self._waits.append(wait)
            if not self._thread:
                self._thread = threading.Thread(target=self._watch, daemon=True)
                self._thread.start()
        return None

    def _follow(self, name: str, how: str, limit: float | None) -> str | None:
        """Follows a number. None if there is none with this name on the screen, so that Claude can look."""
        shown = beside(name, self.scene.items)
        if shown is None:
            return None
        wait = {"number": name, "how": how, "limit": limit, "was": shown, "new": None, "since": 0.0}
        if limit is not None and self._reached(wait, shown):
            return f"“{name}” is {shown} already."
        return self._add(wait) or (f"“{name}” is {shown} now. I'll tell you when it {self._until(wait)}, "
                                   "as long as my bar is open. Claude isn't needed for this.")

    @staticmethod
    def _until(wait) -> str:
        limit = wait["limit"] and f"{wait['limit']:,.2f}".rstrip("0").rstrip(".") or "0"
        return {"below": f"is below {limit}", "above": f"is above {limit}", "at": f"reaches {limit}", "up": "goes up", "down": "goes down"}.get(wait["how"], "changes")

    @staticmethod
    def _reached(wait, shown: str) -> bool:
        now, was, how, limit = amount(shown), amount(wait["was"]), wait["how"], wait["limit"]
        if how == "at":  # it can jump past it between two looks
            return now >= limit if was < limit else now <= limit
        return {"below": lambda: now < limit, "above": lambda: now > limit, "up": lambda: now > was, "down": lambda: now < was}.get(how, lambda: now != was)()

    def _number_news(self, wait, now) -> str | None:
        shown = beside(wait["number"], self.scene.items)
        if shown is None or not self._reached(wait, shown):
            wait["new"] = None
        elif wait["new"] is None or amount(shown) != amount(wait["new"]):
            wait["new"], wait["since"] = shown, now
        elif now - wait["since"] >= self.SURE_S:
            return f"“{wait['number']}” went from {wait['was']} to {shown}."
        return None

    @staticmethod
    def _list(any_of) -> str:
        return " or ".join(f"“{w}”" for w in any_of)

    def _name(self, wait) -> str:
        if "number" in wait:
            return f"“{wait['number']}” until it {self._until(wait)}"
        return self._list(wait["any"]) + (" to go away" if wait["gone"] else "")

    def clear(self) -> bool:
        """Ends all waiting. Whether there was any."""
        with self._lock:
            had, self._waits = bool(self._waits), []
        return had

    def _news(self, wait, now) -> str | None:
        if "number" in wait:
            return self._number_news(wait, now)
        seen = self._seen(wait["any"])
        if not wait["gone"]:
            return seen and f"“{seen}” is on the screen now."
        # An empty screen means that it can't be read, for instance while it is locked.
        if seen or not self.scene.items:
            wait["missing"] = None
        elif wait["missing"] is None:
            wait["missing"] = now
        elif now - wait["missing"] >= self.GONE_S:
            return f"{self._list(wait['any'])} is gone from the screen."
        return None

    def _watch(self):
        while True:
            with self.scene.changed:
                self.scene.changed.wait(0.25)
            with self._lock:
                if not self._waits:
                    self._thread = None
                    return
                waits = list(self._waits)
            for wait in waits:
                if (news := self._news(wait, time.monotonic())) and wait in self._waits and self.tell(news) is not False:
                    with self._lock:
                        self._waits = [w for w in self._waits if w is not wait]
