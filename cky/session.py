"""Decides what happens with each phrase: stop, answer an approval, run locally, or ask the model."""
import re
import sys
import threading
import time
from contextlib import contextmanager

from . import arrange, browser, commands, computer, day, pages, quickkeys, rolling, selection
from .dictation import HOW, Dictation, asks_to_start
from .hands import Stopped

DEAF = ("I stopped, because the stop keys don't reach me right now. "
        + ("An app that runs as administrator may be in front. Click another window, then ask again."
           if sys.platform == "win32" else "Quit and start the app again."))


class Session:
    JOIN_S = 2.5  # how long to wait for the rest of an unfinished phrase
    BACK_S = 120  # how long "undo that" can mean the last thing the app did
    LOOK_S = 60   # how long "it" can still mean the app itself, after a change to its look

    def __init__(self, runner, ui, timings, looks=None, taught=None):
        self.runner, self.ui, self.timings, self.looks, self.taught = runner, ui, timings, looks, taught
        self._look_at, self._look_words = float("-inf"), ""
        self._back, self._back_at = None, 0.0  # what "undo that" takes back: steps, "taught" or "model"
        self._acts = 0
        self.speaker = None              # says the answers out loud (speaker.py)
        self.aloud = lambda on=None: False  # whether it should, and with on it switches that
        self._to_say = self._last_reply = ""
        self.pictures = lambda on: None  # switches pictures for Claude on or off
        self.numbers = None              # numbers on what can be clicked (numbers.py)
        self.reading = None              # reads the screen out loud (reading.py)
        self.quick = None                # sums, units and dates (quick.py)
        self.snippets = None             # texts kept under a name (snippets.py)
        self.notes = None                # what was noted by voice (notes.py)
        self.lists = None                # shopping and other lists (lists.py)
        self.copying = None              # copies what can be seen (copying.py)
        self.timers = None               # timers and reminders (timers.py)
        self.lookout = None              # waits for words on the screen (lookout.py)
        self.shut = False                # true while nothing may be asked at all (guard.py)
        self.dictation = None            # while what is said gets typed
        self.on_dictation = lambda on: None  # tells the microphone
        self.on_deaf = lambda: None          # turns it off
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
        if self.shut:
            return
        if (dictation := self.dictation) and not self._awaiting:
            return dictation.heard(text)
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
        if self.shut:
            return
        started = time.perf_counter()
        self.hush()
        said = commands.said_to_us(text)
        if self._awaiting:
            if said in commands.APPROVE:
                return self.answer(True)
            if said in commands.DECLINE:
                return self.answer(False)
        if said in commands.STOP:
            return self.stop("Stopped.")
        if (roll := self.runner and self.runner.roll) and not self._awaiting:
            if done := roll.said(text):
                self.ui.said(text)
                return self.ui.status(done)
            roll.on = False  # something else is wanted now, and it can begin once the last notch is done
            end = time.perf_counter() + 1
            while self._local and time.perf_counter() < end:
                time.sleep(0.005)
        self.end_dictation()  # this was typed into our own bar, so it is a request
        if asks_to_start(text) and not self._awaiting:
            return self.start_dictation(text)
        if self.change_look(text) or self.learn(text):
            return
        self.ui.said(text)
        if self.taught and not self._awaiting and (means := self.taught.meaning(text)):
            text, said = means, commands.said_to_us(means)
        back = self._take_back() if said in commands.BACK and not self.working else None
        if back == "taught":
            return self.ui.reply(self.taught.undo())
        if back == "copied":
            return self.ui.reply(self.copying.undo())
        if back == "notes":
            return self.ui.reply(self.notes.undo())
        if back == "lists":
            return self.ui.reply(self.lists.undo())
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
                picked = self.numbers.steps(text) if self.numbers else None
                kept = self.snippets.steps if self.snippets else lambda part: None
                picked = picked or browser.steps(text, self.notes) or (self.notes.steps(text) if self.notes else None) or kept(text) or (self.quick.steps(text) if self.quick else None) or (self.lists.steps(text) if self.lists else None) or computer.steps(text) or pages.steps(text) or rolling.steps(text)
                steps = picked or self._last if picked or said in commands.AGAIN else commands.parse(text, self.runner.apps.find,
                                                                                  lambda words: len(self.runner.eye.scene.matches(words)), lambda part: computer.steps(part) or pages.steps(part) or kept(part))
            if steps and any(s.get("how") == "words" for s in steps[:-1]):
                steps = None  # there is more to do once Claude has done its part, so it does all of it
            if not steps and self.numbers:
                steps = self.numbers.choose(text)
                if isinstance(steps, str):  # it has put numbers on what could be meant
                    self._last = None
                    return self.ui.reply(steps)
            if steps:
                if self.numbers:
                    self.numbers.hide()
                self._last = None if back is not None else steps
                with self._lock:
                    self._local += 1
                if steps[0]["do"] == "roll":
                    self.ui.status("Scrolling. Say “faster”, “slower” or “stop”.")
                threading.Thread(target=self._run_local, args=(text, steps, started, self.runner.hands.stops),
                                 daemon=True).start()
                return
        elif not self._awaiting:
            self.ui.status("Got it, adjusting…")
        self._ask_claude(text)
        if self._awaiting and said.split()[:1] and said.split()[0] in commands.CHANGES:
            self.answer(False)  # after passing it on, so the model gets the refusal and the new words together

    def _ask_claude(self, text: str, asked: int | None = None, chosen: str = ""):
        """asked: how often the person had said stop when this was said, if that was a while ago. chosen: the selected text it is about."""
        note, self._last = "", None  # after this, "again" means what the model did
        if self._did_locally:
            note = "(Already done for the user since your last turn: " + "; ".join(self._did_locally) + ")\n"
            self._did_locally = []
        if self.numbers:
            note += self.numbers.for_claude(text)
            self.numbers.hide()
        if not self.is_busy:
            self._acts = self.runner.by_model
            if not self.runner.begin(self.runner.hands.stops if asked is None else asked) and asked is not None:
                return
            self.runner.clear_approval()
        if chosen or not self.is_busy:
            self.runner.chosen = chosen
        self.brain.ask(note + text + (selection.for_claude(chosen) if chosen else ""))

    # Dictation
    def shut_down(self):
        """Ends all work, and takes no more."""
        self.shut = True
        self.stop("Stopped.")

    def start_dictation(self, text: str):
        self.ui.said(text)
        if self.working:
            return self.ui.reply("I'm still working. Say “stop” first, or ask again when I'm done.")
        self._last = self._back = None
        self.dictation = Dictation(self)
        self.on_dictation(True)
        self.ui.status(HOW)

    def end_dictation(self):
        dictation, self.dictation = self.dictation, None
        if dictation:
            self.on_dictation(False)
            dictation.close()

    def dictated(self, text: str):
        """It has ended, and everything is typed."""
        if text.strip():
            # So that "make that friendlier" is clear to Claude.
            self._did_locally = [*self._did_locally[-9:], f"typed what the user dictated: “{text.strip()[-1500:]}”"]
        if not self.runner.hands.stop.is_set() and not self.dictation:
            words = len(text.split())
            self.ui.reply(f"No longer dictating. I typed {words} word{'' if words == 1 else 's'}." if words else "No longer dictating.")

    @contextmanager
    def acting(self):
        """While this lasts, the person's own typing stops us."""
        with self._lock:
            self._local += 1
        try:
            yield
        finally:
            with self._lock:
                self._local -= 1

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
        """Learns, forgets or lists what the person taught us, or watches for words, if that is what was asked."""
        if not self.taught or self._awaiting:
            return False
        said = commands.said_to_us(text)
        if said in commands.PICTURES_OFF | commands.PICTURES_ON:
            self.pictures(said in commands.PICTURES_ON)
            self.ui.said(text)
            self.ui.reply("Claude can see pictures on your screen while it works." if said in commands.PICTURES_ON else
                          "Claude no longer gets pictures, only words. Say “you can see pictures” to change that.")
            return True
        if quickkeys.DEAF.fullmatch(said):
            self.ui.said(text)
            self.ui.reply("The microphone is off. Click the dot on the bar to turn it on again.")
            self.on_deaf()
            return True
        if (answer := quickkeys.small_talk(said)) and not self.taught.meaning(text):  # someone may have taught us what to do in the morning
            self.ui.said(text)
            self.reply(answer)
            return True
        if self.notes and (done := self._note_said(text)):  # before the others, as a note can be about anything
            self.ui.said(text)
            self.ui.reply(done)
            if self.notes.changed():
                self._can_take_back("notes")
            return True
        if self.speaker and said in commands.ALOUD | commands.SILENT | commands.REPEAT:
            self.ui.said(text)
            self._say_or_not(said)
            return True
        if self.reading and not self.working and (done := self.reading.said(text)):
            self.ui.said(text)
            self.ui.reply(done)
            return True
        if self.numbers and (done := self.numbers.said(text)):
            self.ui.said(text)
            self.ui.reply(done)
            return True
        about = selection.steps(commands.FILLER.sub("", commands.CALLED.sub("", text.strip()))) or [{}]
        if self.timers and about[0].get("how") != "remind" and (done := self.timers.said(text)):
            self.ui.said(text)
            self.ui.reply(done)
            return True
        if done := day.told(text, self.timers, self.lists):
            self.ui.said(text)
            self.reply(done)
            return True
        if self.lookout and (done := self.lookout.said(text)):
            self.ui.said(text)
            self.ui.reply(done)
            return True
        if self.copying and not self.working and (done := self.copying.said(text)):
            self.ui.said(text)
            self.ui.reply(done)
            if self.copying.changed():
                self._did_locally = [*self._did_locally[-9:], f"“{text}”: copied that from the screen to the clipboard"]
                self._can_take_back("copied")
            return True
        apps = getattr(self.runner, "apps", None)
        if apps and (answer := arrange.told_open(re.sub(r" please$", "", said), lambda: apps.windows())):
            self.ui.said(text)
            self.ui.reply(answer)
            return True
        if answer := pages.said(text, self.runner.selection.clipboard if getattr(self.runner, "selection", None) else None):
            self.ui.said(text)
            self.ui.reply(answer)
            return True
        if answer := computer.said(text):
            self.ui.said(text)
            self.reply(answer)
            return True
        if self.lists and (done := self._list_said(text)):
            self.ui.said(text)
            self._did_locally = [*self._did_locally[-9:], f"answered “{text}” with “{done}”"]
            self.reply(done)
            if self.lists.changed():
                self._can_take_back("lists")
            return True
        try:
            done = (self.snippets.said(text) if self.snippets else None) or self.taught.said(text)
        except (ValueError, OSError) as e:
            done = str(e)
        if done is None and self.quick and not self.working and (answer := self.quick.said(text)):
            self.ui.said(text)
            self._did_locally = [*self._did_locally[-9:], f"answered “{text}” with “{answer}”"]
            self.reply(answer)
            return True
        if done is None:
            return False
        self.ui.said(text)
        self.ui.reply(done)
        if self.taught.changed():
            self._can_take_back("taught")
        return True

    def _note_said(self, text: str) -> str | None:
        try:
            return self.notes.said(text)
        except ValueError as e:
            return f"I didn't note that: {e}."
        except OSError as e:
            return f"I can't save your notes: {e}"

    def _list_said(self, text: str) -> str | None:
        try:
            return self.lists.said(text)
        except OSError as e:
            return f"I can't save your lists: {e}"

    def _say_or_not(self, said: str):
        self.hush()
        if not self.speaker.voice:
            return self.ui.reply("This computer has no voice that I can use.")
        if said in commands.REPEAT:
            self.ui.reply(self._last_reply or "I haven't said anything yet.")
            if not self.working:
                self.speaker.say(self._last_reply)
            return
        on = said in commands.ALOUD
        self.aloud(on)
        done = "I'll say my answers out loud. Say “stop talking” to end that." if on else "I'll answer on the bar only."
        self.ui.reply(done)
        if on and not self.working:
            self.speaker.say("I'll say my answers out loud.")

    def hush(self):
        self._to_say = ""
        if self.speaker:
            self.speaker.hush()

    def _tell(self, text: str):
        """Out loud too, if that is wanted. Never while work goes on, when the microphone has to hear “stop”."""
        if text and self.speaker and self.aloud() and not self._stopping:
            if self.working or self._awaiting:
                self._to_say = text
            elif not self.dictation:
                self.speaker.say(text)

    def spotted(self, text: str) -> bool:
        """The lookout has news. An open question comes first, so then it is told a little later."""
        if self._awaiting or self.shut:
            return False
        self.ui.reply(text)
        self.ui.beep()
        self._tell(text)
        return True

    def due(self, text: str) -> bool:
        """A timer is up. This shows the bar if it was closed, but turns on neither the microphone nor the watcher."""
        if self._awaiting or self.shut:
            return False
        self.ui.appear()
        return self.spotted(text)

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
            if not (isinstance(e.__cause__, selection.Nothing) and steps[-1].get("how") in ("list", "words") and len(steps) == 1):
                self.ui.failed(str(e))
                return
            steps = None  # "this" is something that is on the screen, which takes Claude's eyes
        finally:
            with self._lock:
                self._local -= 1
        if steps is None:
            return self._ask_claude(text, asked)
        if chosen := steps[-1].get("chosen"):
            return self._ask_claude(text, asked, chosen)
        self._did_locally = [*self._did_locally[-9:], text]
        if commands.said_to_us(text) not in commands.BACK:
            self._can_take_back(steps)
        ms = self.timings.add("local_command", started)
        told = [s["told"] for s in steps if "told" in s]
        if told != [""]:
            self.ui.reply(" ".join(told) or f"Done in {ms / 1000:.2f} s")

    def stop(self, why: str, watching: bool = False):
        """watching: go on waiting for words on the screen, which is no act."""
        self.runner.hands.halt()
        self.hush()
        if self.lookout and not watching:
            self.lookout.clear()
        self.end_dictation()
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
        if self.numbers:
            self.numbers.hide()
        self.ui.draw([])
        self.ui.reply(why)

    def takeover(self):
        if (dictation := self.dictation) and not self.working:
            dictation.touched()
        if self.working and not self._awaiting and not self.runner.hands.stop.is_set():
            self.stop("I paused so that we don't both type. Say “continue” when you want me to carry on."
                      if self.is_busy and self.runner.hands.pointer is not None else "You have control. Say “continue” when you want me to carry on." if self.is_busy
                      else "Stopped. You have control.", watching=True)

    def can_be_stopped(self, hears) -> bool:
        """Asked before every act. Without working stop keys, nothing acts, and the work ends here."""
        if hears():
            return True
        self.stop(DEAF)
        return False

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
            return self.hush()
        if self.runner.by_model != self._acts:
            swapped = self.runner.by_model == self._acts + 1 and self.runner.replaced
            self._can_take_back(swapped if swapped and swapped[0].get("changed") else "model")
        with self._lock:
            self._stopping, text, self._after_stop = False, self._after_stop, ""
        if text:
            return self.submit(text)
        later, self._to_say = self._to_say, ""
        self._tell(later)

    def status(self, text: str):
        if not text.startswith("("):
            self.ui.status(text)

    def reply(self, text: str):
        text = "" if text.strip().strip(".").lower() == "(not for me)" else text
        self.ui.reply(text)
        self._last_reply = text or self._last_reply
        self._tell(text)

    def failed(self, text: str):
        self.ui.failed(text)
        self._tell(text)

    def draw(self, shapes: list[dict]):
        self.ui.draw(shapes)
