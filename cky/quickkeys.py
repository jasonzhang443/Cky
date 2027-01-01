"""Everyday commands that are a few keys each, such as "Make this bold" or "Go to the end of the line". Without Claude."""
import re
import sys

MAC, WINDOWS = sys.platform == "darwin", sys.platform == "win32"
_IT = r"(?: (?:it|this|that|the (?:selection|text|selected text)))"
_APP = r"(?:app|application|program|window)"
# What is said, the keys on Windows, and the keys on a Mac. Several keys one after the other are separated by a space. None: there are none.
ASKS = [(re.compile(said), windows, mac) for said, windows, mac in (
    (rf"make{_IT} bold|bold{_IT}", "ctrl+b", "cmd+b"),
    (rf"make{_IT} (?:italics?|italicized)|italici[sz]e{_IT}|put{_IT} in italics", "ctrl+i", "cmd+i"),
    (rf"underline{_IT}|make{_IT} underlined", "ctrl+u", "cmd+u"),
    (r"(?:go|jump|move) to the end of (?:the|this) line", "end", "cmd+right"),
    (r"(?:go|jump|move) to the (?:start|beginning) of (?:the|this) line", "home", "cmd+left"),
    (r"(?:go|jump|move) to the (?:start|beginning|top)(?: of (?:the|this|my) (?:document|file|text))?", "ctrl+home", "cmd+up"),
    (r"(?:go|jump|move) to the (?:end|bottom)(?: of (?:the|this|my) (?:document|file|text))?", "ctrl+end", "cmd+down"),
    (r"(?:go )?(?:back )?to (?:the )?top(?: of (?:the|this) page)?", "ctrl+home", "cmd+up"),
    (r"(?:go )?(?:down )?to (?:the )?bottom(?: of (?:the|this) page)?", "ctrl+end", "cmd+down"),
    (r"select (?:the|this|the whole|the current) line", "home shift+end", "cmd+left cmd+shift+right"),
    (r"(?:delete|erase|remove) (?:the|this|the whole|the current) line", "home shift+end backspace", "cmd+left cmd+shift+right backspace"),
    (r"select (?:the )?(?:last|previous) word", "ctrl+shift+left", "alt+shift+left"),
    (r"(?:go |move |jump )?(?:to )?(?:the )?next word", "ctrl+right", "alt+right"),
    (r"(?:go |move |jump )?(?:back )?(?:to )?(?:the )?previous word", "ctrl+left", "alt+left"),
    (r"(?:go to (?:the )?)?next slide", "pagedown", "pagedown"),
    (r"(?:go (?:back )?to (?:the )?)?(?:previous|last) slide", "pageup", "pageup"),
    (r"(?:open |show )?(?:the )?spotlight(?: search)?|open (?:the )?windows search", "win+s", "cmd+space"),
    (r"(?:open|show) (?:me )?the start menu", "ctrl+escape", None),
    (r"(?:open|show) (?:me )?(?:the )?emoji(?:s| picker| panel| keyboard| menu)", "win+.", "ctrl+cmd+space"),
    (r"(?:show|see)(?: me)? (?:all )?(?:of )?(?:my |the )?(?:open )?windows|(?:open )?(?:mission control|task view)|show me everything that is open", "win+tab", "ctrl+up"),
    (rf"(?:switch|go|go back|flip)(?: back)? to the (?:last|previous|other) {_APP}|switch apps", "alt+tab", "cmd+tab"),
    (r"(?:close|quit|exit) (?:this|the current) (?:app|application|program)", "alt+f4", "cmd+q"),
    (r"new (?:document|file)|(?:make|create|start) a new (?:document|file)", "ctrl+n", "cmd+n"),
    (r"(?:take a )?(?:partial screenshot|screenshot of (?:a )?(?:part|area|region)(?: of (?:the|my) screen)?)|(?:snip|capture) (?:a )?(?:part|area|region) of (?:the|my) screen", "win+shift+s", "cmd+shift+4"),
    (r"(?:record|start recording) (?:my|the) screen", "win+shift+r", "cmd+shift+5"))]


def steps(low: str, mac: bool = MAC) -> list[dict] | None:
    """Expects plain words."""
    for said, windows, apple in ASKS:
        if said.fullmatch(low):
            keys = apple if mac else windows
            return [{"do": "key", "keys": k} for k in keys.split()] if keys else None
    if low in ("click", "click here", "left click", "click there"):
        return [{"do": "click", "here": True}]
    if low in ("double click", "double click here"):
        return [{"do": "click", "here": True, "count": 2}]
    if low in ("right click", "right click here"):
        return [{"do": "click", "here": True, "button": "right"}]
    if low in ("go down", "go up"):
        return [{"do": "scroll", "direction": low[3:], "amount": 6}]
    return None


_SMALL_TALK = ((r"thanks?(?: you)?(?: (?:very much|so much|a lot))?|great thanks?|perfect thanks?", "You're welcome."),
               (r"hello|hi|hey|hello there|hi there", "Hi. What shall I do? “What can I say?” shows you some ideas."),
               (r"good (?P<part>morning|afternoon|evening)", "Good {part}. “What's on today?” tells you your reminders and your to-do list."),
               (r"good ?night", "Good night."),
               (r"who are you|whats your name|what is your name|what are you", "I'm Cky. I do things on your computer when you ask. “What can I say?” shows you some ideas."))


def small_talk(low: str) -> str | None:
    for said, answer in _SMALL_TALK:
        if m := re.fullmatch(said, low):
            return answer.format(**m.groupdict())
    return None


DEAF = re.compile(r"(?:stop|quit) listening(?: to me)?|(?:turn off|switch off|mute|disable) (?:the|my|your) (?:microphone|mic)|(?:turn|switch) (?:the|my|your) (?:microphone|mic) off")
