"""For the browser in front: "Copy the link to this page", "Save this page for later", "Open a private window". Without Claude."""
import re
import sys
import time

from .snippets import _plain

NAMES = {"google chrome": "chrome", "chrome": "chrome", "chromium": "chrome", "microsoft edge": "chrome", "brave": "chrome", "brave browser": "chrome",
         "opera": "chrome", "vivaldi": "chrome", "mozilla firefox": "firefox", "firefox": "firefox", "safari": "safari"}
_PAGE = r"(?:web ?)?(?:page|site|website|article|video|tab)"
_LINK = r"(?:web )?(?:link|address|url)"
ASKS = [(re.compile(p, re.I), what) for p, what in (
    (rf"copy (?:the |this |my )?(?:current )?(?:{_LINK} (?:of|to|for|from) (?:this|the|my)(?: current)? {_PAGE}|{_PAGE}(?:'s)? {_LINK}|url)", "link"),
    (rf"(?:save|keep) (?:this|the) (?:{_PAGE}|link) (?:for later|(?:to|in) my notes|as a note)|(?:remember|note) this {_PAGE}|read this {_PAGE} later", "save"),
    (r"(?:go to|click(?: on| in)?|focus(?: on)?|select) the (?:address|url|location) bar", "bar"),
    (r"(?:open )?(?:an? )?(?:new )?(?:private|incognito|inprivate)(?: browsing)? (?:window|tab)|go (?:incognito|private)", "private"))]
# Pages and tools of the browser itself: the keys on Windows, in Chrome and the like on a Mac, in Firefox on a Mac, and in Safari.
TOOLS = [(re.compile(said, re.I), name, keys) for said, name, keys in (
    (r"(?:open|show)(?: me)? (?:my |the )?(?:browsing |browser |search )?history", "your history", ("ctrl+h", "cmd+y", "cmd+shift+h", "cmd+y")),
    (r"(?:open|show)(?: me)? (?:my |the )?(?:browser(?:'s)? downloads(?: page)?|downloads page)", "the downloads", ("ctrl+j", "cmd+shift+j", "cmd+j", "cmd+alt+l")),
    (r"(?:open|show)(?: me)? (?:my |the |all )*bookmarks", "your bookmarks", ("ctrl+shift+o", "cmd+alt+b", "cmd+shift+o", "cmd+alt+b")),
    (r"(?:open|show)(?: me)? (?:the )?(?:developer tools|dev tools|inspector)", "the developer tools", ("ctrl+shift+i", "cmd+alt+i", "cmd+alt+i", "cmd+alt+i")),
    (r"(?:view|show|open)(?: me)? (?:the )?(?:page )?source(?: code)?(?: of this page)?", "the source of this page", ("ctrl+u", "cmd+alt+u", "cmd+u", "cmd+alt+u")),
    (r"(?:hard (?:refresh|reload)|(?:refresh|reload)(?: (?:this|the) page)? without (?:the )?cache)", "a fresh copy of the page", ("ctrl+shift+r", "cmd+shift+r", "cmd+shift+r", "cmd+alt+r")))]
SAVED = re.compile(rf"(?:open|show me|go to) the (?:{_PAGE}|link) (?:that )?i (?:saved|kept)(?: for later| last)?(?: (?:about|on|with|called) (?P<what>.+))?|open my last saved {_PAGE}", re.I)
URL = re.compile(r"https?://\S+")


def steps(text: str, notes=None) -> list[dict] | None:
    text = _plain(text)
    if what := next((what for pattern, what in ASKS if pattern.fullmatch(text)), None):
        return [{"do": "browser", "what": what}]
    if (tool := next((n for n, (pattern, *_) in enumerate(TOOLS) if pattern.fullmatch(text)), None)) is not None:
        return [{"do": "browser", "what": "tool", "tool": tool}]
    if notes and (m := SAVED.fullmatch(text)):
        pages = [n["text"] for n in (notes.find(m["what"]) if m["what"] else notes.all) if URL.search(n["text"])]
        return [{"do": "open", "target": URL.findall(pages[-1])[-1]}] if pages else None
    return None


def front(window: tuple[str, str]) -> tuple[str, str]:
    """The page's title, and how the browser in front behaves. The same keys do other things in other apps."""
    title, app = window
    kind = NAMES.get(re.sub(r"[^a-z ]", "", app.lower().replace("\u200b", "")).strip())
    if not kind:
        raise ValueError("the window in front isn't a browser that I know")
    title = re.sub(r" and \d+ more (?:pages|tabs?)\b.*$| - (?:Personal|Work|Profile \d+)$", "", title)
    return re.sub(r" - (?:Google Chrome|Personal|Work|Profile \d+)$", "", title).strip(), kind


def carry_out(step: dict, hands, active, clipboard, notes) -> str:
    title, kind = front(active(hands.pointer.app() if hands.pointer else None))  # the window that the keys go to
    key = "cmd+" if sys.platform == "darwin" else "ctrl+"
    if step["what"] == "tool":
        _, name, keys = TOOLS[step["tool"]]
        hands.press(keys[0 if sys.platform != "darwin" else {"chrome": 1, "firefox": 2, "safari": 3}[kind]])
        return f"Here is {name}." if not name.endswith("s") or name.startswith("the source") else f"Here are {name}."
    if step["what"] == "private":
        hands.press(key + "shift+" + ("p" if kind == "firefox" else "n"))
        return "Here is a private window."
    if step["what"] == "bar":
        hands.press(key + "l")
        return "Say “type” and where you want to go."
    if clipboard is None:
        raise ValueError("I have no clipboard here")
    kept, done = clipboard.take(), False  # and it is empty now, so that a copy shows
    try:
        hands.press(key + "l")
        hands.wait(0.15)
        hands.press(key + "c")
        end = time.monotonic() + 2.5  # a slow Mac took more than 1 s
        while not (address := clipboard.text().strip()) and time.monotonic() < end:
            hands.wait(0.02)
        hands.press("escape")  # back to the page
        if not (URL.fullmatch(address) or step["what"] == "link" and address.startswith("file://")):
            raise ValueError("this page has no address that I can copy")
        if step["what"] == "save":
            return notes.add(f"{title}: {address}" if title else address, link=True) + "\nSay “open the page I saved” to go back to it."
        done = True
        return f"Copied: {address if len(address) <= 100 else address[:99] + '…'}"
    finally:
        if not done:
            clipboard.back(kept)
