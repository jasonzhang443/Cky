"""Timers and reminders: "set a timer for 10 minutes", "remind me at 3 pm to call Ada". They run on this computer, without
Claude, and are kept in a small file, so that they are still there after a restart."""
import json
import re
import threading
import time
from datetime import datetime, timedelta

from .commands import CALLED, FILLER
from .numbers import number

UNITS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600, "day": 86400}
_N = r"(?:\d+(?:\.\d+)?|half an?|a quarter of an?|an?|one|(?:twenty|thirty|forty|fifty|sixty|ninety)(?:[ -]\w+)?|\w+?)"
_ONE = rf"{_N}(?: and a half)?[ -](?:{'|'.join(UNITS)})s?(?: and a half)?"
FOR = rf"(?P<for>{_ONE}(?:(?:,| and|, and)? {_ONE})*)"
AT = (r"(?P<day>today |tomorrow |tonight )?(?:at |by )?(?P<at>noon|midnight|(?:half past |(?:a )?quarter (?:past|to) )?(?:\d{1,2}(?::\d\d)?|"
      r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)(?: o'?clock)?(?: ?[ap]m| in the (?:morning|afternoon|evening)| at night)?)"
      r"(?P<later> today| tomorrow| tonight)?")
WHAT = r"(?:to|that|about|of) (?P<what>.+?)"
ASKS = [re.compile(p, re.I) for p in (
    rf"(?:(?:set|start|make|create|begin|give me|put on|run|i need) )?(?:me )?(?:a |an |the |my )?(?:new )?(?P<kind>timer|countdown|alarm)(?: for| of| in)? {FOR}(?: (?:for|called|named) (?:the |my )?(?P<what>.+?))?",
    rf"(?:(?:set|start|make|create|begin|give me|put on|run|i need) )?(?:me )?(?:a |an |the |my )?{FOR}[ -](?P<kind>timer|countdown)(?: (?:for|called|named) (?:the |my )?(?P<what>.+?))?",
    rf"(?:set|start|make|create) (?:me )?(?:an |the |my )?alarm (?:for |at )?{AT}(?: (?:for|to) (?P<what>.+?))?",
    rf"(?:remind|tell|alert) me in {FOR} {WHAT}", rf"remind me {WHAT} in {FOR}", rf"remind me in {FOR}", rf"wake me(?: up)? in {FOR}",
    rf"remind me {AT} {WHAT}", rf"remind me {WHAT} (?=at |tomorrow |today |tonight ){AT}",
    rf"remind me {AT}", rf"wake me(?: up)? {AT}")]
LEFT = re.compile(r"(?:how (?:much time|long|many minutes)(?: is| are|'s)? (?:left|remaining|to go|do i have(?: left)?)(?: (?:on|for|in) (?:the|my) .*)?"
                  r"|(?:what|which)(?: are| is|'s)? (?:my |the )?(?:timers?|reminders?|alarms?)(?: (?:are |is )?(?:running|set|on|left|do i have))?"
                  r"|(?:show|list|tell)(?: me)? (?:my|the|all) (?:timers|reminders|alarms)|(?:do i have|are there) any (?:timers|reminders|alarms).*)")
END = re.compile(r"(?:cancel|stop|delete|remove|clear|turn off|forget|end) (?P<all>all )?(?:of )?(?:the |my |that |this )?(?:(?P<which>.+?) )?"
                 r"(?P<kind>timer|reminder|alarm|countdown)(?P<s>s)?(?: (?:for|to|about) (?:the |my )?(?P<about>.+))?")


def seconds(words: str) -> float | None:
    """"an hour and 20 minutes" in seconds."""
    total = 0.0
    for m in re.finditer(rf"(?P<n>{_N})(?P<half> and a half)?[ -](?P<unit>{'|'.join(UNITS)})s?(?P<too> and a half)?(?=$|[ ,])", words):
        n = m["n"]
        size = 0.5 if n.startswith("half") else 0.25 if n.startswith("a quarter") else 1 if n in ("a", "an") else \
            float(n) if n[0].isdigit() else number(n)
        if not size:
            return None
        total += (size + 0.5 * bool(m["half"] or m["too"])) * UNITS[m["unit"]]
    return total or None


def clock(m: dict, now: datetime) -> datetime | None:
    """The next time that the clock shows this."""
    said, day = m["at"], (m["day"] or m["later"]).strip()
    fixed = {"noon": 12, "midnight": 24}.get(said)
    if fixed:
        hour, minute, half_day = fixed, 0, False
    else:
        t = re.search(r"(?P<part>half past |(?:a )?quarter (?:past|to) )?(?P<h>\d{1,2}|[a-z]+)(?::(?P<m>\d\d))?(?: o'?clock)?(?: ?(?P<when>[ap]m|in the \w+|at night))?$", said)
        hour, minute = number(t["h"]) if t["h"] != "0" else 0, int(t["m"] or 0)
        if hour is None or hour > 23 or minute > 59:
            return None
        part, when = t["part"] or "", t["when"] or ("at night" if day == "tonight" else "")
        half_day = not when and 0 < hour <= 12 and not (t["m"] and len(t["h"]) == 2 and t["h"][0] == "0")
        if when and hour <= 12:
            hour = hour % 12 + (12 if when in ("pm", "in the afternoon", "in the evening", "at night") else 0)
            if when == "at night" and hour < 18:  # one at night is after midnight
                hour = hour - 12 + (24 if hour == 12 or now.hour >= 6 else 0)
        minute += 30 if part.startswith("half") else 15 if "past" in part else -15 if part else 0
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    at = start + timedelta(hours=hour, minutes=minute)
    if day == "tomorrow":
        # Without "am" or "pm", it is the one at which people are awake.
        return at + timedelta(days=1, hours=12 if half_day and hour < 7 else 0)
    if half_day and hour == 12:
        at -= timedelta(hours=12)
    while at <= now:
        at += timedelta(hours=12 if half_day else 24)
    return at if day not in ("today",) or at.date() == now.date() else None


def spoken(s: float) -> str:
    """How long that is, in words, and no finer than anyone needs."""
    s = max(1, round(s))
    if s >= 600:
        s = round(s / 60) * 60
    parts = [(s // 86400, "day"), (s % 86400 // 3600, "hour"), (s % 3600 // 60, "minute"), (s % 60, "second")]
    said = [f"{n} {unit}{'' if n == 1 else 's'}" for n, unit in parts if n][:2]
    return " and ".join(said)


def shown(at: datetime, now: datetime) -> str:
    day = "" if at.date() == now.date() else " tomorrow" if at.date() == now.date() + timedelta(days=1) else f" on {at:%A}"
    return f"{at.hour % 12 or 12}:{at.minute:02d} {'AM' if at.hour < 12 else 'PM'}{day}"


def _yours(what: str) -> str:
    """"call my mother", as it is said back to the person."""
    return re.sub(r"\b(?:my|me|i|i'm|mine)\b", lambda m: {"my": "your", "me": "you", "i": "you", "i'm": "you're", "mine": "yours"}[m[0].lower()], what, flags=re.I)


class Timers:
    MOST, LONGEST_S = 30, 14 * 86400

    def __init__(self, path, tell, now=time.time):
        self.path, self.tell, self.now = path, tell, now  # tell(text) says it, or gives False when this is no time for it
        self._lock, self._wake = threading.Lock(), threading.Event()
        self._all: list[dict] = self._load()
        self._thread = None
        if self._all:
            self._start()

    def _load(self) -> list[dict]:
        try:
            read = json.loads(self.path.read_text("utf-8"))
            return [{"at": float(t["at"]), "what": str(t["what"]), "kind": "timer" if t["kind"] == "timer" else "reminder"} for t in read][:self.MOST]
        except (OSError, ValueError, KeyError, TypeError):
            return []

    def _save(self):
        try:
            new = self.path.with_suffix(".new")
            new.write_text(json.dumps(self._all), "utf-8")
            new.replace(self.path)
        except OSError:
            pass  # it still runs, only not past a restart

    def _start(self):
        if not self._thread:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def said(self, text: str) -> str | None:
        """Sets, lists or ends them. None if this was about something else."""
        text = FILLER.sub("", CALLED.sub("", text.strip())).strip().rstrip(".!?,").replace("’", "'")
        text = re.sub(r",? please$", "", re.sub(r"\b([ap])\.? ?m\b\.?", r"\1m", text, flags=re.I), flags=re.I)
        low = re.sub(r"\s+", " ", text.lower())
        if LEFT.fullmatch(low):
            return self._list(low)
        if m := END.fullmatch(low):
            return self._end(m)
        now = datetime.fromtimestamp(self.now())
        for ask in ASKS:
            if m := ask.fullmatch(re.sub(r"\s+", " ", text)):
                parts = {k: v for k, v in m.groupdict().items() if v}
                if "for" in parts:
                    lasts = seconds(parts["for"].lower())
                    at = lasts and now + timedelta(seconds=lasts)
                else:
                    at = clock({k: (v or "").lower() for k, v in m.groupdict().items()}, now)
                if at:
                    kind = "timer" if parts.get("kind", "").lower() in ("timer", "countdown") else "reminder"
                    return self._set(at, now, parts.get("what", "").strip(), kind, "for" in parts)
        return None

    def _set(self, at: datetime, now: datetime, what: str, kind: str, lasts: bool) -> str:
        if (at - now).total_seconds() > self.LONGEST_S:
            return "I can remind you of things in the next two weeks. For later ones, a calendar is better."
        with self._lock:
            if len(self._all) >= self.MOST:
                return f"I can keep {self.MOST} timers and reminders. Say “cancel all timers” to start over."
            self._all.append({"at": at.timestamp(), "what": what, "kind": kind})
            self._save()
            self._start()
        self._wake.set()
        length = spoken((at - now).total_seconds())
        if kind == "timer":
            return f"{'Timer' if not what else f'Timer for {what}'}: {length}, until {shown(at, now)}."
        return f"I'll remind you{f' to {_yours(what)}' if what else ''} {f'in {length}, ' if lasts else ''}at {shown(at, now)}."

    def _name(self, t) -> str:
        return f"{t['kind']}{(' for ' if t['kind'] == 'timer' else ' to ') + _yours(t['what']) if t['what'] else ''}"

    def _list(self, low: str) -> str:
        now = datetime.fromtimestamp(self.now())
        with self._lock:
            mine = sorted(self._all, key=lambda t: t["at"])
        if not mine:
            return "No timers or reminders are set."
        told = [f"{(name := self._name(t))[0].upper()}{name[1:]}: {spoken(t['at'] - now.timestamp())} left, until {shown(datetime.fromtimestamp(t['at']), now)}." for t in mine[:5]]
        return " ".join(told) + (f" And {len(mine) - 5} more." if len(mine) > 5 else "")

    def _end(self, m: re.Match) -> str | None:
        kind = "timer" if m["kind"] in ("timer", "countdown") else "reminder"
        words = (m["which"] or m["about"] or "").strip()
        with self._lock:
            mine = [t for t in self._all if t["kind"] == kind or not words and not any(t["kind"] == kind for t in self._all)]
            if words and words not in ("last", "next"):
                mine = [t for t in mine if words in t["what"].lower() or seconds(words) is not None and abs(t["at"] - self.now() - seconds(words)) < 60]
            if not mine:
                return "No timer or reminder like that is set." if self._all or m["kind"] != "alarm" else None
            gone = mine if m["all"] or m["s"] else [min(mine, key=lambda t: t["at"])] if words == "next" else mine[-1:]
            self._all = [t for t in self._all if not any(t is g for g in gone)]
            self._save()
        self._wake.set()
        return f"I cancelled the {self._name(gone[0])}." if len(gone) == 1 else f"I cancelled {len(gone)} {kind}s."

    def _run(self):
        while True:
            with self._lock:
                if not self._all:
                    self._thread = None
                    return
                first = min(t["at"] for t in self._all)
                due = sorted((t for t in self._all if t["at"] <= self.now()), key=lambda t: t["at"])
            if not due:
                # Looked at twice a second, because the computer may sleep, or its clock may change.
                self._wake.wait(max(0.01, min(0.5, first - self.now())))
                self._wake.clear()
            elif self.tell(" ".join(map(self._news, due))) is False:
                time.sleep(0.5)
            else:
                with self._lock:
                    self._all = [t for t in self._all if not any(t is d for d in due)]
                    self._save()

    def _news(self, t: dict) -> str:
        what = _yours(t["what"])
        text = (f"Time's up{f' for {what}' if what else ''}." if t["kind"] == "timer" else f"Reminder: {what}." if what else "This is your reminder.")
        if self.now() - t["at"] > 60:
            at = datetime.fromtimestamp(t["at"])
            text += f" That was due at {shown(at, at)}, when I wasn't running or the computer was asleep."
        return text
