"""Notes by voice: "Take a note: the spare key is with Ada". "Read my notes" and "Find my note about the key" tell them again.

They are kept in a small file on this computer. Claude is not told what is in them.
"""
import json
import re
from datetime import date, datetime

from .eye import norm
from .snippets import _plain
from .taught import SECRET

_NOTE = r"(?:quick |new |short |little )?note"
_SAYS = r"(?:: ?| - | ?, ?| that | saying (?:that )?| to (?:self|myself)(?:: ?|, ?| that | )| for (?:me|myself)(?:: ?|, ?| that ))"
ADD = [re.compile(p, re.I) for p in (
    rf"(?:please )?(?:take|make|add|write|save|leave|record)(?: me)?(?: down)? (?:a |another |this |one more ){_NOTE}{_SAYS}(?P<what>.+)",
    # Without a word in between, only what can't be about another app or a text for someone: "take a note in Word", "write a note to Ada".
    rf"take(?: down)? (?:a |another ){_NOTE} (?!(?:in|on|at|for|with|of|from|to|about|and|here|there|down|pad|app)\b)(?P<what>\w+ .+)",
    rf"make a {_NOTE} (?P<what>to (?!my\b|our\b|the\b|him\b|her\b|them\b|everyone\b)[a-z]+ .+)",
    rf"(?:{_NOTE} to (?:self|myself)|new note)(?:: ?|, ?| that | )(?P<what>.+)",
    r"(?:jot|write) (?:this )?down(?:: ?|, ?| that )(?P<what>.+)")]
HOW = re.compile(rf"(?:take|make|add) (?:a |another ){_NOTE}|new note|note to (?:self|myself)", re.I)
MEANT = re.compile(r"(?:this|that|it|these|those|them)(?: (?:down|here|too|please))?", re.I)  # what is on the screen, which takes eyes
_DAY = r"(?: (?P<day>today|yesterday|this week))?"
ALL = re.compile(rf"(?:read|show|tell|list|give)(?: me)? (?:all )?(?:of )?my notes(?: from)?{_DAY}(?: out loud| aloud| to me)?|what(?:'s| is| are)(?: in)? my notes(?: from)?(?: (?P<day2>today|yesterday|this week))?"
                 r"|what (?:did i|have i) (?:note|noted|write down|jot down)(?: down)?(?: (?P<day3>today|yesterday|this week))?", re.I)
LAST = re.compile(r"(?:read|show|tell|give)(?: me)? my (?:last|latest|newest) note(?: to me| out loud| aloud)?|what(?:'s| is| was) my (?:last|latest|newest) note", re.I)
ABOUT = re.compile(r"(?:find|read|show|look for|search for|get|what(?:'s| is| was))(?: me)? (?:my|the) notes? (?:about|on|with|for|that says) (?P<what>.+)"
                   r"|what did i (?:note|write down|jot down)(?: down)? about (?P<what2>.+)|search my notes for (?P<what3>.+)", re.I)
DROP = re.compile(r"(?:delete|remove|erase|forget|throw away) my (?:(?P<last>last|latest|newest) note|notes? (?:about|on|with|for|that says) (?P<what>.+))", re.I)
CLEAR = re.compile(r"(?:delete|remove|erase|clear|throw away) (?:all )?(?:of )?my notes", re.I)
TYPE = re.compile(r"(?:type|insert|paste)(?: out)? my (?:(?P<last>last|latest|newest) note|note (?:about|on|with|for|that says) (?P<what>.+?))(?: here| in here)?", re.I)
SMALL = {"the", "a", "an", "my", "of", "to", "for", "with", "and", "in", "on", "is"}


def _when(at: str, today: date) -> str:
    try:
        when = datetime.fromisoformat(at)
    except ValueError:
        return "some time ago"
    days = (today - when.date()).days
    day = "today" if days == 0 else "yesterday" if days == 1 else f"{when:%A}" if 1 < days < 7 else f"{when.day} {when:%B}" + (f" {when.year}" if when.year != today.year else "")
    return f"{day} at {when.hour % 12 or 12}:{when:%M} {'AM' if when.hour < 12 else 'PM'}"


class Notes:
    MOST, LONGEST, TOLD = 500, 5000, 5

    def __init__(self, path, now=datetime.now):
        self.path, self.now, self._before, self._changed = path, now, None, False
        try:
            self.all = [{"at": str(n["at"]), "text": n["text"]} for n in json.loads(path.read_text("utf-8")) if isinstance(n["text"], str)]
        except FileNotFoundError:
            self.all = []
        except (OSError, ValueError, KeyError, TypeError):
            self.all = []
            try:
                path.replace(path.with_suffix(".damaged"))  # so that the next note does not write over the old ones
            except OSError:
                pass

    def _keep(self, new: list[dict]):
        """Saves first, so that nothing is said to be noted that would be gone after a restart."""
        fresh = self.path.with_suffix(".new")
        fresh.write_text(json.dumps(new, indent=2, ensure_ascii=False), "utf-8")
        fresh.replace(self.path)
        self._before, self.all, self._changed = self.all, new, True

    def changed(self) -> bool:
        """Whether the last thing said changed the notes, so that it can be taken back."""
        return self._changed

    def undo(self) -> str:
        if self._before is None:
            return "There is nothing to take back."
        self._keep(self._before)
        self._before = None
        return "Your notes are as they were before that."

    def add(self, text: str, link: bool = False) -> str:
        self._changed = False
        text = text.strip()
        if SECRET.search(re.sub(r"https?://\S+", "", text) if link else text):  # the address of a page can have a long number in it
            raise ValueError("I don't keep passwords or card numbers")
        if len(text) > self.LONGEST:
            raise ValueError("that is too much for a note")
        if len(self.all) >= self.MOST:
            raise ValueError(f"I can keep {self.MOST} notes, and you have that many")
        self._keep([*self.all, {"at": self.now().isoformat(timespec="minutes"), "text": text[:1].upper() + text[1:]}])
        return f"Noted: {self._short(text[:1].upper() + text[1:])}"

    @staticmethod
    def _short(text: str, most: int = 200) -> str:
        text = " ".join(text.split())
        return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " …"

    def find(self, words: str) -> list[dict]:
        wanted = [w for w in norm(words).split() if w not in SMALL] or norm(words).split()
        return [n for n in self.all if wanted and all(any(h.startswith(w) or len(h) > 3 and w == h + "s" for h in norm(n["text"]).split()) for w in wanted)]

    def _tell(self, notes: list[dict]) -> str:
        today, newest = self.now().date(), notes[::-1][:self.TOLD]
        told = "\n".join(f"{(when := _when(n['at'], today))[:1].upper() + when[1:]}: {self._short(n['text'], 200 if len(notes) > 1 else 1000)}" for n in newest)
        return told + (f"\nThere are {len(notes) - len(newest)} more. Say “find my note about …” for an older one." if len(notes) > len(newest) else "")

    def _from(self, day: str | None) -> list[dict]:
        if not day:
            return self.all
        today, out = self.now().date(), []
        for n in self.all:
            try:
                ago = (today - datetime.fromisoformat(n["at"]).date()).days
            except ValueError:
                continue
            if ago == 0 and day == "today" or ago == 1 and day == "yesterday" or 0 <= ago <= today.weekday() and day == "this week":
                out.append(n)
        return out

    def said(self, text: str) -> str | None:
        """Keeps, tells or deletes a note. None if this was about something else."""
        self._changed = False
        text = _plain(text)
        for add in ADD:
            if m := add.fullmatch(text):
                return None if MEANT.fullmatch(m["what"].strip()) else self.add(re.sub(r"^to (?=\w)", "", m["what"].strip(" ,:")))
        if HOW.fullmatch(text):
            return "What should it say? Say it in one go, such as “take a note: the spare key is with Ada”."
        if m := ALL.fullmatch(text):
            day = (m["day"] or m["day2"] or m["day3"] or "").lower()
            return self._tell(found) if (found := self._from(day)) else f"You noted nothing {day}." if day else "You have no notes here yet. Say “take a note: the spare key is with Ada”."
        if LAST.fullmatch(text) and self.all:
            return self._tell(self.all[-1:])
        if (m := ABOUT.fullmatch(text)) and self.all:  # otherwise they are in another app
            what = m["what"] or m["what2"] or m["what3"]
            return self._tell(found) if (found := self.find(what)) else f"I have no note about “{what}”."
        if CLEAR.fullmatch(text) and self.all:
            count = len(self.all)
            self._keep([])
            return f"I deleted your {count} note{'' if count == 1 else 's'}. Say “undo that” to get {'it' if count == 1 else 'them'} back."
        if (m := DROP.fullmatch(text)) and self.all:
            found = self.all[-1:] if m["last"] else self.find(m["what"])
            if not found:
                return f"I have no note about “{m['what']}”."
            if len(found) > 1:
                return "Which one? Use more of its words.\n" + self._tell(found)
            self._keep([n for n in self.all if n is not found[0]])
            return f"Deleted: {self._short(found[0]['text'])}"
        return None

    def steps(self, text: str) -> list[dict] | None:
        """Typing a note where the person is writing. On one line, since a new line sends the message in many apps."""
        if not (m := TYPE.fullmatch(_plain(text))) or not self.all:
            return None
        found = self.all[-1:] if m["last"] else self.find(m["what"])
        return [{"do": "type", "text": " ".join(found[0]["text"].split())}] if len(found) == 1 else None
