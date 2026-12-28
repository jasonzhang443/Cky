"""Waits for words to appear on the screen, or to go away, and says so. For "tell me when it says Done".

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


class Lookout:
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
            return None
        any_of, gone = asked
        seen = self._seen(any_of)
        if gone and not seen:
            return f"I don't see {self._list(any_of)} on the screen now."
        if seen and not gone:
            return f"“{seen}” is on the screen already."
        with self._lock:
            if len(self._waits) >= self.MOST:
                return f"I can watch for {self.MOST} things at a time. Say “stop watching” to start over."
            self._waits.append({"any": any_of, "gone": gone, "missing": None})
            if not self._thread:
                self._thread = threading.Thread(target=self._watch, daemon=True)
                self._thread.start()
        return (f"I'll tell you when {self._list(any_of)} {'is gone' if gone else 'shows up'}, "
                "as long as my bar is open. Claude isn't needed for this.")

    @staticmethod
    def _list(any_of) -> str:
        return " or ".join(f"“{w}”" for w in any_of)

    def _name(self, wait) -> str:
        return self._list(wait["any"]) + (" to go away" if wait["gone"] else "")

    def clear(self) -> bool:
        """Ends all waiting. Whether there was any."""
        with self._lock:
            had, self._waits = bool(self._waits), []
        return had

    def _news(self, wait, now) -> str | None:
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
