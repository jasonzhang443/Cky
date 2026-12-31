"""Puts windows in halves, thirds and corners of the screen: "Put this window on the left half", "Put Chrome on the left
and Notes on the right". All on this computer, without Claude."""
import re
import sys

# Which part of the free screen each place is: from the left, from the top, how wide, how high.
PLACES = {"left half": (0, 0, 1 / 2, 1), "right half": (1 / 2, 0, 1 / 2, 1), "top half": (0, 0, 1, 1 / 2), "bottom half": (0, 1 / 2, 1, 1 / 2),
          "top left corner": (0, 0, 1 / 2, 1 / 2), "top right corner": (1 / 2, 0, 1 / 2, 1 / 2),
          "bottom left corner": (0, 1 / 2, 1 / 2, 1 / 2), "bottom right corner": (1 / 2, 1 / 2, 1 / 2, 1 / 2),
          "left third": (0, 0, 1 / 3, 1), "middle third": (1 / 3, 0, 1 / 3, 1), "right third": (2 / 3, 0, 1 / 3, 1),
          "middle": None, "full": (0, 0, 1, 1)}  # in the middle, a window keeps its size
_PLACE = re.compile(r"(?:(?:over )?(?:to|on|onto|in|into|at) )?(?:the )?(?:(?P<up>top|upper|bottom|lower) (?P<side>left|right)(?P<corner> corner| quarter)?"
                    r"|(?P<half>left|right|top|bottom)(?: hand)?(?P<part> half| third| side)?|(?P<middle>middle|center|centre)(?P<third> third)?)"
                    r"(?P<screen> (?:of|on) (?:the|my) (?:screen|display|monitor))?")
SCREENS = ("other screen", "left screen", "right screen")
_SCREEN = re.compile(r"(?:(?:over )?(?:to|on|onto|in) )?(?:(?:the|my) )?(?:(?P<which>other|second|next|left|right)(?: hand)? (?:screen|monitor|display)|(?:screen|monitor|display) (?:on|to) the (?P<side>left|right))")
_VERB = r"(?:put|move|snap|place|send|dock)"
_WINDOW = r"(?:(?:this|that|the|my)(?: (?:current|front))? window)"
_FULL = (re.compile(r"fill (?:the|my) (?:whole )?screen with (?P<what>.+)"),
         re.compile(r"make (?P<what>.+?) (?:fill|take up|cover) (?:the|my) (?:whole |entire )?screen"))
_BESIDE = re.compile(rf"(?:{_VERB}|show|arrange|open) (?P<one>.+?) and (?P<two>.+?) (?:side by side|next to each other|beside each other)")


def place_named(text: str) -> tuple[str, bool, bool] | None:
    """Which place is meant, whether the words can only mean a part of the screen, and whether they are more than a side."""
    if s := _SCREEN.fullmatch(text):
        side = s["which"] or s["side"]
        return f"{side if side in ('left', 'right') else 'other'} screen", True, True
    m = _PLACE.fullmatch(text)
    if not m:
        return None
    if m["up"]:
        name = f"{'top' if m['up'] in ('top', 'upper') else 'bottom'} {m['side']} corner"
        return name, bool(m["screen"]), bool(m["corner"] or m["screen"])
    if m["middle"]:
        return ("middle third" if m["third"] else "middle"), bool(m["third"] or m["screen"]), bool(m["third"] or m["screen"])
    third = m["part"] == " third"
    if third and m["half"] in ("top", "bottom"):
        return None
    return f"{m['half']} {'third' if third else 'half'}", m["part"] in (" half", " third") or bool(m["screen"]), bool(m["part"] or m["screen"])


def _one(text: str, find_app) -> dict | None:
    for full in _FULL:
        if m := full.fullmatch(text):
            return _step("full", m["what"], True, True, find_app)
    if m := re.fullmatch(rf"cent(?:er|re) (?P<what>{_WINDOW}|.+)", text):
        return _step("middle", m["what"], False, True, find_app)
    if m := re.fullmatch(rf"(?P<verb>{_VERB}) (?P<what>{_WINDOW}|.+?) (?P<place>(?:(?:over )?(?:to|on|onto|in|into|at) |left|right|top|bottom).*)", text):
        if place := place_named(m["place"]):
            name, sure, more = place
            return _step(name, m["what"], sure or m["verb"] in ("snap", "dock"), more or name in ("left half", "right half"), find_app)
    return None


def _step(place: str, what: str, sure: bool, enough: bool, find_app) -> dict | None:
    """"Put this on the left" can also be about a picture in a document. So without the word window, the place must be clear."""
    if re.fullmatch(_WINDOW, what):
        return {"do": "arrange", "place": place}
    if what in ("this", "it", "that"):
        return {"do": "arrange", "place": place} if sure else None
    what = re.sub(r"^(?:the|my) | (?:window|app)$", "", what)
    return {"do": "arrange", "place": place, "target": what} if enough and find_app(what) else None


def said(text: str, find_app) -> list[dict] | None:
    """The steps for these words, or None when they are about something else. Expects plain words."""
    text = re.sub(r" please$", "", text)
    if m := _BESIDE.fullmatch(text):
        both = [_step(place, m[which], True, True, find_app) for which, place in (("one", "left half"), ("two", "right half"))]
        return both if all(both) and both[0].get("target") != both[1].get("target") else None
    if one := _one(text, find_app):
        return [one]
    parts = re.split(r" and (?:then )?", text)
    if len(parts) == 1 or not re.match(_VERB, text):
        return None
    steps = [_one(p if re.match(rf"{_VERB} ", p) else f"put {p}", find_app) for p in parts]
    return steps if all(steps) else None


def where(place: str, room: tuple, now: tuple) -> tuple[int, int, int, int]:
    """Left, top, width and height for a place in the room, which is the screen without the bars of the system."""
    x, y, w, h = room
    if place not in PLACES:
        raise ValueError(f"no place is called {place!r}; use one of: " + ", ".join(PLACES))
    if (part := PLACES[place]) is None:
        wide, high = min(now[2], w), min(now[3], h)
        return round(x + (w - wide) / 2), round(y + (h - high) / 2), wide, high
    left, top = round(x + part[0] * w), round(y + part[1] * h)
    return left, top, round(x + (part[0] + part[2]) * w) - left, round(y + (part[1] + part[3]) * h) - top


def other_room(which: str, room: tuple, rooms: list[tuple]) -> tuple:
    """The screen to go to. The other one is the next from left to right, and after the last one the first."""
    rooms = sorted(set(rooms) | {room})
    if len(rooms) == 1:
        raise ValueError("this computer has one screen only")
    if which == "other screen":
        return rooms[(rooms.index(room) + 1) % len(rooms)]
    middle = lambda r: r[0] + r[2] / 2
    there = [r for r in rooms if r != room and (middle(r) < middle(room) if which == "left screen" else middle(r) > middle(room))]
    if not there:
        raise ValueError(f"there is no screen on the {which.split()[0]} of this one")
    return min(there, key=lambda r: abs(middle(r) - middle(room)))


def across(now: tuple, old: tuple, new: tuple) -> tuple[int, int, int, int]:
    """The same place on another screen: as large as it was, if it fits, and as far from the edges. What filled a screen fills the next."""
    out = []
    for at, size, start, length, to, room in ((now[n], now[n + 2], old[n], old[n + 2], new[n], new[n + 2]) for n in (0, 1)):
        fits = room if size >= length - 2 else min(size, room)
        out.append((round(to + max(0.0, min(1.0, (at - start) / (length - size) if length > size else 0)) * (room - fits)), fits))
    return out[0][0], out[1][0], out[0][1], out[1][1]


OPEN = re.compile(r"(?:what|which)(?: other)? (?:windows|apps|programs)(?: (?:are|do i have))?(?: currently)? (?:open|running)(?: right now| now| at the moment)?|(?:list|show)(?: me)? (?:my |all |the )*open (?:windows|apps|programs)"
                  r"|what(?: do i have|s| is) open(?: right now| now)?")


def told_open(text: str, windows) -> str | None:
    """Answers "What windows are open?" on the bar. Claude does not get to know the titles."""
    if not OPEN.fullmatch(text):
        return None
    try:
        by_app = {}
        for title, app in windows():
            by_app.setdefault(app, []).append(title)
    except ValueError as e:
        return f"I can't tell: {e}."
    if not by_app:
        return "No windows are open."
    rows = []
    for app, titles in by_app.items():
        titles = [t if len(t) <= 60 else t[:59].rstrip() + "…" for t in dict.fromkeys(titles) if t and t != app]
        rows.append(app + (": " + ", ".join(titles[:4]) + (f" and {len(titles) - 4} more" if len(titles) > 4 else "") if titles else ""))
    return "\n".join(rows[:12]) + (f"\nAnd {len(rows) - 12} more apps." if len(rows) > 12 else "") + "\nSay “switch to …” to go to one."


def mover():
    if sys.platform == "win32":
        from .windows_place import Mover
    elif sys.platform == "darwin":
        from .mac_place import Mover
    else:
        raise ValueError("windows can only be arranged on Windows and on a Mac")
    return Mover()


def carry_out(step: dict, hands, apps, move=None) -> tuple:
    """Does the step, and gives what it takes to put the window back: which one, where it was, and how it was shown."""
    move = move or mover()
    if back := step.get("back"):
        window, place, state = back
        move.put(window, place, state)
        return back
    target = step.get("target")
    if target:
        apps.switch(target)
    window = None
    for _ in range(80 if target else 5):  # an app that was closed needs some seconds
        if (window := move.find(target, apps, hands.pointer.app() if hands.pointer else None)) is not None:
            break
        hands.wait(0.1)
    if window is None:
        raise ValueError(f"no window of {target!r} appeared" if target else "there is no window in front")
    hands.check()
    was = window, move.place(window), move.state(window)
    x, y, w, h = room = move.room(window)
    if step["place"] in SCREENS:
        want = across(was[1], room, other_room(step["place"], room, move.rooms()))
        move.put(window, want)
        x, y, w, h = room = move.room(window)
        if was[2]:  # it filled the screen, so it does there too
            move.put(window, want, True)
            return was
    else:
        want = where(step["place"], room, was[1])
        move.put(window, want)
    got = move.place(window)
    if got[2] > want[2] + 2 or got[3] > want[3] + 2:  # it can't be that small, so keep it on the screen
        move.put(window, (max(x, min(want[0], x + w - got[2])), max(y, min(want[1], y + h - got[3])), got[2], got[3]))
    return was
