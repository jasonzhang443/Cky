"""Small things that need no Claude: a stopwatch ("Start a stopwatch", "How long has it been?") and leaving it to chance
("Flip a coin", "Roll two dice", "Pick a number between 1 and 50", "Choose between pizza, sushi and soup")."""
import random
import re
import time

START = re.compile(r"(?:start|begin|run) (?:the |my |a |another |a new )?stop ?watch|stop ?watch|(?:start|begin) timing(?: me| this)?|time (?:me|this)")
RESTART = re.compile(r"(?:restart|reset) (?:the |my )?stop ?watch|start (?:the |my )?stop ?watch (?:again|over)")
HOW_LONG = re.compile(r"how long (?:has it been|was that|did (?:that|it) take|have i been (?:at it|going|timing))|(?:what(?:'s| is| does) |check |show me |read )(?:the |my )?stop ?watch(?: say| at)?|(?:lap|lap time)|how much time has (?:passed|gone by)")
STOP = re.compile(r"(?:stop|end|pause) (?:the |my )?stop ?watch|stop timing(?: me| this)?")
RESUME = re.compile(r"(?:resume|continue) (?:the |my )?stop ?watch")
COIN = re.compile(r"(?:flip|toss|throw) a coin(?: for me)?|heads or tails")
DICE = re.compile(r"(?:roll|throw) (?:a|the|(?P<n>\d+)) (?:(?P<sides>\d+)[- ]sided )?(?:die|dice)(?: for me)?")
NUMBER = re.compile(r"(?:pick|choose|give me|say|think of) (?:a |any )?(?:random )?number(?: (?:between|from) (?P<a>\d+) (?:and|to) (?P<b>\d+))?|random number(?: (?:between|from) (?P<a2>\d+) (?:and|to) (?P<b2>\d+))?")
CHOOSE = re.compile(r"(?:choose|pick|decide)(?: for me)?(?: one)?(?: of| from|:)? (?P<between>between )?(?P<what>.+)")


def length(s: float) -> str:
    """How long that is, to the tenth of a second in the first minute."""
    if s < 60:
        return f"{s:.1f} seconds"
    s = round(s)
    parts = [(s // 3600, "hour"), (s % 3600 // 60, "minute"), (s % 60, "second")]
    return " and ".join(f"{n} {unit}{'' if n == 1 else 's'}" for n, unit in parts if n)


class Stopwatch:
    def __init__(self, now=time.time):  # time.time goes on while the computer sleeps
        self.now, self._began, self._before = now, None, 0.0

    def said(self, low: str) -> str | None:
        ran = self._before + (max(0.0, self.now() - self._began) if self._began is not None else 0.0)
        if RESTART.fullmatch(low) or START.fullmatch(low):
            again = self._began is not None
            self._began, self._before = self.now(), 0.0
            return (f"It was at {length(ran)}. " if again else "") + "The stopwatch is running. Say “how long has it been” or “stop the stopwatch”."
        if self._began is None and not self._before:
            return "The stopwatch isn't running." if STOP.fullmatch(low) or RESUME.fullmatch(low) else None
        if HOW_LONG.fullmatch(low):
            return f"{length(ran)}.".capitalize() if self._began is not None else f"It stopped at {length(ran)}."
        if STOP.fullmatch(low):
            self._began, self._before = None, ran
            return f"Stopped at {length(ran)}."
        if RESUME.fullmatch(low) and self._began is None:
            self._began = self.now()
            return f"It goes on from {length(ran)}."
        return None


def said(low: str, keep, words: str = "", pick=random.SystemRandom()) -> str | None:
    """low has its numbers as digits, words is what was said. keep(n) remembers a number, for "type the answer"."""
    if COIN.fullmatch(low):
        return pick.choice(("Heads.", "Tails."))
    if m := DICE.fullmatch(low):
        count, sides = int(m["n"] or 1), int(m["sides"] or 6)
        if m["n"] is None and " dice" in low:
            count = 2
        if not (1 <= count <= 20 and 2 <= sides <= 1000):
            return None
        rolled = [pick.randint(1, sides) for _ in range(count)]
        keep(sum(rolled))
        return f"{rolled[0]}." if count == 1 else f"{', '.join(map(str, rolled[:-1]))} and {rolled[-1]}, {sum(rolled)} together."
    if m := NUMBER.fullmatch(low):
        a, b = int(m["a"] or m["a2"] or 1), int(m["b"] or m["b2"] or 100)
        n = pick.randint(min(a, b), max(a, b))
        keep(n)
        return f"{n:,}."
    if m := CHOOSE.fullmatch(words or low):
        ways = [w.strip() for w in re.split(r",? (?:or|and) |, " if m["between"] else r",? or |, (?=.* or )", m["what"]) if w.strip()]
        if len(ways) > 1 and (m["between"] or " or " in m["what"]) and max(map(len, ways)) < 40:
            return f"{(one := pick.choice(ways))[0].upper()}{one[1:]}."
    return None
