"""Answers that need no Claude: sums, units, the time here and elsewhere, and dates. "What's 15% of 240?", "10 miles in kilometers", "how many days until
Friday?". After a sum, "times 3" goes on with the result, and "type the answer" writes it where the person is writing."""
import math
import re
import time
from datetime import date, datetime, timedelta
from fractions import Fraction

from . import chance, clocks
from .commands import CALLED, FILLER
from .numbers import number

BIG = {"hundred": 100, "thousand": 1000, "million": 10 ** 6, "billion": 10 ** 9}
PARTS = {"half": Fraction(1, 2), "a third": Fraction(1, 3), "a quarter": Fraction(1, 4), "a fifth": Fraction(1, 5), "a tenth": Fraction(1, 10),
         "two thirds": Fraction(2, 3), "three quarters": Fraction(3, 4), "double": Fraction(2), "twice": Fraction(2), "triple": Fraction(3)}
SAID = [(re.compile(p), sign) for p, sign in (
    (r"\bmultiplied by\b|\btimes\b|×|(?<=\d) ?x ?(?=\d)", "*"), (r"\bdivided by\b|\bover\b|÷", "/"), (r"\bplus\b|\band\b(?= \d)", "+"), (r"\bminus\b|–|−|\bless\b", "-"),
    (r"\bto the power of\b|\bto the\b(?= \d+(?:th|nd|rd|st)?\b)|\*\*", "^"), (r"\bsquared\b", "^2"), (r"\bcubed\b", "^3"),
    (r"\b(?:the )?square root of\b|√", "sqrt"), (r" ?\bper ?cent\b", "%"), (r"(?<=\^) ?(\d+)(?:th|nd|rd|st)\b", r"\1"))]
ASKING = re.compile(r"^(?:what(?:'s| is| are| does| do)|how much (?:is|are)|calculate|compute|work out|solve|and what(?:'s| is))\s+(?:the (?:result|sum) of )?", re.I)
TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?|\.\d+)|(sqrt|[-+*/^()%]|of\b))")

# Each kind of unit: how much of the first one there is in it.
_K = {
    "length": {"m meter metre": 1, "km kilometer kilometre": 1000, "cm centimeter centimetre": Fraction(1, 100), "mm millimeter millimetre": Fraction(1, 1000),
               "mi mile": Fraction(1609344, 1000), "yd yard": Fraction(9144, 10000), "ft foot feet": Fraction(3048, 10000), "inch inches": Fraction(254, 10000)},
    "weight": {"g gram": 1, "kg kilo kilogram": 1000, "mg milligram": Fraction(1, 1000), "lb lbs pound": Fraction(45359237, 100000), "oz ounce": Fraction(45359237, 1600000),
               "ton tonne": 10 ** 6, "stone": Fraction(45359237 * 14, 100000)},
    "volume": {"l liter litre": 1, "ml milliliter millilitre": Fraction(1, 1000), "gallon": Fraction(3785411784, 10 ** 9), "quart": Fraction(946352946, 10 ** 9),
               "pint": Fraction(473176473, 10 ** 9), "cup": Fraction(2365882365, 10 ** 10), "tablespoon tbsp": Fraction(147867648, 10 ** 10), "teaspoon tsp": Fraction(49289216, 10 ** 10)},
    "time": {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800},
    "speed": {"km/h kph kmh": 1, "mph": Fraction(1609344, 10 ** 6), "m/s": Fraction(36, 10), "knot": Fraction(1852, 1000)},
    "data": {"kb kilobyte": 1000, "mb megabyte": 10 ** 6, "gb gigabyte": 10 ** 9, "tb terabyte": 10 ** 12, "byte": 1},
    "area": {"square meter|square metre": 1, "square foot|square feet": Fraction(9290304, 10 ** 8), "acre": Fraction(40468564224, 10 ** 7), "hectare": 10 ** 4}}
UNITS = {name: (kind, size) for kind, units in _K.items() for names, size in units.items() for name in (names.split("|") if "|" in names else names.split())}
UNITS |= {"kilometers per hour": UNITS["km/h"], "kilometres per hour": UNITS["km/h"], "miles per hour": UNITS["mph"], "meters per second": UNITS["m/s"]}
HEAT = {"f": "F", "fahrenheit": "F", "degrees fahrenheit": "F", "c": "C", "celsius": "C", "degrees celsius": "C", "centigrade": "C"}
_NUM = r"(?P<n>-?\d+(?:\.\d+)?|an?|one|half an?)"
CONVERT = [re.compile(p) for p in (rf"(?:convert |change |turn )?{_NUM} ?(?P<a>[a-z/° ]+?) (?:in|to|into|as) (?P<b>[a-z/ ]+)",
                                   rf"how (?:many|much) (?P<b>[a-z/ ]+?) (?:is|are|are there in|are in|in|make|is in|make up) {_NUM} ?(?P<a>[a-z/° ]+)")]
MONTHS = {m.lower(): n for n, names in enumerate(("January Jan", "February Feb", "March Mar", "April Apr", "May", "June Jun", "July Jul", "August Aug",
                                                  "September Sep Sept", "October Oct", "November Nov", "December Dec"), 1) for m in names.split()}
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
NAMED = {"christmas": (12, 25), "christmas day": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new year's": (1, 1), "new years": (1, 1),
         "new year's day": (1, 1), "new year's eve": (12, 31), "halloween": (10, 31), "valentine's day": (2, 14)}
TYPE = re.compile(r"(?:type|write|enter|put|insert) (?:down )?(?:the |that |your )?(?:answer|result|number|sum)(?: (?:here|in|there|down))?", re.I)


class Wrong(Exception):
    """What keeps a sum from having an answer, told to the person as it is."""


def figures(text: str) -> str:
    """Numbers in words as digits: "twenty five", "two hundred", "3 million"."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"(?<![\w.])[$€£](?=\d)", "", text)

    def words(m):
        n = number(m[0].replace("-", " "))
        return str(n) if n and m[0] not in ("to", "too", "for", "won", "ate") else m[0]
    tens = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
    ones = "one|two|three|four|five|six|seven|eight|nine"
    text = re.sub(rf"\b(?:(?:{tens})(?:[ -](?:{ones}))?|{ones}|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)\b", words, text)

    def size(m):
        return str(Fraction(m[1] if m[1] not in ("a",) else "1") * BIG[m[2]]) if m[1] else m[0]
    for _ in range(2):
        text = re.sub(r"\b(\d+(?:\.\d+)?|a) (hundred|thousand|million|billion)\b(?! ?/)", size, text)
        text = re.sub(r"\b(\d+00) (?:and )?(\d{1,2})\b", lambda m: str(int(m[1]) + int(m[2])), text)
        text = re.sub(r"\b(\d+000) (?:and )?(\d{1,3})\b", lambda m: str(int(m[1]) + int(m[2])), text)
    return text


class _Sum:
    """Works out a written sum, exactly. In "200 + 10%", the percent are of what stands before."""

    def __init__(self, text: str):
        self.tokens, at = [], 0
        text = text.strip()
        while at < len(text):
            m = TOKEN.match(text, at)
            if not m:
                raise ValueError(text[at:])
            self.tokens.append(Fraction(m[1]) if m[1] else m[2])
            at = m.end()
        self.at = 0

    def next(self, *wanted):
        if self.at < len(self.tokens) and self.tokens[self.at] in wanted:
            self.at += 1
            return self.tokens[self.at - 1]
        return None

    def work_out(self) -> Fraction:
        out = self.plus()
        if self.at < len(self.tokens):
            raise ValueError("more than a sum")
        return out

    def plus(self) -> Fraction:
        out = self.times()[0]
        while sign := self.next("+", "-"):
            more, percent = self.times()
            more = out * more if percent else more
            out = out + more if sign == "+" else out - more
        return out

    def times(self) -> tuple[Fraction, bool]:
        out, percent = self.power()
        while sign := self.next("*", "/", "of"):
            more, _ = self.power()
            if sign == "of" and not percent:
                raise ValueError("3 of 5 is no sum")
            percent = False
            if sign == "/":
                if not more:
                    raise Wrong("Nothing can be divided by zero.")
                out /= more
            else:
                out *= more
        return out, percent

    def power(self) -> tuple[Fraction, bool]:
        if self.next("-"):
            out, percent = self.power()
            return -out, percent
        if self.next("sqrt"):
            of = self.power()[0]
            if of < 0:
                raise Wrong("A number below zero has no square root.")
            root = Fraction(math.isqrt(of.numerator), math.isqrt(of.denominator))
            return (root if root * root == of else Fraction(math.sqrt(of))), False
        if self.next("("):
            out = self.plus()
            if not self.next(")"):
                raise ValueError("a bracket is open")
        elif self.at < len(self.tokens) and isinstance(self.tokens[self.at], Fraction):
            out = self.tokens[self.at]
            self.at += 1
        else:
            raise ValueError("no number")
        if self.next("^"):
            up = self.power()[0]
            if up.denominator != 1 or abs(up) > 64 or abs(out) > 10 ** 9 or not out and up < 0:
                raise ValueError("too large")
            out **= int(up)
        percent = bool(self.next("%"))
        return (out / 100 if percent else out), percent


def shown(n: Fraction, places: int = 4, commas: bool = True) -> str:
    """The number as people write it, no finer than is of use."""
    if n.denominator != 1:
        if abs(n) < 1 and n:
            places = max(places, 3 - math.floor(math.log10(abs(n))))
        n = round(n, places)
    if n.denominator == 1:
        return f"{int(n):,}" if commas else str(int(n))
    digits = f"{float(n):,.{places}f}" if commas else f"{float(n):.{places}f}"
    return digits.rstrip("0").rstrip(".")


def _said(n: Fraction, places: int = 4) -> str:
    return ("" if Fraction(shown(n, places, False)) == n else "about ") + shown(n, places)


def _unit(name: str):
    name = name.strip(" °")
    for form in (name, name.removesuffix("s"), name.removesuffix("es"), re.sub(r"s\b", "", name, count=1)):
        if form in HEAT or form in UNITS:
            return form
    return None


def _day(words: str, today: date) -> date | None:
    """The next day that is called this."""
    words = re.sub(r"^(?:the|next|this|on) ", "", words.strip())
    if words in ("today", "tomorrow"):
        return today + timedelta(days=words == "tomorrow")
    if words in DAYS:
        return today + timedelta(days=(DAYS.index(words) - today.weekday() - 1) % 7 + 1)
    m = re.fullmatch(rf"(?:(?P<m>{'|'.join(MONTHS)})\.? (?:the )?(?P<d>\d{{1,2}})(?:st|nd|rd|th)?|(?P<d2>\d{{1,2}})(?:st|nd|rd|th)? (?:of )?(?P<m2>{'|'.join(MONTHS)}))(?:,? (?P<y>\d{{4}}))?", words)
    month, day, year = (MONTHS[m["m"] or m["m2"]], int(m["d"] or m["d2"]), m["y"]) if m else (*NAMED.get(words, (0, 0)), None)
    for y in [int(year)] if year else range(today.year, today.year + 9) if month else []:
        try:
            if (found := date(y, month, day)) >= today or year:
                return found
        except ValueError:
            continue  # 29 February comes only now and then
    return None


def _full(d: date, today: date) -> str:
    return f"{d:%A}, {d:%B} {d.day}" + ("" if d.year == today.year else f", {d.year}")


class Quick:
    GO_ON_S = 120  # how long "times 3" and "type the answer" still mean the last result

    def __init__(self, now=datetime.now):
        self.now, self._last, self._at = now, None, 0.0
        self.watch = chance.Stopwatch()

    @property
    def last(self) -> Fraction | None:
        return self._last if time.monotonic() - self._at < self.GO_ON_S else None

    def keep(self, n: Fraction):
        self._last, self._at = n, time.monotonic()

    def said(self, text: str) -> str | None:
        """The answer, or None if this is not surely such a question."""
        text = FILLER.sub("", CALLED.sub("", text.strip())).strip().rstrip("?!.=, ").replace("’", "'")
        low = re.sub(r",? please$", "", re.sub(r"\s+", " ", text.lower()))
        low = re.sub(r"^(?:tell me|do you know|show me) (?=what|how)", "", low)
        if len(low) > 120:
            return None
        words = re.sub(r"\s+", " ", text)  # as they were said, for "choose between Rome and Paris"
        words = words[:1].lower() + words[1:]
        if done := self.watch.said(low) or chance.said(figures(low), lambda n: self.keep(Fraction(n)), words):
            return done
        return self._dates(low) or clocks.said(figures(low), self.now()) or self._units(low) or self.sums(low)

    def steps(self, text: str) -> list[dict] | None:
        """Typing the last result, if that was asked."""
        text = FILLER.sub("", CALLED.sub("", text.strip())).strip().rstrip(".!")
        return [{"do": "type", "text": shown(self.last, commas=False)}] if self.last is not None and TYPE.fullmatch(text) else None

    def sums(self, low: str) -> str | None:
        asked = ASKING.match(low)
        low = figures(ASKING.sub("", low))
        if m := re.fullmatch(r"(?:an? )?(\d+(?:\.\d+)?) ?(?:%|per ?cent) tip (?:on|for|of) (?:an? )?(\d+(?:\.\d+)?)(?: dollars| euros| pounds)?", low):
            tip = Fraction(m[1]) / 100 * Fraction(m[2])
            self.keep(tip)
            return f"The tip is {_said(tip, 2)}, so {_said(tip + Fraction(m[2]), 2)} in all."
        if m := re.fullmatch(r"(?:what |which )?per ?cent(?:age)? of (\d+(?:\.\d+)?) is (\d+(?:\.\d+)?)|(\d+(?:\.\d+)?) (?:is |as )?(?:what|a|which) per ?cent(?:age)? of (\d+(?:\.\d+)?)", low):
            part, whole = (Fraction(m[2]), Fraction(m[1])) if m[1] else (Fraction(m[3]), Fraction(m[4]))
            if not whole:
                return None
            self.keep(part / whole * 100)
            return f"{shown(part)} is {_said(part / whole * 100, 2)}% of {shown(whole)}."
        low = re.sub(r"\b(\d+(?:\.\d+)?) (?:split|divided) (?:into )?(\d+) ways\b", r"\1 / \2", low)
        for words, part in PARTS.items():
            low = re.sub(rf"^{words}(?: of)? (?=\d)", f"({part}) * ", low)
        worded = re.search(r"\d(?: (?:plus|minus|times|divided by|multiplied by) |.* / )\(?\d", low)
        for pattern, sign in SAID:
            low = pattern.sub(sign, low)
        going_on = re.match(r"\s*[-+*/^]", low) and self.last is not None
        if going_on:
            low = f"({self.last}) {low}"
        signs = re.findall(r"sqrt|\bof\b|[-+*/^%]", low)
        plain = re.fullmatch(r"\s*\d+[-/]\d+(?:[-/]\d+)?\s*", low)  # "24/7" and "10-12" are rarely sums
        if not signs or not re.search(r"\d", low) or not (asked or going_on or worded or set(signs) - {"-", "/"}) or plain or signs == ["%"]:
            return None
        try:
            n = _Sum(low).work_out()
        except Wrong as e:
            return str(e)
        except ValueError:
            return None
        if abs(n) >= 10 ** 15:
            return None
        self.keep(n)
        written = re.sub(r" ?([*/+]) ?", r" \1 ", low).replace("*", "×").replace("/", "÷").replace("sqrt", "√").replace("  ", " ").strip()
        written = re.sub(r" ?\^ ?", "^", written).replace("√ ", "√")
        written = re.sub(r"(?<![\d.])\d{4,}", lambda m: f"{int(m[0]):,}", written)
        return f"{_said(n)[:1].upper()}{_said(n)[1:]}" if going_on or re.search(r"\(\d+ ÷", written) else f"{written} = {_said(n)}"

    def _units(self, low: str) -> str | None:
        low = figures(ASKING.sub("", low))
        for pattern in CONVERT:
            if not (m := pattern.fullmatch(low)) or not (a := _unit(m["a"])) or not (b := _unit(m["b"])):
                continue
            n = {"a": Fraction(1), "an": Fraction(1), "one": Fraction(1), "half a": Fraction(1, 2), "half an": Fraction(1, 2)}.get(m["n"])
            n = Fraction(m["n"]) if n is None else n
            if a in HEAT and b in HEAT:
                a, b = HEAT[a], HEAT[b]
                got = n if a == b else (n - 32) * 5 / 9 if b == "C" else n * 9 / 5 + 32
                self.keep(round(got, 1))
                return f"{shown(n)} °{a} is {_said(got, 1)} °{b}."
            if a in HEAT or b in HEAT or UNITS[a][0] != UNITS[b][0]:
                return None
            got = n * UNITS[a][1] / UNITS[b][1]
            self.keep(got)
            many = m["n"].capitalize() if m["n"][0].isalpha() else shown(n)
            return f"{many} {m['a'].strip()} {'is' if n == 1 or m['n'][0].isalpha() else 'are'} {_said(got, 3)} {m['b'].strip()}."
        return None

    def _dates(self, low: str) -> str | None:
        now = self.now()
        today = now.date()
        if re.fullmatch(r"what(?:'s| is) the (?:current )?time(?: now| right now)?|what time (?:is it|do we have)(?: now| right now)?", low):
            return f"It's {now.hour % 12 or 12}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}."
        if re.fullmatch(r"what(?:'s| is) (?:the |today's )(?:date|day)(?: today)?|what (?:day|date) (?:is it|is today|do we have)(?: today)?|what(?:'s| is) today", low):
            return f"It's {_full(today, today)}, {today.year}."
        if re.fullmatch(r"what week (?:is it|is this|are we in)|what(?:'s| is) the week number", low):
            return f"It's week {today.isocalendar().week}."
        if m := re.fullmatch(r"(?:what day(?: of the week)?|what(?:'s| is) the day|when)(?: is| was|'s)(?: it)? (?:on )?(.+)", low):
            d = _day(m[1], today)
            return d and f"{'That was' if d < today else 'That is'} {_full(d, today)}."
        if m := re.fullmatch(r"how (?:many (days|weeks)|long)(?: is it| are there| is there| are left| left)? (?:until|till|to|before|'til) (.+)", low):
            if not (d := _day(m[2], today)):
                return None
            days = (d - today).days
            if days < 0:
                return f"That was {_full(d, today)}."
            self.keep(Fraction(days))
            weeks = f"{days // 7} week{'' if days // 7 == 1 else 's'}" + (f" and {days % 7} day{'' if days % 7 == 1 else 's'}" if days % 7 else "")
            return f"{weeks if m[1] == 'weeks' and days >= 7 else f'{days:,} day' + ('' if days == 1 else 's')}, until {_full(d, today)}."
        if m := re.fullmatch(r"what(?:'s| is| will be)? ?(?:the )?(?:date|day)(?: is it| will it be| is)? (?:in )?(\w+) (day|week)s?(?: from (?:now|today))?", figures(low)):
            n = 1 if m[1] in ("a", "one") else int(m[1]) if m[1].isdigit() else 0
            return f"That is {_full(today + timedelta(days=n * (7 if m[2] == 'week' else 1)), today)}." if 0 < n < 10000 else None
        return None
