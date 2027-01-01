"""Carries out steps, whether they came from a local command or from the model."""
import re
import sys
import threading
import time

from . import arrange, browser, computer, folders, pages, rolling, selection
from .eye import BAR, Eye
from .hands import Hands, Stopped

# These can send or permanently delete, so code requires an approval, not just the prompt.
GUARDED = {frozenset(k) for k in (("shift", "delete"), ("ctrl", "enter"), ("cmd", "enter"),
                                 ("cmd", "shift", "delete"), ("cmd", "alt", "delete"),
                                 ("cmd", "alt", "shift", "delete"))}
_ALIAS = {"control": "ctrl", "return": "enter", "del": "delete", "backspace": "delete", "command": "cmd",
          "win": "cmd", "windows": "cmd", "super": "cmd", "option": "alt", "opt": "alt"}


def guarded(step: dict) -> bool:
    if step.get("do") != "key":
        return False
    names = frozenset(_ALIAS.get(k.strip(), k.strip()) for k in str(step.get("keys", "")).lower().split("+"))
    return names in GUARDED


def aim(item, target) -> int:
    """Where to click for some words of a longer line, such as one link in a row of links that was read as one line."""
    words = re.findall(r"\w+", str(target))
    found = item.kind == "text" and re.search(r"(?<!\w)" + r"\W+".join(map(re.escape, words)) + r"(?!\w)", item.text, re.I)
    if not words or not found or isinstance(target, int) or str(target).strip(" []").isdigit():
        return item.x

    def width(text):
        return sum(0.5 if c in "iljtfrI.,:;'|!()[] " else 1.5 if c in "mwMW" else 1.25 if c.isupper() else 1 for c in text)
    middle = (width(item.text[:found.start()]) + width(found[0]) / 2) / width(item.text)
    return round(item.x - item.w / 2 + item.w * middle)


class NeedsApproval(Exception):
    pass


class Runner:
    def __init__(self, eye: Eye, hands: Hands, apps, before_click=lambda x, y: None,
                 on_step=lambda step: None):
        self.eye, self.hands, self.apps = eye, hands, apps
        self.before_click, self.on_step = before_click, on_step
        self.selection = None  # works on selected text (selection.py)
        self.roll = None  # scrolling that goes on by itself
        self.by_model = 0  # how many times the model has acted
        self.chosen = ""  # the selected text that it is asked about
        self.replaced = None  # its latest act, if that put new words in place of the selected ones
        self._approved_until = 0.0
        self._lock = threading.Lock()

    def approve_once(self):
        self._approved_until = time.monotonic() + 60

    def clear_approval(self):
        self._approved_until = 0.0

    def begin(self, asked: int) -> bool:
        """Get ready for new work. asked is hands.stops from when it was asked for.

        After a stop, this first waits for the old steps to end, so clearing the stop cannot revive them.
        False means that this work was itself stopped in the meantime.
        """
        if self.hands.shut:
            return False
        if self.hands.stop.is_set():
            with self._lock:
                if asked == self.hands.stops:
                    self.hands.ready()
        self.hands.begin()
        return asked == self.hands.stops

    def run(self, steps: list[dict], from_user: bool = False, asked: int | None = None) -> None:
        with self._lock:
            if self.hands.shut or not self.hands.stoppable() or asked is not None and asked != self.hands.stops:
                raise Stopped
            self.by_model += not from_user
            if not from_user:
                self.replaced = steps if isinstance(steps, list) and steps[0].get("how") == "replace" else None
            self.eye.before_act()
            try:
                for i, step in enumerate(steps, 1):
                    try:
                        self._step(step, from_user)
                    except (Stopped, NeedsApproval):
                        raise
                    except (KeyError, TypeError, ValueError, OSError) as e:
                        raise ValueError(f"step {i} ({step.get('do')}) failed: {e}. "
                                         f"Steps before it ran; later steps did not.") from e
            finally:
                self.eye.after_act()

    def _place(self, target=None, x=None, y=None) -> tuple[int, int]:
        """A target is an item number or words on screen; words may still be about to appear."""
        self._kind = "text"
        if target is None:
            left, top = self.eye.area["left"], self.eye.area["top"]
            if not (left <= x < left + self.eye.width and top <= y < top + self.eye.height):
                raise ValueError(f"{x},{y} is outside the screen")
            return round(x), round(y)
        found = self.eye.wait_for(target, 3, self.hands.stop)
        if self.hands.stop.is_set():
            raise Stopped
        if not found:
            raise ValueError(f"{target!r} is not on screen")
        if len(found) > 1:
            raise ValueError(f"{target!r} matches several items, use a number: "
                             + "; ".join(i.line() for i in found[:8]))
        self._kind = found[0].kind
        return aim(found[0], target), found[0].y

    def _step(self, step: dict, from_user: bool) -> None:
        do, hands = step["do"], self.hands
        hands.check()
        if guarded(step) and not from_user:
            if time.monotonic() > self._approved_until:
                raise NeedsApproval
            self.clear_approval()
        self.on_step(step)
        if do == "click":
            x, y = self._place(None, *hands.mouse.position) if step.get("here") else self._place(step.get("target"), step.get("x"), step.get("y"))
            self.before_click(x, y)
            hands.click(x, y, step.get("button", "left"), int(step.get("count", 1)), step.get("hold", ""),
                        **{"here": True} if step.get("here") else {"real": step.get("real", False), "control": self._kind not in ("text", BAR)})
        elif do == "move":
            hands.move(*self._place(step.get("target"), step.get("x"), step.get("y")))
        elif do == "drag":
            a = self._place(step.get("target"), step.get("x"), step.get("y"))
            b = self._place(step.get("to_target"), step.get("to_x"), step.get("to_y"))
            self.before_click(*a)
            hands.drag(*a, *b, real=step.get("real", False))
        elif do == "scroll":
            at = self._place(step.get("target"), step.get("x"), step.get("y")) if "target" in step or "x" in step else None
            hands.scroll(step["direction"], max(1, min(50, int(step.get("amount", 5)))), at)
        elif do == "type":
            hands.type(step["text"])
        elif do == "key":
            hands.press(step["keys"], max(1, min(50, int(step.get("times", 1)))))
        elif do == "open":
            self.apps.open(step["target"])
        elif do == "switch":
            self.apps.switch(step["target"])
        elif do == "close":
            step["told"] = self.apps.close(step["target"], hands.wait)
        elif do == "hide":
            step["told"] = self.apps.hide(step["target"])
        elif do == "selected":
            if not self.selection:
                raise ValueError("selected text can't be reached here")
            copies = step["how"] not in ("plain", "insert", "restore", "take back") and not step.get("copied")
            if copies and sys.platform != "darwin" and selection.TERMINAL.search(self.eye.scene.title):
                raise ValueError("copying in a terminal could stop what runs there, so I left it alone")
            step["told"] = self.selection.carry_out(step, self.apps and self.apps.open)
        elif do == "folder":
            step["told"] = folders.carry_out(step, hands.check)
        elif do == "browser":
            step["told"] = browser.carry_out(step, hands, self.apps.active, self.selection and self.selection.clipboard, self.selection and self.selection.notes)
            step["saved"] = step["what"] == "save"
        elif do == "arrange":
            step["was"] = arrange.carry_out(step, hands, self.apps)
        elif do == "roll":
            self.roll = rolling.Roll(step, hands)
            try:
                self.roll.run()
            finally:
                self.roll = None
        elif do == "settings":
            pages.carry_out(step, hands.stop.is_set)
        elif do in ("volume", "mute", "lock", "dark"):
            computer.carry_out(step, hands)
        elif do == "wait_for":
            seconds = max(0.0, min(60.0, float(step.get("seconds", 10))))
            if not self.eye.wait_for(step["target"], seconds, hands.stop) and not hands.stop.is_set():
                raise ValueError(f"{step['target']!r} did not appear within {seconds:g} seconds")
        elif do == "wait":
            hands.wait(max(0.0, min(10.0, float(step.get("seconds", 1)))))
        elif do == "settle":
            self.eye.settle(hands.stop, quiet=0.4, limit=4, start=2)
        else:
            raise ValueError(f"unknown action {do!r}")
