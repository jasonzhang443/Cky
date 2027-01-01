"""Simple commands that run on this PC straight away, with no model call.

on_screen(words) says how many items on screen match, so a click only runs locally when exactly
one does. parse() returns steps only when it is sure of the whole sentence. Anything else goes to the model.
"""
import re
import sys
from urllib.parse import quote_plus

from . import NAME, arrange, folders, inserts, quickkeys, selection, web

# The app's name, Cky, and what speech recognition writes for it. Real words count only after "hey" or before a pause.
CALLED = re.compile(r"^(?:(?:hey|ok|okay)[\s,]+(?:cky|c\.? ?k\.? ?y|sky|kai|kye|ski)|cky|c\.? ?k\.? ?y|sky(?=[,.!]))\b[\s,.!]*", re.I)
# Our own settings, not the computer's, so they have to be called ours. The group is there when they should close.
SETTINGS = re.compile(r"(?:(?:hey |ok |okay )?(?:cky|sky) )?(?:please )?(?:open |show |show me |go to |(close |hide ))?(?:up )?"
                      r"(?:your|(?:the )?(?:cky|sky)s?|the apps?) (?:settings|preferences|options)(?: window)?(?: please)?")
FILLER = re.compile(
    r"^(?:(?:hey|ok|okay|um|uh|so|now|please|just|can you|could you|would you|will you|"
    r"go ahead and|i want you to|i'd like you to|let's)\b[\s,]*)+", re.I)
SHORTCUTS = {
    "copy": "ctrl+c", "copy that": "ctrl+c", "copy this": "ctrl+c", "paste": "ctrl+v", "paste it": "ctrl+v",
    "paste that": "ctrl+v", "cut": "ctrl+x", "undo": "ctrl+z", "undo that": "ctrl+z", "redo": "ctrl+y",
    "save": "ctrl+s", "save it": "ctrl+s", "save this": "ctrl+s", "select all": "ctrl+a",
    "select everything": "ctrl+a", "new window": "ctrl+n", "delete the last word": "ctrl+backspace", "new tab": "ctrl+t", "open a new tab": "ctrl+t", "open new tab": "ctrl+t",
    "close tab": "ctrl+w", "close this tab": "ctrl+w", "close the tab": "ctrl+w", "next tab": "ctrl+tab",
    "previous tab": "ctrl+shift+tab", "reopen tab": "ctrl+shift+t", "reopen the last tab": "ctrl+shift+t",
    "refresh": "f5", "refresh the page": "f5", "reload": "f5", "reload the page": "f5", "go back": "alt+left",
    "go forward": "alt+right", "zoom in": "ctrl++", "zoom out": "ctrl+-", "full screen": "f11",
    "minimize": "win+down", "minimize this": "win+down", "maximize": "win+up", "maximize this": "win+up",
    "show desktop": "win+d", "show the desktop": "win+d", "switch window": "alt+tab", "switch windows": "alt+tab",
    "close window": "alt+f4", "close this window": "alt+f4", "close the window": "alt+f4", "mute": "mute",
    "unmute": "mute", "play": "playpause", "pause": "playpause", "pause the music": "playpause",
    "play the music": "playpause", "next song": "nexttrack", "skip this song": "nexttrack",
    "previous song": "previoustrack", "take a screenshot": "win+printscreen", "page down": "pagedown",
    "page up": "pageup", "scroll to the top": "ctrl+home", "go to the top": "ctrl+home", "go to the tab": "ctrl+home",  # misheard
    "scroll to the bottom": "ctrl+end", "go to the bottom": "ctrl+end",
    "bookmark this page": "ctrl+d", "print this page": "ctrl+p", "reset the zoom": "ctrl+0", "hide everything else": "win+home",
    "next match": "f3", "previous match": "shift+f3",
}
# Other ways to say a shortcut. The whole phrase must fit, so "undo the changes I made" still goes to the model.
_THE = r"(?: (?:the|this|that|it|my))?"
VARIANTS = [(re.compile(p), said) for p, said in (
    (rf"minimize{_THE}(?: window)?", "minimize"), (rf"maximize{_THE}(?: window)?", "maximize"),
    (rf"(?:close|exit){_THE} window", "close window"), (rf"close{_THE}(?: current)? tab", "close tab"),
    (r"(?:go to |switch to )?(?:the )?next tab", "next tab"),
    (r"(?:go to |switch to )?(?:the )?(?:previous|last) tab", "previous tab"),
    (r"(?:reopen|restore)(?: (?:the|that))?(?: (?:last|closed|last closed))? tab", "reopen tab"),
    (r"(?:open )?(?:a )?new tab", "new tab"), (r"(?:open )?(?:a )?new window", "new window"),
    (rf"(?:refresh|reload){_THE}(?: page)?", "refresh"), (r"go back(?: a page| one page)?", "go back"),
    (r"go forward(?: a page| one page)?", "go forward"),
    (r"(?:find |go to |show )?(?:the )?(next|previous) (?:match|result|hit|one found)|find (next|previous)", "{} match"),
    (r"zoom (in|out)(?: a (?:little|bit|little bit))?", "zoom {}"),
    (r"(?:reset(?: the)? zoom|zoom reset|(?:normal|actual) size|zoom (?:back )?to (?:normal|100 ?(?:percent)?))", "reset the zoom"),
    (r"bookmark (?:this|the)(?: page| site| website| tab)?", "bookmark this page"),
    (r"print (?:this|the)(?: page| document| file)?", "print this page"),
    (r"(?:go |make (?:it|this) )?full ?screen|(?:exit|leave|close|end) (?:the )?full ?screen(?: mode)?", "full screen"),
    (r"(?:un)?mute(?: (?:it|that|the (?:sound|volume|audio|computer)))?", "mute"),
    (r"(?:pause|play|resume)(?: (?:it|that|the (?:music|song|video)))?", "pause"),
    (r"(?:play |skip to )?(?:the )?next (?:song|track)|skip (?:this|the) (?:song|track)", "next song"),
    (r"(?:play )?(?:the )?previous (?:song|track)", "previous song"),
    (rf"copy{_THE}", "copy"), (rf"cut{_THE}", "cut"), (rf"paste{_THE}(?: (?:here|there))?", "paste"),
    (rf"undo{_THE}", "undo"), (rf"redo{_THE}", "redo"), (rf"save{_THE}(?: file)?", "save"),
    (r"select (?:all|everything)(?: of (?:it|this|that))?", "select all"),
    (r"(?:delete|erase|remove) (?:the |that )?last word", "delete the last word"),
    (r"show (?:me )?(?:the |my )?desktop", "show desktop"),
    (r"(?:hide|minimize) (?:(?:all )?(?:the |my )?other (?:windows|apps)|all others|everything (?:else|but this(?: window| one| app)?))", "hide everything else"),
    (r"(?:scroll|go) (?:all the way |back )?(?:to the )?(top|bottom)(?: of (?:the|this) page)?", "go to the {}"),
    (r"scroll all the way up", "go to the top"), (r"scroll all the way down", "go to the bottom"),
    (r"scroll (up|down) (?:a|one) page", "page {}"))]
TIMES = {"twice": 2, "two times": 2, "three times": 3, "four times": 4, "five times": 5, "ten times": 10,
         **{f"{n} times": n for n in range(2, 21)}}
MAC = {"redo": "cmd+shift+z", "go back": "cmd+[", "go forward": "cmd+]", "full screen": "ctrl+cmd+f",
       "delete the last word": "alt+backspace", "show desktop": "f11", "show the desktop": "f11", "take a screenshot": "cmd+shift+3",
       "scroll to the top": "cmd+up", "go to the top": "cmd+up", "go to the tab": "cmd+up", "scroll to the bottom": "cmd+down",
       "go to the bottom": "cmd+down", "hide everything else": "cmd+alt+h",
       "next match": "cmd+g", "previous match": "cmd+shift+g"}


def mac_shortcuts() -> dict[str, str]:
    out = {}
    for said, keys in SHORTCUTS.items():
        keys = {"f5": "cmd+r", "alt+tab": "cmd+tab", "alt+f4": "cmd+w", "win+down": "cmd+m",
                "win+up": "ctrl+cmd+f"}.get(keys, keys)
        if keys.startswith("ctrl+") and "tab" not in keys and "cmd" not in keys:
            keys = "cmd+" + keys[5:]
        out[said] = keys
    return out | MAC


if sys.platform == "darwin":
    SHORTCUTS = mac_shortcuts()
SPOKEN_KEYS = {"command": "cmd", "option": "alt", "control": "ctrl", "windows": "win", "page up": "pageup", "page down": "pagedown",
               "return": "enter", "space bar": "space", "spacebar": "space"}
# "type up a summary" asks for writing, not for those exact letters.
COMPOSING = re.compile(r"^(?:a|an|the|up|out|in|my|your|some|something|it|this|that|about)\b", re.I)
PICTURES_OFF = {"stop looking at my screen", "dont look at my screen", "stop looking at pictures", "dont look at pictures",
                "stop watching my screen", "dont watch my screen", "no pictures", "turn off pictures", "turn pictures off", "text only"}
PICTURES_ON = {"you can see pictures", "you can look at my screen", "you can look at pictures", "look at pictures", "look at my screen again",
               "you can watch my screen", "turn on pictures", "turn pictures on", "watch my screen"}
ALOUD = {f"{p}{s}" for s in ("speak your answers", "say your answers", "say your answers out loud", "read your answers aloud", "read your answers out loud",
                                "read me your answers", "answer out loud", "answer aloud", "talk to me", "speak to me", "talk back", "use your voice",
                                "turn on your voice", "turn your voice on", "speak out loud") for p in ("", "please ")}
SILENT = {f"{p}{s}" for s in ("dont speak", "stop speaking", "stop talking", "stop talking to me", "dont talk", "be quiet", "be silent", "quiet", "shut up",
                                 "answer silently", "stop reading your answers", "stop saying your answers", "dont speak your answers",
                                 "dont read your answers", "turn off your voice", "turn your voice off") for p in ("", "please ")}
REPEAT = {"say that again", "what did you say", "say it again", "pardon", "sorry what did you say"}
BACK = {"undo that", "undo it", "undo this", "take that back", "take it back", "undo what you did", "undo what you just did",
        "undo the last thing you did", "undo your last step", "reverse that", "put it back", "put that back"}
_EDITS = {"ctrl+v", "ctrl+x", "ctrl+b", "ctrl+i", "ctrl+u", "backspace", "delete", "ctrl+backspace", "ctrl+z"}
_OTHER_WAY = {"up": "down", "down": "up", "left": "right", "right": "left"}


def backwards(steps: list[dict]) -> list[dict] | None:
    """The steps that take these back, or None if keys alone can't be trusted to do it."""
    if len(steps) == 1 and steps[0]["do"] == "roll":
        steps = [{"do": "scroll", "direction": steps[0]["direction"], "amount": max(1, min(50, steps[0].get("count", 1)))}]
    if all(s["do"] == "scroll" for s in steps):
        return [{**s, "direction": _OTHER_WAY[s["direction"]]} for s in reversed(steps)]
    if all(s["do"] in ("close", "hide") for s in steps):
        return [{"do": "switch", "target": s["target"]} for s in reversed(steps) if not s.get("told", "").endswith("isn't open.")] or None
    if all(s["do"] == "arrange" and s.get("was") for s in steps):
        return [{"do": "arrange", "place": s["place"], "back": s["was"]} for s in reversed(steps)]
    if len(steps) == 1 and steps[0].get("how") == "keep" and "was" in steps[0]:
        return [{"do": "selected", "how": "restore", "name": steps[0]["name"], "text": steps[0]["was"]}]
    if len(steps) == 1 and steps[0].get("saved"):
        return [{"do": "selected", "how": "take back", "what": "note"}]
    if len(steps) == 1 and steps[0].get("how") in ("list", "remind", "note"):
        return [{"do": "selected", "how": "take back", "what": steps[0]["how"]}] if steps[0].get("did") else None
    if all(s["do"] == "selected" and s.get("changed") for s in steps):
        return [{"do": "key", "keys": SHORTCUTS["undo"], "times": len(steps)}]
    if all(s["do"] in ("volume", "mute", "dark") and "was" in s for s in steps):
        return [{"do": "volume", "level": s["was"]} if s["do"] == "volume" else {"do": s["do"], "on": s["was"]} for s in reversed(steps)]
    if [s.get("keys", "").split("+")[-1] for s in steps[1:]] in (["end", "backspace"], ["right", "backspace"]) and "shift" in steps[1]["keys"]:  # a deleted line
        return [{"do": "key", "keys": SHORTCUTS["undo"]}]
    edit = lambda s: s["do"] == "type" or s["do"] == "key" and s["keys"].replace("cmd+", "ctrl+").replace("alt+", "ctrl+") in _EDITS
    if all(map(edit, steps)):  # one undo for each, since most apps take back typing in one go
        return [{"do": "key", "keys": SHORTCUTS["undo"], "times": len(steps)}]
    return None


AGAIN = {"again", "do it again", "do that again", "one more time", "once more"}
STOP = {"stop", "stop it", "stop stop", "stop now", "cancel", "cancel that", "wait stop", "halt", "never mind"}
APPROVE = {"approve", "approve it", "yes approve", "yes approve it", "i approve"}
# A longer answer starting like this changes the request, so the step on the card must not go ahead as it was.
CHANGES = {"no", "dont", "wait", "actually", "instead", "change", "make"}
DECLINE = {"no", "cancel", "cancel it", "decline", "dont", "do not", "stop"}


def plain(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s+#-]", "", text.lower())).strip()


# "Type lighthouse" was heard as "Talk lighthouse". Real talk goes on with to, about and the like.
TYPE_MISHEARD = re.compile(r"^(?:talk|typed|tight|tipe)\s+(?!(?:to|with|about|me|us|through|over|like|in|up|down|more|less|it|and|then)\b)(?=\w)", re.I)


def said_to_us(text: str) -> str:
    """The plain words without our name, so that "Hey Cky, stop" is as good as "stop"."""
    return plain(CALLED.sub("", text.strip()))


def unfinished(text: str) -> bool:
    """True when a phrase clearly continues, so the next phrase should be joined to it."""
    return plain(text) not in SHORTCUTS and bool(re.search(r"(?:,|\b(?:and|then|to|the|a|an|for|with|in|on|of|or|open|type|click|my))$",
                          text.strip().rstrip("."), re.I))


def _one(text: str, find_app, on_screen) -> list[dict] | None:
    text = TYPE_MISHEARD.sub("type ", FILLER.sub("", text.strip()).strip().rstrip(".!?,").strip())
    if not re.match(r"type\b", text, re.I):  # what follows "type" is typed as it was said
        text = re.sub(r"(?:,?\s*\b(?:please|for me|now|right now|thanks|thank you))+$", "", text, flags=re.I)
    low = plain(text)
    if low in SHORTCUTS:
        return [{"do": "key", "keys": SHORTCUTS[low]}]
    for pattern, said in VARIANTS:
        if m := pattern.fullmatch(low):
            return [{"do": "key", "keys": SHORTCUTS[said.format(*filter(None, m.groups()))]}]
    if keys := quickkeys.steps(low):
        return keys
    if (m := re.fullmatch(r"(.+) (twice|\w+ times)", low)) and m[2] in TIMES and re.match(r"zoom|undo|redo|go (?:back|forward)|(?:go to |switch to )?(?:the )?(?:next|previous) (?:tab|match|result)|page|volume", m[1]):
        once = _one(m[1], find_app, on_screen)
        return [{**once[0], "times": once[0].get("times", 1) * TIMES[m[2]]}] if once and len(once) == 1 and once[0]["do"] == "key" else None
    if m := re.fullmatch(r"(?:go|switch) to (?:the )?tab (?:number )?([1-8])", low):
        return [{"do": "key", "keys": f"{'cmd' if sys.platform == 'darwin' else 'ctrl'}+{m[1]}"}]
    if m := re.fullmatch(r"(?:turn (?:it|the volume|the sound|the music) )(up|down)(?: (a little|a bit|a lot|more))?", low):
        return [{"do": "key", "keys": f"volume{m[1]}", "times": {"a little": 2, "a bit": 2, "a lot": 10}.get(m[2], 5)}]
    if low in ("louder", "quieter"):
        return [{"do": "key", "keys": "volumeup" if low == "louder" else "volumedown", "times": 5}]
    if m := re.fullmatch(r"(lower|decrease|reduce|raise|increase) (?:the |my )?(?:volume|sound)", low):
        return [{"do": "key", "keys": "volumeup" if m[1] in ("raise", "increase") else "volumedown", "times": 5}]
    if m := re.fullmatch(r"(?:turn (?:the |it )?)?(?:volume )?(up|down)(?: the volume)?", low):
        if "volume" in low:
            return [{"do": "key", "keys": f"volume{m[1]}", "times": 5}]
    if m := re.fullmatch(r"(?:keep |continue )?scroll(?:ing)? (up|down|left|right)"
                         r"(?: (a little bit|a little more|a bit more|a little|a bit|a lot|some more|more))?(?: (.+))?", low):
        if m[3] and m[3] not in TIMES:
            return None
        size = 2 if (m[2] or "").startswith(("a bit", "a little")) else 20 if m[2] == "a lot" else 6
        amount = min(50, size * TIMES.get(m[3], 1))
        return [{"do": "scroll", "direction": m[1], "amount": amount}]
    if m := re.fullmatch(r"(?:press|hit) (?:the )?(.+?)(?: key)?(?: (twice|\w+ times))?", low):
        if m[2] and m[2] not in TIMES:
            return None
        keys = m[1]
        for spoken, name in SPOKEN_KEYS.items():
            keys = re.sub(rf"\b{spoken}\b", name, keys)
        keys = re.sub(r"\b(up|down|left|right) arrow\b|\barrow (up|down|left|right)\b", lambda a: a[1] or a[2], keys)
        keys = re.sub(r"\s*(?:\+|\bplus\b|\s)\s*", "+", keys.strip())
        from .hands import parse_combo
        try:
            parse_combo(keys)
        except ValueError:
            # "press the save button" and "hit continue" mean something to click.
            name = re.sub(r" button$", "", m[1])
            return [{"do": "click", "target": name}] if on_screen(name) == 1 and not m[2] else None
        return [{"do": "key", "keys": keys, "times": TIMES.get(m[2], 1)}]
    if m := re.fullmatch(r"(?:open|go to|visit)\s+(?:https?://)?((?:[\w-]+\.)+[a-z]{2,}(?:/\S*)?)", text, re.I):
        return [{"do": "open", "target": "https://" + m[1].lower()}]
    if picked := selection.steps(text):
        return picked
    if re.fullmatch(r"(?:google|search .*for) (?:it|that|them|those|him|her)", low):
        return None  # only Claude can tell what is meant
    if m := re.fullmatch(r"(?:google|search (?:the web|google|online) for)\s+(.+)", text, re.I):
        return [{"do": "open", "target": "https://www.google.com/search?q=" + quote_plus(m[1])}]
    if m := re.fullmatch(r"search (?:on )?youtube for\s+(.+)", text, re.I):
        return [{"do": "open", "target": "https://www.youtube.com/results?search_query=" + quote_plus(m[1])}]
    if m := (re.fullmatch(r"(?:find|search for|look for)\s+(?:the words?\s+)?(.+?)\s+(?:on|in) (?:this|the) (?:page|document)", text, re.I)
             or re.fullmatch(r"search (?:this|the) (?:page|document) for\s+(?:the words?\s+)?(.+)|(?:find|search for|look for) the words?\s+(.+)", text, re.I)):
        return [{"do": "key", "keys": "cmd+f" if sys.platform == "darwin" else "ctrl+f"}, {"do": "wait", "seconds": 0.2},
                {"do": "type", "text": next(filter(None, m.groups())).strip("\"“”")}]
    if m := re.fullmatch(r"(?:open|launch|start)(?: up)?\s+(.+)", text, re.I):
        if find_app(m[1]):
            return [{"do": "open", "target": m[1]}]
    if (m := re.fullmatch(r"(close|quit|exit|minimize|hide)(?: down)?(?: the| my)? (.+?)(?: app| application| completely)?", text, re.I)) and not on_screen(low):
        if find_app(m[2]) and plain(m[2]) != NAME.lower():  # something on the screen with this very name comes first
            return [{"do": "hide" if m[1].lower() in ("minimize", "hide") else "close", "target": m[2]}]
    if m := re.fullmatch(r"(?:(?:switch|switch back|go|go back|take me) to|bring up)\s+(?:the )?(.+?)(?: (?:app|window))?", text, re.I):
        if find_app(m[1]):
            return [{"do": "switch", "target": m[1]}]
    if m := re.fullmatch(r"(double[- ]?click|right[- ]?click|click|tap|select)(?: on)?(?: the)?\s+(.+?)"
                         r"(?: (?:button|link|tab|icon|menu))?( twice)?", low):
        if on_screen(m[2]) == 1:
            step = {"do": "click", "target": m[2]}
            if m[1].startswith("double"):
                step["count"] = 2
            if m[3]:
                return [step, {"do": "settle"}, dict(step)]
            if m[1].startswith("right"):
                step["button"] = "right"
            return [step]
    if named := inserts.steps(text):
        return named
    if m := re.fullmatch(r"type[,:]?\s+(.+)", text, re.I | re.S):
        if not COMPOSING.match(m[1]):
            return [{"do": "type", "text": inserts.inline(m[1].strip("\"“”"))}]
    return folders.steps(text) or web.steps(text, find_app)


def parse(text: str, find_app, on_screen=lambda words: 0, more=lambda part: None) -> list[dict] | None:
    """more: gives the steps for a part of a sentence that other files know about, such as the volume."""
    text = FILLER.sub("", CALLED.sub("", text.strip()))
    if places := arrange.said(plain(text), find_app):
        return places
    if picked := selection.steps(text):  # "paste and match style" is one command
        return picked
    parts = re.split(r",?\s+(?:and then|then|and)\s+|[.;]\s+(?=\w)", text.strip())
    if len(parts) > 1:
        steps = []
        for part in parts:
            got = _one(part, find_app, on_screen) or arrange.said(plain(part), find_app) or more(part)
            if got is None and steps and steps[-1]["do"] in ("open", "close", "hide") and find_app(part):
                got = [{"do": steps[-1]["do"], "target": part.strip(" .!?")}]  # "close Chrome and Slack"
            if got is None and steps and (search := web.go_on(steps[-1], part)):
                steps.pop()
                got = search  # "open YouTube and search for lofi beats"
            if got is None:
                # "type salt and pepper" is one command; a mixed sentence is for the model.
                verb = re.match(r"type\b", text, re.I)
                others = any(_one(p, find_app, on_screen) for p in parts[1:])
                return _one(text, find_app, on_screen) if verb and not others and not re.search(r"\bthen\b|[.;]\s", text) else None
            if steps and steps[-1]["do"] in ("open", "switch") and got[0]["do"] == "arrange" and not got[0].get("target"):
                got[0]["target"] = steps.pop()["target"]  # "open Notes and put it on the left half"
            if steps and steps[-1]["do"] in ("open", "switch"):
                steps.append({"do": "settle"})
            steps += got
        return steps
    return _one(text, find_app, on_screen)
