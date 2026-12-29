"""The time in other places: "What time is it in Tokyo?", "What's 3 PM London time here?", "How far ahead is Sydney?".

Qt asks the computer's own list of time zones, so summer time is right and nothing has to be looked up online.
"""
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from PySide6.QtCore import QDate, QDateTime, QTime, QTimeZone

# Places that no time zone is named after. The rest come from the zones themselves: Europe/Lisbon, Asia/Tokyo.
_MORE = {
    "America/New_York": "new york city|nyc|washington|washington dc|boston|miami|atlanta|philadelphia|orlando|charlotte|cleveland|pittsburgh|baltimore|florida|"
                        "massachusetts|pennsylvania|ohio|north carolina|eastern|eastern time|est|edt",
    "America/Chicago": "dallas|houston|austin|san antonio|new orleans|minneapolis|milwaukee|st louis|nashville|memphis|kansas city|texas|illinois|wisconsin|"
                       "minnesota|louisiana|central time|cst|cdt",
    "America/Denver": "salt lake city|albuquerque|boulder|colorado|utah|new mexico|mountain time|mst|mdt",
    "America/Phoenix": "arizona|tucson",
    "America/Los_Angeles": "la|san francisco|sf|san diego|san jose|seattle|portland|las vegas|vegas|sacramento|oakland|california|nevada|oregon|"
                           "silicon valley|pacific time|pst|pdt|pacific",
    "Pacific/Honolulu": "hawaii", "America/Anchorage": "alaska",
    "America/Toronto": "ottawa|montreal|quebec|ontario", "America/Vancouver": "british columbia", "America/Edmonton": "calgary|alberta",
    "America/Mexico_City": "mexico", "America/Sao_Paulo": "rio|rio de janeiro|brasilia|brazil", "America/Argentina/Buenos_Aires": "argentina",
    "America/Bogota": "colombia", "America/Lima": "peru", "America/Santiago": "chile",
    "Europe/London": "england|uk|the uk|united kingdom|britain|scotland|wales|edinburgh|manchester|liverpool|birmingham|glasgow|gmt|bst",
    "Europe/Dublin": "ireland", "Europe/Lisbon": "portugal|porto", "Europe/Madrid": "spain|barcelona|valencia|seville",
    "Europe/Paris": "france|lyon|marseille|nice|central european time|cet|cest",
    "Europe/Berlin": "germany|munich|hamburg|frankfurt|cologne|stuttgart", "Europe/Amsterdam": "netherlands|the netherlands|holland|rotterdam|the hague",
    "Europe/Brussels": "belgium|antwerp", "Europe/Zurich": "switzerland|geneva|basel|bern", "Europe/Vienna": "austria",
    "Europe/Rome": "italy|milan|florence|venice|naples", "Europe/Stockholm": "sweden", "Europe/Oslo": "norway", "Europe/Copenhagen": "denmark",
    "Europe/Helsinki": "finland", "Europe/Warsaw": "poland|krakow", "Europe/Prague": "czech republic|czechia", "Europe/Athens": "greece",
    "Europe/Budapest": "hungary", "Europe/Bucharest": "romania", "Europe/Kiev": "kyiv|ukraine", "Europe/Moscow": "saint petersburg|st petersburg",
    "Europe/Istanbul": "turkey|ankara", "Africa/Cairo": "egypt", "Africa/Lagos": "nigeria", "Africa/Nairobi": "kenya",
    "Africa/Johannesburg": "south africa|cape town", "Africa/Casablanca": "morocco", "Asia/Dubai": "abu dhabi|uae|the uae|united arab emirates",
    "Asia/Riyadh": "saudi arabia", "Asia/Jerusalem": "israel|tel aviv", "Asia/Tehran": "iran", "Asia/Karachi": "pakistan|lahore|islamabad",
    "Asia/Kolkata": "india|mumbai|delhi|new delhi|bangalore|bengaluru|chennai|hyderabad|pune|calcutta|ist", "Asia/Dhaka": "bangladesh",
    "Asia/Kathmandu": "nepal", "Asia/Bangkok": "thailand", "Asia/Ho_Chi_Minh": "vietnam|hanoi|saigon", "Asia/Jakarta": "bali|indonesia",
    "Asia/Manila": "philippines|the philippines", "Asia/Kuala_Lumpur": "malaysia", "Asia/Shanghai": "china|beijing|shenzhen|guangzhou|chengdu",
    "Asia/Taipei": "taiwan", "Asia/Seoul": "korea|south korea|busan", "Asia/Tokyo": "japan|osaka|kyoto|jst",
    "Australia/Sydney": "canberra|new south wales", "Australia/Melbourne": "victoria", "Australia/Brisbane": "queensland|gold coast",
    "Pacific/Auckland": "new zealand|wellington|christchurch", "UTC": "utc|zulu|universal time"}
# Some Windows computers know these by their older names only.
OLDER = {"America/Argentina/Buenos_Aires": "America/Buenos_Aires", "Asia/Kolkata": "Asia/Calcutta", "Asia/Kathmandu": "Asia/Katmandu",
         "Asia/Ho_Chi_Minh": "Asia/Saigon", "Europe/Kiev": "Europe/Kyiv"}
_places: dict[str, str] = {}
CAPITALS = {"la", "nyc", "sf", "uk", "the uk", "uae", "the uae", "utc", "gmt", "est", "edt", "cst", "cdt", "mst", "mdt", "pst", "pdt", "cet", "cest",
            "bst", "ist", "jst"}
WHEN = r"(?P<h>\d{1,2})(?::(?P<m>\d\d))? ?(?P<half>am|pm)|(?P<h2>\d{1,2}):(?P<m2>\d\d)|(?P<word>noon|midday|midnight)"
NOW = re.compile(r"(?:what(?:'s| is) (?:the )?(?:current |local )?time|what time is it|(?:the )?(?:current |local )?time)(?: now| right now)?"
                 r" (?:over )?in (?P<p>[a-z' .-]+?)(?: now| right now| at the moment)?")
THERE = re.compile(rf"(?:what(?:'s| is)|what time is|when is) (?:{WHEN}) (?:in |at )?(?P<p>[a-z' .-]+?)(?:'s)?(?: time)?,?"
                   r" (?:in (?!my |our |local )(?P<q>[a-z' .-]+?)(?: time)?|here|for me|for us|(?:in |to )?(?:my|our|local) time)")
HERE = re.compile(rf"(?:what(?:'s| is)|what time is) (?:{WHEN})(?: here| my time| local time)?,? in (?P<p>[a-z' .-]+?)(?: time)?"
                  rf"|what time is it in (?P<p2>[a-z' .-]+?) (?:when|if) it(?:'s| is) (?:{WHEN.replace('?P<', '?P<x')})(?: here)?")
APART = re.compile(r"(?:what(?:'s| is) the )?time difference (?:between|with|to|from) (?P<p>[a-z' .-]+?)(?: and (?P<q>[a-z' .-]+))?"
                   r"|how (?:far|many hours) (?:ahead|behind)(?: of (?:me|us))? is (?P<p2>[a-z' .-]+)")


def zone(name: str) -> str | None:
    """The time zone of a place, or None if it is not known."""
    if not _places:
        for one in QTimeZone.availableTimeZoneIds():
            one = bytes(one).decode()
            if "/" in one and not one.startswith("Etc/"):
                _places.setdefault(one.rsplit("/", 1)[1].replace("_", " ").lower(), one)
        for one, names in _MORE.items():
            own = one.rsplit("/", 1)[-1].replace("_", " ").lower()
            if not QTimeZone(one.encode()).isValid():
                one = OLDER.get(one, one)
            if QTimeZone(one.encode()).isValid():
                _places.update((name, one) for name in [*names.split("|"), own])
    name = name.strip(" .").replace(".", "")
    return _places.get(name) or _places.get(name.replace("-", " "))


def _called(name: str) -> str:
    name = name.strip(" .")
    small = name.replace(".", "")
    if small in CAPITALS:
        return small.upper().replace("THE ", "the ")
    return " ".join(w if w in ("of", "de", "the", "time") else w.upper() if w == "dc" else w[:1].upper() + w[1:] for w in name.split())


def _in(place: str | None, moment: datetime) -> datetime:
    """What the clock says there at that moment. None is here."""
    if place is None:
        return moment.astimezone().replace(tzinfo=None)
    seconds = QTimeZone(place.encode()).offsetFromUtc(QDateTime.fromSecsSinceEpoch(int(moment.timestamp())))
    return (moment.astimezone(timezone.utc) + timedelta(seconds=seconds)).replace(tzinfo=None)


def _when(place: str | None, clock: datetime) -> datetime:
    """The moment at which the clock there says this."""
    if place is None:
        return clock.astimezone()
    there = QDateTime(QDate(clock.year, clock.month, clock.day), QTime(clock.hour, clock.minute), QTimeZone(place.encode()))
    return datetime.fromtimestamp(there.toSecsSinceEpoch(), timezone.utc)


def _time(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def _clock(m, before: str = "") -> tuple[int, int] | None:
    got = {k: m[before + k] for k in ("h", "m", "half", "h2", "m2", "word")}
    if got["word"]:
        return (0 if got["word"] == "midnight" else 12), 0
    hour, minute = int(got["h"] or got["h2"]), int(got["m"] or got["m2"] or 0)
    if got["half"]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + 12 * (got["half"] == "pm")
    return (hour, minute) if hour < 24 and minute < 60 else None


def _apart(a: datetime, b: datetime) -> str:
    minutes = abs(round((a - b).total_seconds() / 60))
    hours = f"{minutes // 60} hour{'' if minutes // 60 == 1 else 's'}" if minutes >= 60 else ""
    return " and ".join(filter(None, (hours, f"{minutes % 60} minutes" if minutes % 60 else "")))


def _day(there: datetime, here: datetime) -> str:
    return {0: "", 1: " the next day", -1: " the day before"}.get((there.date() - here.date()).days, "")


def said(low: str, now: datetime) -> str | None:
    """The answer to a question in small letters, or None if it is not surely about the time somewhere. now is the clock here."""
    low = "".join(c for c in unicodedata.normalize("NFD", low) if not unicodedata.combining(c))  # São Paulo, Zürich
    low = re.sub(r"\b([ap])\.? ?m\b\.?", r"\1m", low).replace("o'clock ", "")
    moment = now.astimezone()
    if m := NOW.fullmatch(low):
        if not (place := zone(m["p"])):
            return None
        there = _in(place, moment)
        day = f" on {there:%A}" if there.date() != now.date() else ""
        apart = _apart(there, now.replace(tzinfo=None))
        return f"It's {_time(there)}{day} in {_called(m['p'])}" + (
            f", {apart} {'ahead of' if there > now else 'behind'} you." if apart else ", the same time as here.")
    if m := APART.fullmatch(low):
        name, other = m["p"] or m["p2"], m["q"]
        a, b = zone(name), zone(other) if other and other not in ("here", "me", "us") else None
        if not a or other and not b and other not in ("here", "me", "us"):
            return None
        one, two = _in(a, moment), _in(b, moment)
        with_whom = _called(other) if b else "you"
        apart = _apart(one, two)
        return f"{_called(name)} is {apart} {'ahead of' if one > two else 'behind'} {with_whom} now." if apart else (
            f"{_called(name)} has the same time as {with_whom} now." if b else f"{_called(name)} has the same time as here now.")
    if m := THERE.fullmatch(low):
        a, b, clock = zone(m["p"]), zone(m["q"]) if m["q"] else None, _clock(m)
        if a and clock and (b or not m["q"]):
            at = _in(a, moment).replace(hour=clock[0], minute=clock[1], second=0, microsecond=0)
            then = _in(b, _when(a, at))
            return f"{_time(at)} in {_called(m['p'])} is {_time(then)}{_day(then, at)} {'in ' + _called(m['q']) if b else 'here'}."
    if m := HERE.fullmatch(low):
        name = m["p"] or m["p2"]
        place, clock = zone(name), _clock(m, "" if m["p"] else "x")
        if place and clock:
            at = now.replace(hour=clock[0], minute=clock[1], second=0, microsecond=0, tzinfo=None)
            then = _in(place, _when(None, at))
            return f"{_time(at)} here is {_time(then)}{_day(then, at)} in {_called(name)}."
    return None
