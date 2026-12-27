"""Runs the steps of an act call while the model is still writing the rest of it.

The idea of running each command as soon as it is complete comes from Freefall
(https://github.com/walidboulanouar/freefall). The code is our own.
"""
import json
import queue
import re

from .hands import Stopped
from .steps import parse_step

START = re.compile(r'"steps"\s*:\s*\[')
READ = json.JSONDecoder().raw_decode


class Incoming:
    """The steps of one act call, in the order they arrive. Iterating waits for the next one, or for close()."""

    def __init__(self, hands):
        self.hands, self.asked = hands, hands.stops
        self.given: list[str] = []  # steps handed over so far
        self.whole = False          # the model has finished writing this call
        self.running = None         # the future of the work, once the first step is there
        self._queue, self._text, self._at, self._closed = queue.SimpleQueue(), "", None, False

    def feed(self, part: str) -> bool:
        """Takes the next piece of the call, as JSON text. True if there is a new step in it."""
        self._text += part
        if self._closed:
            return False
        if self._at is None:
            if not (start := START.search(self._text)):
                return False
            self._at = start.end()
        count = len(self.given)
        while True:
            while self._text[self._at:self._at + 1] in (*" \n\r\t,",):
                self._at += 1
            if self._text[self._at:self._at + 1] != '"':
                break  # the end of the list, or nothing yet
            try:
                step, self._at = READ(self._text, self._at)
            except ValueError:
                break  # still being written
            self.given.append(step)
            self._queue.put(step)
        return len(self.given) > count

    def close(self, rest=()):
        """No more pieces. rest is what was never handed over."""
        self._closed = True
        for step in rest:
            self._queue.put(step)
        self._queue.put(None)

    def __iter__(self):
        number = 0
        while True:
            try:
                step = self._queue.get(timeout=0.05)
            except queue.Empty:
                if self.hands.stops != self.asked:
                    raise Stopped from None
                continue
            if step is None:
                return
            number += 1
            try:
                step = parse_step(step)
            except (ValueError, AttributeError) as e:
                raise ValueError(f"step {number}: {e}. Steps before it ran; it and later steps did not.") from e
            yield step
