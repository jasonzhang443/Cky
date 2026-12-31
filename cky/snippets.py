"""Texts to type again and again: select one and say "Save this as my address". Later "Insert my address" pastes it wherever you are typing.

They are kept in a small file on this computer. Claude is not told what is in them.
"""
import json
import re

from .commands import CALLED, FILLER
from .selection import _IT as PICKED
from .taught import SECRET

_X = r"(?![\w ]*(?:background|wallpaper|picture|photo))(?P<x>[^\W_][\w'’ -]{1,38})"
SAVE = re.compile(rf"(?:save|keep|store|remember) (?:(?P<copied>what i(?:'ve| have)? (?:just )?copied|the clipboard|what's on the clipboard)|{PICKED}) (?:as|under) my {_X}", re.I)
INSERT = re.compile(rf"(?:type|insert|paste|enter|write|put|add|fill)(?: in| out)? my {_X}?(?: (?:here|in|there))?", re.I)
TELL = re.compile(rf"(?:what(?:'s| is)|show(?: me)?|read(?: me)?) my {_X}", re.I)
FORGET = re.compile(rf"(?:forget|delete|remove) my (?:saved )?{_X}", re.I)
LIST = re.compile(r"(?:what|which)(?: texts| snippets)? (?:have i|did i) saved?|(?:show|list)(?: me)? (?:my |the )?(?:saved texts|snippets)|what (?:are )?my (?:saved texts|snippets)(?: are)?", re.I)


def _plain(text: str) -> str:
    text = FILLER.sub("", CALLED.sub("", text.strip())).strip().rstrip(".!?,").replace("’", "'")
    return re.sub(r",? please$", "", re.sub(r"\s+", " ", text), flags=re.I)


class Snippets:
    MOST, LONGEST = 50, 20_000

    def __init__(self, path):
        self.path = path
        try:
            read = json.loads(path.read_text("utf-8"))
            self.all = {str(k): v for k, v in read.items() if isinstance(v, str)}
        except (OSError, ValueError, AttributeError):
            self.all = {}

    def _keep(self, new: dict):
        """Saves first, so that nothing is said to be kept that would be gone after a restart."""
        fresh = self.path.with_suffix(".new")
        fresh.write_text(json.dumps(new, indent=2, ensure_ascii=False), "utf-8")
        fresh.replace(self.path)
        self.all = new

    def _known(self, name: str) -> str | None:
        """The name it is kept under. "my address here" is not another one."""
        name = re.sub(r" (?:here|there|in|now)$", "", name.strip().lower())
        return name if name in self.all else None

    def steps(self, text: str) -> list[dict] | None:
        text = _plain(text)
        if m := SAVE.fullmatch(text):
            return [{"do": "selected", "how": "keep", "name": m["x"].strip().lower(), "copied": bool(m["copied"])}]
        if (m := INSERT.fullmatch(text)) and m["x"] and (name := self._known(m["x"])):
            return [{"do": "selected", "how": "insert", "name": name}]
        return None

    def said(self, text: str) -> str | None:
        """Lists, shows or forgets them. None if this was about something else."""
        text = _plain(text)
        if LIST.fullmatch(text):
            return ("Saved: " + ", ".join(f"your {n}" for n in sorted(self.all)) + ". Say “insert my …” to paste one.") if self.all else \
                "Nothing yet. Select a text and say “save this as my address”."
        if (m := TELL.fullmatch(text)) and (name := self._known(m["x"])):
            return f"Your {name}: {self.all[name]}"
        if (m := FORGET.fullmatch(text)) and (name := self._known(m["x"])):
            self._keep({k: v for k, v in self.all.items() if k != name})
            return f"I forgot your {name}."
        return None

    def keep(self, step: dict, text: str) -> str:
        name, text = step["name"], text.strip()
        if SECRET.search(name) or SECRET.search(text):
            raise ValueError("I don't keep passwords or card numbers")
        if len(text) > self.LONGEST or name not in self.all and len(self.all) >= self.MOST:
            raise ValueError("that is more than I can keep")
        step["was"] = self.all.get(name)
        self._keep({**self.all, name: text})
        return f"{'Changed' if step['was'] is not None else 'Saved'}. “Insert my {name}” pastes it."

    def restore(self, name: str, text: str | None) -> str:
        self._keep({**{k: v for k, v in self.all.items() if k != name}, **({name: text} if text is not None else {})})
        return f"Your {name} is as it was before." if text is not None else f"I forgot your {name}."
