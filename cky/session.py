"""Decides what happens with each phrase: stop, answer an approval, run locally, or ask the model."""
import threading
import time

from . import commands
from .hands import Stopped


class Session:
    JOIN_S = 2.5  # how long to wait for the rest of an unfinished phrase
    BACK_S = 120  # how long "undo that" can mean the last thing the app did
    LOOK_S = 60   # how long "it" can still mean the app itself, after a change to its look

    def __init__(self, runner, ui, timings, looks=None, taught=None):
        self.runner, self.ui, self.timings, self.looks, self.taught = runner, ui, timings, looks, taught
        self._look_at, self._look_words = float("-inf"), ""
        self._back, self._back_at = None, 0.0  # what "undo that" takes back: steps, "taught" or "model"
        self._acts = 0
        self.pictures = lambda on: None  # switches pictures for Claude on or off
        self.brain = None
        self.is_busy = False
        self._lock = threading.RLock()
        self._pending, self._join_timer = "", None
        self._did_locally, self._last = [], None  # _last: the latest local steps, for "again"
        self._answer, self._answered = False, threading.Event()
        self._awaiting = False
        self._stopping, self._after_stop = False, ""
        self._local = 0  # local commands running now

    @property
    def working(self) -> bool:
        return self.is_busy or self._local > 0

    # Input from the person
    def heard(self, text: str):
        with self._lock:
            if self._join_timer:
                self._join_timer.cancel()
                self._join_timer = None
            urgent = commands.said_to_us(text) in commands.STOP
            text = text if urgent else f"{self._pending} {text}".strip()
            self._pending = ""
            if not urgent and not self._awaiting and commands.unfinished(text):
                self._pending = text
                self._join_timer = threading.Timer(self.JOIN_S, self._flush)
                self._join_timer.start()
                self.ui.status(text + " …")
                return
        self.submit(text)

    def _flush(self):
        with self._lock:
            text, self._pending, self._join_timer = self._pending, "", None
        if text:
            self.submit(text)

    def submit(self, text: str):
        started = time.perf_counter()
        said = commands.said_to_us(text)
        if self._awaiting:
            if said in commands.APPROVE:
                return self.answer(True)
            if said in commands.DECLINE:
                return self.answer(False)
        if said in commands.STOP:
            return self.stop("Stopped.")
        if self.change_look(text) or self.learn(text):
            return
        self.ui.said(text)
        if self.taught and not self._awaiting and (means := self.taught.meaning(text)):
            text, said = means, commands.said_to_us(means)
        back = self._take_back() if said in commands.BACK and not self.working else None
        if back == "taught":
            return self.ui.reply(self.taught.undo())
        with self._lock:
            if self._stopping:
                # The old work is still winding down. Starting now would undo the stop.
                self._after_stop = f"{self._after_stop} {text}".strip()
                return
        if not self.is_busy:
            if back is not None:
                steps = commands.backwards(back) if back != "model" else None
                text = text if steps else "Undo the last thing that was done for me, and only that."
            else:
                steps = self._last if said in commands.AGAIN else commands.parse(text, self.runner.apps.find,
                                                                                  lambda words: len(self.runner.eye.scene.matches(words)))
            if steps:
                self._last = None if back is not None else steps
                with self._lock:
                    self._local += 1
                threading.Thread(target=self._run_local, args=(text, steps, started, self.runner.hands.stops),
                                 daemon=True).start()
                return
        elif not self._awaiting:
            self.ui.status("Got it, adjusting…")
        note, self._last = "", None  # after this, "again" means what the model did
        if self._did_locally:
            note = "(Already done for the user since your last turn: " + "; ".join(self._did_locally) + ")\n"
            self._did_locally = []
        if not self.is_busy:
            self._acts = self.runner.by_model
            self.runner.begin(self.runner.hands.stops)
            self.runner.clear_approval()
        self.brain.ask(note + text)
        if self._awaiting and said.split()[:1] and said.split()[0] in commands.CHANGES:
            self.answer(False)  # after passing it on, so the model gets the refusal and the new words together

    def _take_back(self):
        """What the app itself did last, if that was a moment ago. Only once: after that, undo is the app's own in front."""
        back, self._back = self._back, None
        return back if time.perf_counter() - self._back_at < self.BACK_S else None

    def _can_take_back(self, what):
        self._back, self._back_at = what, time.perf_counter()

    def change_look(self, text: str) -> bool:
        """Changes how the app looks, if that is surely what was asked. Works at any time, also while Claude is busy."""
        if m := commands.SETTINGS.fullmatch(commands.plain(text)):
            self.ui.said(text)
            self.ui.settings(not m[1])
            return True
        if not self.looks:
            return False
        started = time.perf_counter()
        said = text
        if self.taught and not self._awaiting and (means := self.taught.meaning(text)):
            # What a phrase was taught to mean comes before anything that we would guess from it.
            self._look_at, text = float("-inf"), means
        # An open question comes first: there, "make it smaller" is about what the question asks.
        recent = started - self._look_at < self.LOOK_S and not self._awaiting
        if recent and commands.said_to_us(text) in commands.AGAIN:
            text = self._look_words
        try:
            done = self.looks.said(text, recent)
        except ValueError as e:
            done = str(e)
        if done is None:
            self._look_at = float("-inf")
            return False
        self._look_at, self._look_words, self._last = started, text, None
        self._did_locally = [*self._did_locally[-9:], text]
        self.ui.said(said)
        self.ui.reply(done)
        self.timings.add("look", started)
        return True

    def learn(self, text: str) -> bool:
        """Learns, forgets or lists what the person taught us, if that is what was asked."""
        if not self.taught or self._awaiting:
            return False
        said = commands.said_to_us(text)
        if said in commands.PICTURES_OFF | commands.PICTURES_ON:
            self.pictures(said in commands.PICTURES_ON)
            self.ui.said(text)
            self.ui.reply("Claude can see pictures on your screen while it works." if said in commands.PICTURES_ON else
                          "Claude no longer gets pictures, only words. Say “you can see pictures” to change that.")
            return True
        try:
            done = self.taught.said(text)
        except (ValueError, OSError) as e:
            done = str(e)
        if done is None:
            return False
        self.ui.said(text)
        self.ui.reply(done)
        if self.taught.changed():
            self._can_take_back("taught")
        return True

    def notes(self) -> str:
        return self.taught.for_claude() if self.taught else ""

    def restyle(self, changes: dict) -> str:
        """The same for the model, from exact values."""
        return self.looks.restyle(changes)

    def _run_local(self, text, steps, started, asked):
        try:
            if not self.runner.begin(asked):
                return
            self.runner.run(steps, from_user=True, asked=asked)
        except Stopped:
            return
        except ValueError as e:
            self.ui.failed(str(e))
            return
        finally:
            with self._lock:
                self._local -= 1
        self._did_locally = [*self._did_locally[-9:], text]
        if commands.said_to_us(text) not in commands.BACK:
            self._can_take_back(steps)
        ms = self.timings.add("local_command", started)
        self.ui.reply(f"Done in {ms / 1000:.2f} s")

    def stop(self, why: str):
        self.runner.hands.halt()
        self.runner.clear_approval()
        with self._lock:
            self._pending = ""
            if self._join_timer:
                self._join_timer.cancel()
                self._join_timer = None
        if self._awaiting:
            self.answer(False)
        with self._lock:
            self._after_stop = ""
            self._stopping = self.is_busy
        if self.is_busy:
            self.brain.interrupt()
        self.ui.draw([])
        self.ui.reply(why)

    def takeover(self):
        if self.working and not self._awaiting and not self.runner.hands.stop.is_set():
            self.stop("I paused so that we don't both type. Say “continue” when you want me to carry on."
                      if self.is_busy and self.runner.hands.pointer is not None else "You have control. Say “continue” when you want me to carry on." if self.is_busy
                      else "Stopped. You have control.")

    @property
    def answered(self) -> bool:
        """Whether the last question got an answer at all."""
        return self._answered.is_set()

    def answer(self, yes: bool):
        self._answer = yes
        self._answered.set()

    # Events from the brain
    def approval(self, summary: str) -> bool:
        if self.runner.hands.stop.is_set():
            return False
        self._answer = False
        self._answered.clear()
        self._awaiting = True
        self.ui.ask(summary)
        try:
            return self._answered.wait(timeout=120) and self._answer and not self.runner.hands.stop.is_set()
        finally:
            self._awaiting = False
            self.ui.ask("")

    def busy(self, on: bool):
        self.is_busy = on
        self.ui.busy(on)
        if on:
            return
        if self.runner.by_model != self._acts:
            self._can_take_back("model")
        with self._lock:
            self._stopping, text, self._after_stop = False, self._after_stop, ""
        if text:
            self.submit(text)

    def status(self, text: str):
        if not text.startswith("("):
            self.ui.status(text)

    def reply(self, text: str):
        self.ui.reply("" if text.strip().strip(".").lower() == "(not for me)" else text)

    def failed(self, text: str):
        self.ui.failed(text)

    def draw(self, shapes: list[dict]):
        self.ui.draw(shapes)
