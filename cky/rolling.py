"""Scrolling that goes on by itself: "Keep scrolling", "Scroll slowly", then "faster", "slower" or "stop".

Every notch is an ordinary step of our own hands, so the stop keys, "stop" and the person's own typing end it as they end
everything else. It also ends at the end of the page, and when something else is asked for.
"""
import re
import time

from .commands import CALLED, FILLER, plain

PACES = {"slowly": 5.0, "slow": 5.0, "": 2.0, "fast": 0.7, "quickly": 0.7}  # seconds from one notch to the next
START = re.compile(r"(?:(?:start|keep|continue|go on)(?: on)? (?:auto ?)?scrolling|scroll|auto ?scroll)(?: (?P<way>up|down))?(?: (?P<how>slowly|slow|fast|quickly))?"
                   r"(?P<alone> (?:by (?:it|your)self|automatically|on (?:its|your) own|continuously|until i say stop))?")
OWN = re.compile(r"scrolling|auto ?scroll")
FASTER = re.compile(r"(?:(?:go |scroll )?(?:a (?:bit|little) |much )?faster|speed (?:it )?up)(?: please)?")
SLOWER = re.compile(r"(?:(?:go |scroll )?(?:a (?:bit|little) |much )?slower|slow (?:it )?down)(?: please)?")
QUICKEST_S, SLOWEST_S, LONGEST_S = 0.3, 12.0, 1800


def steps(text: str) -> list[dict] | None:
    text = plain(FILLER.sub("", CALLED.sub("", text.strip()))).removesuffix(" please")
    m = START.fullmatch(text)
    if not m or not (OWN.search(text) or m["how"] or m["alone"]):
        return None  # "scroll down" is one move
    return [{"do": "roll", "direction": m["way"] or "down", "every": PACES[m["how"] or ""]}]


class Roll:
    """One stretch of scrolling. It runs on a worker thread, and is steered from another."""

    def __init__(self, step: dict, hands):
        self.step, self.hands, self.every, self.on = step, hands, step["every"], True

    def said(self, text: str) -> str | None:
        text = plain(CALLED.sub("", text.strip()))
        if FASTER.fullmatch(text):
            self.every = max(QUICKEST_S, self.every / 1.6)
            return "Faster."
        if SLOWER.fullmatch(text):
            self.every = min(SLOWEST_S, self.every * 1.6)
            return "Slower."
        return None

    def run(self):
        hands, way, still, began = self.hands, self.step["direction"], 0, time.monotonic()
        self.step["count"] = 0
        place = hands.pointer.middle() if hands.pointer else tuple(hands.mouse.position)
        if not place:
            raise ValueError("there is no window to scroll in")
        while self.on and time.monotonic() - began < LONGEST_S:
            asked, tick = time.perf_counter(), time.monotonic()
            hands.scroll(way, 1, place)
            self.step["count"] += 1
            while self.on and (left := self.every - (time.monotonic() - tick)) > 0:
                hands.wait(min(0.05, left))
            if not self.on:
                break
            while not (moved := hands.scrolled(asked, *place, False)) and time.perf_counter() - asked < 0.6:
                hands.wait(0.02)
            still = 0 if moved else still + 1
            if still == 2:
                self.step["count"] -= 2
                self.step["told"] = f"That's the {'end' if way == 'down' else 'top'} of the page."
                return
        self.step["told"] = ""  # what was asked for instead has the word now
