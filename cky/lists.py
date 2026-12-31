"""Lists by voice: "add milk and eggs to my shopping list", "what's on my shopping list?", "take milk off it". They are kept in
a small file on this computer, and need no Claude."""
import json
import re
from copy import deepcopy

from .commands import CALLED, FILLER
from .eye import norm

# These begin by themselves. Others need "make a list called ...", since "my mailing list" is something in another app.
KNOWN = {"shopping": True, "grocery": True, "packing": True, "gift": True, "christmas": True, "to do": False, "task": False, "bucket": False,
         "wish": False, "movie": True, "book": True}  # whether "a, b and c" are several things on it
SAME = {"todo": "to do", "to-do": "to do", "to dos": "to do", "todos": "to do", "to-dos": "to do", "groceries": "grocery", "tasks": "task", "gifts": "gift",
        "movies": "movie", "books": "book", "presents": "gift"}
_LIST = r"(?P<my>my |the |our )?(?P<name>[\w' -]+?) ?lists?"
ADD = [re.compile(p, re.I) for p in (rf"(?:add|put|write|note)(?: down)? (?P<what>.+?) (?:to|on|onto|in) {_LIST}(?: too| as well)?", rf"(?:on|to) {_LIST},? (?:add|put|write) (?P<what>.+)")]
TAKE = re.compile(rf"(?:remove|take|cross|delete|scratch|check|tick|strike)(?: off)? (?P<what>.+?)(?: off(?: of)?| from| out of| on) {_LIST}", re.I)
SHOW = re.compile(rf"(?:what(?:'s| is| do i have)(?: left)? (?:on|in)|(?:show|read|tell)(?: me)?(?: what's on)?|how many (?:things|items) (?:are )?on) {_LIST}(?: out loud| aloud| to me)?", re.I)
CLEAR = re.compile(rf"(?:clear|empty|delete|erase|reset|throw away) {_LIST}", re.I)
MAKE = re.compile(r"(?:make|create|start|begin)(?: me)? (?:a |an )?(?:new )?(?:list (?:called|named|for) (?:my |the )?(?P<a>[\w' -]+?)(?: list)?|(?P<b>[\w' -]+?) list)", re.I)
ALL = re.compile(r"(?:what lists do i have|(?:show|read|list)(?: me)? (?:all )?(?:of )?my lists|what are my lists)", re.I)
TYPE = re.compile(rf"(?:type|paste|insert)(?: out)? {_LIST}(?: here| in here)?", re.I)
MEANT = re.compile(r"(?:this|that|it|these|those|them|him|her|everything|all)\b(?! (?:\w+ )*\w*(?:'s))", re.I)  # what is on the screen, which takes eyes


class Lists:
    MOST, LONGEST = 200, 200

    def __init__(self, path):
        self.path, self.last, self._before, self._changed = path, "", None, False
        self.all: dict[str, list[str]] = self._load()

    def _load(self) -> dict:
        try:
            read = json.loads(self.path.read_text("utf-8"))
            return {str(k): [str(x) for x in v][:self.MOST] for k, v in read.items() if isinstance(v, list)}
        except (OSError, ValueError, AttributeError):
            return {}

    def _keep(self, new: dict):
        """Saves first, so that nothing is said to be on a list that would be gone after a restart."""
        fresh = self.path.with_suffix(".new")
        fresh.write_text(json.dumps(new, indent=2, ensure_ascii=False), "utf-8")
        fresh.replace(self.path)
        self._before, self.all, self._changed = self.all, new, True

    def changed(self) -> bool:
        """Whether the last thing said changed a list, so that it can be taken back."""
        return self._changed

    def undo(self) -> str:
        if self._before is None:
            return "There is nothing to take back."
        self._keep(self._before)
        self._before = None
        return "Your lists are as they were before that."

    def _name(self, m: re.Match, begin: bool = False) -> str | None:
        """The list that is meant, if it is one of ours."""
        name = re.sub(r"\s+", " ", m["name"].lower()).strip()
        name = SAME.get(name, name)
        mine = (m["my"] or "").strip().lower() in ("my", "our")  # "the shopping list" may be one on the screen
        if name in self.all or begin and name in KNOWN and mine:
            return name
        if name in ("shopping", "grocery"):  # one and the same to most people
            other = "grocery" if name == "shopping" else "shopping"
            if other in self.all:
                return other
        return name if not begin and name in KNOWN and mine else None

    def said(self, text: str) -> str | None:
        """Changes or tells a list. None if this was about something else."""
        self._changed = False
        text = FILLER.sub("", CALLED.sub("", text.strip())).strip().rstrip(".!?, ").replace("’", "'")
        text = re.sub(r",? please$", "", re.sub(r"\s+", " ", text), flags=re.I)
        if self.last in self.all:  # "it" is the list that was just talked about
            text = re.sub(r"\b(off|from|to|on) (?:it|that list|the list)$", rf"\1 my {self.last} list", text, flags=re.I)
        if ALL.fullmatch(text):
            return "Your lists: " + ", ".join(f"{n} ({len(v)})" for n, v in self.all.items()) + "." if self.all else "You have no lists yet. Say “add milk to my shopping list”."
        if m := MAKE.fullmatch(text):
            name = (m["a"] or m["b"]).lower()
            name = SAME.get(name, name)
            if not m["a"] and name not in KNOWN:
                return None  # "make a numbered list" is about a document
            if name in self.all:
                return f"You have a {name} list already."
            self._keep({**self.all, name: []})
            self.last = name
            return f"Your {name} list is ready. Say “add … to my {name} list”."
        for add in ADD:
            if (m := add.fullmatch(text)) and not MEANT.match(m["what"]) and (name := self._name(m, begin=True)):
                return self._add(name, m["what"])
        if (m := TAKE.fullmatch(text)) and not MEANT.match(m["what"]) and (name := self._name(m)):
            return self._take(name, m["what"])
        if (m := CLEAR.fullmatch(text)) and (name := self._name(m)):
            if not self.all.get(name):
                return f"Your {name} list is empty already."
            self.last = name
            self._keep({**self.all, name: []})
            return f"Your {name} list is empty now. Say “undo that” to get it back."
        if (m := SHOW.fullmatch(text)) and (name := self._name(m)):
            self.last, things = name, self.all.get(name, [])
            return f"On your {name} list: {', '.join(things)}." if things else f"There is nothing on your {name} list."
        return None

    def add(self, called: str, things: list[str]) -> str:
        """Puts these on the list that is called this, such as "my shopping list"."""
        self._changed = False
        m = re.fullmatch(_LIST, called, re.I)
        if not (name := m and self._name(m, begin=True)):
            raise ValueError(f"I keep no list called “{called.removeprefix('my ').removesuffix(' list')}”. Say “make a list called …” first")
        return self._add(name, things if len(things) > 1 else things[0])

    def _add(self, name: str, what: str | list[str]) -> str:
        parts = what if isinstance(what, list) else re.split(r",\s*(?:and\s+)?|\s+and\s+", what) if KNOWN.get(name, False) else [what]
        things, have = list(self.all.get(name, [])), {norm(t) for t in self.all.get(name, [])}
        new = []
        for part in (re.sub(r"^(?:some|a few|also) ", "", p.strip(), flags=re.I)[:self.LONGEST] for p in parts):
            if part and norm(part) not in have:
                have.add(norm(part))
                new.append(part)
        self.last = name
        if not new:
            return f"That is on your {name} list already."
        if len(things) + len(new) > self.MOST:
            return f"Your {name} list is full. It holds {self.MOST} things."
        self._keep({**self.all, name: things + new})
        return f"Added to your {name} list: {', '.join(new)}. It has {len(things + new)} thing{'' if len(things + new) == 1 else 's'} on it."

    def _take(self, name: str, what: str) -> str:
        things, gone = list(self.all.get(name, [])), []
        for part in [what] if any(norm(what) == norm(t) for t in things) else re.split(r",\s*(?:and\s+)?|\s+and\s+", what):
            want = re.sub(r"^(?:the|some) ", "", norm(part))
            fits = [t for t in things if norm(t) == want] or [t for t in things if f" {want} " in f" {norm(t)} "]
            if want and len(fits) == 1:
                things.remove(fits[0])
                gone.append(fits[0])
            elif len(fits) > 1:
                return f"Which one: {', '.join(fits)}?"
        self.last = name
        if not gone:
            return f"“{what}” is not on your {name} list."
        self._keep({**self.all, name: things})
        return f"Taken off your {name} list: {', '.join(gone)}. " + (f"{len(things)} left." if things else "Nothing is left on it.")

    def steps(self, text: str) -> list[dict] | None:
        """Typing a list where the person is writing. On one line, since a new line sends the message in many apps."""
        m = TYPE.fullmatch(FILLER.sub("", CALLED.sub("", text.strip())).strip().rstrip(".!?"))
        name = m and self._name(m)
        return [{"do": "type", "text": ", ".join(self.all[name])}] if name and self.all.get(name) else None
