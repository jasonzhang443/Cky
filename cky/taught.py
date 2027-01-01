"""What the person has taught the app: phrases of their own, and things to remember. Kept in taught.json.

A phrase stands for the words it was taught with. Those run as if they had just been said, so stopping and
approvals work as always. Things to remember are given to Claude with a request. The idea of the person's own
standing notes comes from Freefall (https://github.com/walidboulanouar/freefall). The code is our own.
"""
import json
import os
import re
import threading

from .commands import AGAIN, APPROVE, CALLED, DECLINE, SHORTCUTS, STOP, plain

MOST, LONGEST = 50, 300
VERBS = ("open|click|type|press|go to|switch to|scroll|search|play|close|turn|mute|show|find|write|start|run|make|read|"
         "tell|check|take|create|put|reply|draft|look up")
# With a comma or quotes the split is clear. Without, the first word that asks for something starts the second half.
TEACH = [re.compile(p, re.I | re.S) for p in (
    r"(?:when(?:ever)?|if|every time) i say [\"“](.+?)[\"”][\s,]*(?:it means |that means |then |please |you should |i want you to )?(.+)",
    r"(?:when(?:ever)?|if|every time) i say ([^,.:]+)[,.:]\s*(?:it means |that means |then |please |you should |i want you to )?(.+)",
    r"(?:when(?:ever)?|if|every time) i say (.+?)\s+(?:it means |that means |you should |i want you to )(.+)",
    rf"(?:when(?:ever)?|if|every time) i say (.+?)\s+(?:then |please )?((?:{VERBS})\b.+)")]
NOTE = re.compile(r"(?:please )?(?:(?:remember|keep in mind|note)(?: that\b|(?= (?:my|i|i'm|i am|our|we)\b))|(from now on|always|never|in [\w ]{2,24},? (?:always|never))\b),?\s*(.+)", re.I | re.S)
FORGET = re.compile(r"(?:please )?forget (?:about |the phrase |that |what i said about )?(.+)", re.I | re.S)
EVERYTHING = {"everything i taught you", "everything i told you", "everything you learned", "all my phrases"}
SHOW = {"what have you learned", "what did you learn", "what did i teach you", "what have i taught you", "what do you remember",
        "show my phrases", "list my phrases", "what are my phrases"}
SECRET = re.compile(r"\b(?:password|passcode|pin code|pin is|card number|security code|cvv|social security|secret key|api key)\b|(?:\d[ -]?){12,}", re.I)
HELP = {"help", "what can i say", "what can you do", "what do you do", "how do i use you", "how does this work"}
HELP_TEXT = ("Try: “open Chrome”, “open YouTube”, “open my downloads”, “find the file called budget”, “scroll down”, “keep scrolling”, “click Save”, “type hello”, or a whole task, such as “write a thank-you note in "
             "Notes”. “Show numbers” lets you click anything by its number. Teach me: “when I say good morning, open Slack and Chrome”. Change me: “make yourself bigger”. "
             "“Tell me when it says Done” and “tell me when the total changes” watch the screen for you. “Start dictating” types what you say, “type a heart emoji” types one, and “speak your answers” makes me talk. “Read this to me” reads the page. “Make this uppercase” and “add up these numbers” work on text you have selected, and “fix the spelling” or “make this friendlier” has Claude rewrite it. “Save this as my address” keeps it, and “insert my address” pastes it. “Remind me about this in an hour” works with it too. “Start a stopwatch” and “flip a coin” work too. "
             "I also do timers, lists and sums: “set a timer for 10 minutes”, “remind me every day at 9 to stretch”, “start a focus session”, “what's on today?”, “open the Bluetooth settings”, “add milk to my shopping list”, “take a note: the spare key is with Ada”, “save this page for later”, “what's 15% of 240?”, “what time is it in Tokyo?”. “Put this window on the left half” arranges windows. “What windows are open?” lists them. “Copy the email address” takes it from the screen. “Undo that” takes back what I did last. "
             "“Stop” or Esc twice always stops me.")


class Taught:
    def __init__(self, path):
        self.on_change = lambda: None
        self.path, self._lock = path, threading.Lock()
        self._new = False
        self._before = None  # what was kept before the last change
        self.phrases, self.notes = {}, []  # what is said, in plain words -> (as it was said, what it stands for)
        try:
            raw = json.loads(path.read_text("utf-8"))
            for said, means in raw["phrases"].items():
                if plain(said) and isinstance(means, str):
                    self.phrases[plain(said)] = (said, means)
            self.notes = [n for n in raw["notes"] if isinstance(n, str)]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    def changed(self) -> bool:
        """Whether the last thing said changed what is kept."""
        was, self._new = self._new, False
        return was

    def undo(self) -> str:
        if self._before is None:
            return "There's nothing I learned to take back."
        with self._lock:
            (self.phrases, self.notes), self._before = self._before, None
            self._save()
        return "Taken back. What you taught me is as it was before."

    def _save(self):
        fresh = self.path.with_suffix(".new")
        fresh.write_text(json.dumps({"phrases": dict(self.phrases.values()), "notes": self.notes}, indent=2,
                                    ensure_ascii=False), "utf-8")
        os.replace(fresh, self.path)
        self.on_change()

    # From the settings window
    def teach(self, said: str, means: str) -> str:
        with self._lock:
            self._before = None  # "undo that" is about what was said, not about this window
            return self._teach(said.strip(" .,!?\"“”"), means.strip())

    def remember(self, note: str) -> str:
        with self._lock:
            self._before = None
            return self._remember(" ".join(note.split()))

    def remove(self, phrase: str = "", note: str = ""):
        with self._lock:
            self._before = None
            self.phrases.pop(plain(phrase), None)
            self.notes = [n for n in self.notes if n != note]
            self._save()

    def clear(self):
        with self._lock:
            self._before, self.phrases, self.notes = None, {}, []
            self._save()

    def said(self, text: str) -> str | None:
        """Answers if this teaches, forgets or asks about something. Otherwise None."""
        text = CALLED.sub("", text.strip()).strip()
        low = plain(text)
        if low in HELP:
            return HELP_TEXT
        if low in SHOW:
            return self.list()
        with self._lock:
            before = dict(self.phrases), list(self.notes)
            try:
                return self._change(text)
            finally:
                if before != (self.phrases, self.notes):
                    self._before, self._new = before, True

    def _change(self, text: str) -> str | None:
        for pattern in TEACH:
            if m := pattern.fullmatch(text):
                return self._teach(m[1].strip(" .,!?\"“”"), m[2].strip().strip("\"“”"))
        if m := NOTE.fullmatch(text):
            return self._remember(f"{m[1]} {m[2]}" if m[1] else m[2])
        if m := FORGET.fullmatch(text):
            return self._forget(plain(m[1]))
        return None

    def _teach(self, said: str, means: str) -> str:
        key = plain(said)
        if not key or key in STOP | APPROVE | DECLINE | AGAIN | HELP | SHOW:
            raise ValueError(f"“{said}” already has a meaning that can't change. Please pick other words.")
        if SECRET.search(means):
            raise ValueError("I don't keep passwords or card numbers.")
        if key not in self.phrases and len(self.phrases) >= MOST or len(means) > LONGEST:
            raise ValueError("That is more than I can keep. Please make it shorter, or forget another phrase first.")
        known = key in self.phrases or key in SHORTCUTS
        self.phrases[key] = (said, means)
        self._save()
        return f"{'Changed' if known else 'Learned'}: “{said}” now means “{means.rstrip('.')}”."

    def _remember(self, note: str) -> str:
        if SECRET.search(note):
            raise ValueError("I don't keep passwords or card numbers.")
        if len(self.notes) >= MOST or len(note) > LONGEST:
            raise ValueError("That is more than I can keep. Please make it shorter, or tell me to forget something first.")
        if plain(note) not in map(plain, self.notes):
            self.notes.append(note)
            self._save()
        return f"I'll remember: {note}"

    def _forget(self, words: str) -> str | None:
        if words in EVERYTHING:
            self.phrases, self.notes = {}, []
            self._save()
            return "I forgot everything you taught me."
        if words in self.phrases:
            said, _ = self.phrases.pop(words)
            self._save()
            return f"Forgot the phrase “{said}”."
        found = [n for n in self.notes if f" {words} " in f" {plain(n)} "]
        if len(found) == 1:
            self.notes.remove(found[0])
            self._save()
            return f"Forgot: {found[0]}"
        if found:
            return "Which one? " + " / ".join(found[:5])
        return None

    def list(self) -> str:
        if not self.phrases and not self.notes:
            return "Nothing yet. Try “when I say good morning, open Slack and Chrome”, or “remember that my sister is called Mia”."
        return "\n".join([*(f"“{said}” means “{means.rstrip('.')}”" for said, means in self.phrases.values()), *self.notes])

    def meaning(self, text: str) -> str | None:
        """The words that a taught phrase stands for."""
        found = self.phrases.get(plain(text)) or self.phrases.get(plain(CALLED.sub("", text.strip())))
        return found and found[1]

    def for_claude(self) -> str:
        return "\n".join(f"- {n}" for n in self.notes)
