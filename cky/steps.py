"""The short step language the model writes. Fewer words to write means a sooner first action."""
import re

from .arrange import PLACES, SCREENS

HELP = """One step per entry, run in order:
click T | double T | right T | middle T, optionally ending "holding ctrl"
move T
drag T -> T
real click T (or real drag T -> T), which borrows the user's own pointer for a moment; only after the plain step had no effect
scroll down 5, optionally "at T" (also up, left, right)
type any text, exactly as it should appear, line breaks included
key ctrl+s, optionally ending "x3" to repeat
open an app name, or an https address
switch an app name or window title, to go to a window that is already open
arrange left half, or "arrange right half: Notes" for an app, to place a window; also top, bottom half, left, middle, right third, top left corner (and so on), middle, full, or other screen
volume 30
wait_for some words, optionally ending "within 20" seconds
wait 1.5
T is an item number such as 12, words on screen such as Save, or a point such as @640,380"""
BUTTONS = {"click": {}, "double": {"count": 2}, "right": {"button": "right"}, "middle": {"button": "middle"}}


def _place(text: str, to: str = "") -> dict:
    text = text.strip()
    if m := re.fullmatch(r"@\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", text):
        return {f"{to}x": float(m[1]), f"{to}y": float(m[2])}
    if not text:
        raise ValueError("a target is missing")
    if len(text) > 1 and text[0] == text[-1] == '"':
        text = text[1:-1]
    return {f"{to}target": int(text) if text.isdigit() else text}


def parse_step(line: str) -> dict:
    verb, _, rest = line.lstrip().partition(" ")
    if verb == "type":
        if not rest:
            raise ValueError("type needs text")
        return {"do": "type", "text": rest}
    rest = rest.strip()
    if verb == "real" and rest.split(" ")[0] in (*BUTTONS, "drag"):
        return parse_step(rest) | {"real": True}
    if verb in BUTTONS:
        step = {"do": "click", **BUTTONS[verb]}
        if m := re.fullmatch(r"(.+) holding ([\w+]+)", rest):
            rest, step["hold"] = m[1], m[2]
        return step | _place(rest)
    if verb == "move":
        return {"do": "move"} | _place(rest)
    if verb == "drag" and rest.count("->") == 1:
        start, end = rest.split("->")
        return {"do": "drag"} | _place(start) | _place(end, "to_")
    if verb == "scroll" and (m := re.fullmatch(r"(up|down|left|right)(?: (\d+))?(?: at (.+))?", rest)):
        return {"do": "scroll", "direction": m[1], "amount": int(m[2] or 5)} | (_place(m[3]) if m[3] else {})
    if verb == "key" and (m := re.fullmatch(r"(\S+)(?: x(\d+))?", rest)):
        return {"do": "key", "keys": m[1], "times": int(m[2] or 1)}
    if verb in ("open", "switch") and rest:
        return {"do": verb, "target": rest}
    if verb == "volume" and re.fullmatch(r"\d+%?", rest) and int(rest.rstrip("%")) <= 100:
        return {"do": "volume", "level": int(rest.rstrip("%"))}
    if verb == "arrange":
        place, _, app = rest.partition(":")
        place = place.strip().lower().removeprefix("the ")
        if place not in PLACES and place not in SCREENS:
            raise ValueError(f"no place is called {place!r}")
        return {"do": "arrange", "place": place} | ({"target": app.strip()} if app.strip() else {})
    if verb == "wait_for" and (m := re.fullmatch(r"(.+?)(?: within (\d+))?", rest)):
        return {"do": "wait_for", "seconds": int(m[2] or 10)} | _place(m[1])
    if verb == "wait" and re.fullmatch(r"\d+(\.\d+)?", rest):
        return {"do": "wait", "seconds": float(rest)}
    raise ValueError(f"cannot read the step {line!r}")


def parse_steps(lines: list[str]) -> list[dict]:
    """Reads every step before any runs, so a mistake never leaves the work half done."""
    out = []
    for i, line in enumerate(lines, 1):
        try:
            out.append(parse_step(line))
        except ValueError as e:
            raise ValueError(f"step {i}: {e}. No step ran.") from e
    return out
