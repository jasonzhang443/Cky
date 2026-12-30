"""Works on the text that is selected, without Claude: "Make this uppercase", "Count the words in this", "Google this",
"Make this a bullet list".

It copies the selection as the person would, and puts what was on the clipboard back afterwards.
"""
import re
import sys
import time
from urllib.parse import quote_plus

_IT = r"(?:this|the selection|(?:this|the) (?:selected |highlighted )?text|the selected text|what i(?:'ve| have)? (?:selected|highlighted)|these|these lines|these words|this list|this word|this sentence|this paragraph)"
ASKS = [(re.compile(p, re.I), how) for p, how in (
    (rf"(?:make|turn|change|put|convert) {_IT} (?:into |to |in |all )*(?:upper ?case|(?:all )?caps|capitals|capital letters)|uppercase {_IT}", "upper"),
    (rf"(?:make|turn|change|put|convert) {_IT} (?:into |to |in |all )*(?:lower ?case|small letters)|lowercase {_IT}", "lower"),
    (rf"(?:make|turn|change|put|convert) {_IT} (?:into |to |in )*(?:title case|a title)|capitalize (?:each|every) word(?: (?:in|of) {_IT})?", "title"),
    (rf"(?:make|turn|change|put|convert) {_IT} (?:into |to |in )*(?:sentence case)|capitalize {_IT}", "sentence"),
    (rf"(?:put|wrap) {_IT} (?:in|into) (?:quotes|quotation marks)|(?:put|add) quotes around {_IT}|quote {_IT}", "quotes"),
    (rf"(?:put|wrap) {_IT} (?:in|into) (?:brackets|parentheses)|(?:put|add) (?:brackets|parentheses) around {_IT}", "brackets"),
    (rf"(?:make|turn|change|convert) {_IT} (?:into |to )?(?:a |an )?(?:bullet(?:ed)?(?: point)? list|bullet points|bullets)|bullet {_IT}", "bullets"),
    (rf"(?:make|turn|change|convert) {_IT} (?:into |to )?(?:a |an )?numbered list|number {_IT}", "numbers"),
    (rf"sort {_IT}(?: alphabetically| a to z| by name)?", "sort"),
    (rf"(?:remove|delete|take out) (?:the |all )?line breaks(?: (?:in|from) {_IT})?|(?:make|turn|put) {_IT} (?:into |on |in )?one line", "join"),
    (rf"(?:count|how many) (?:the )?words(?: (?:in|are in|are|is|does)(?: there in)? {_IT}(?: have)?)?|how long is (?:{_IT})|(?:word|character) count(?: (?:of|for) {_IT})?"
     rf"|count (?:the )?(?:characters|letters)(?: (?:in|of) {_IT})?", "count"),
    (rf"(?:google|search(?: google| the web| online)? for|look up|search) {_IT}|look this up(?: on google| online)?", "google"))]
# There ctrl+C stops the program that is running, unless text is selected. A Mac copies with cmd+C.
TERMINAL = re.compile(r"\b(?:powershell|command prompt|cmd\.exe|terminal|windows subsystem|ubuntu|mingw64|konsole|xterm)\b", re.I)
WRONG_END = re.compile(r"^(?:[-*•‣◦]|\d+[.)])\s+")
SMALL = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of", "on", "or", "the", "to", "up", "via", "with"}


def steps(text: str) -> list[dict] | None:
    text = re.sub(r"\s+", " ", text.strip().rstrip(".!?").replace("’", "'"))
    return next(([{"do": "selected", "how": how}] for pattern, how in ASKS if pattern.fullmatch(text)), None)


def _title(text: str) -> str:
    first = True

    def word(m):
        nonlocal first
        small = not first and m[0].lower() in SMALL
        first = False
        if not text.isupper() and any(c.isupper() for c in m[0][1:]):
            return m[0]  # a name such as iPhone or NASA
        return m[0].lower() if small else m[0][:1].upper() + m[0][1:].lower()
    return re.sub(r"[^\W_]+(?:['’][^\W_]+)?", word, text)


def changed(text: str, how: str) -> str:
    """The text as it should read. Space around it stays where it is."""
    lead, tail = text[:len(text) - len(text.lstrip())], text[len(text.rstrip()):]
    body = text.strip()
    rows = body.splitlines()
    bare = [WRONG_END.sub("", r.strip()) for r in rows]
    if how == "upper":
        body = body.upper()
    elif how == "lower":
        body = body.lower()
    elif how == "title":
        body = _title(body)
    elif how == "sentence":
        body = re.sub(r"(^|[.!?]\s+|\n\s*)([^\W\d_])", lambda m: m[1] + m[2].upper(), body.lower() if body.isupper() else body)
    elif how in ("quotes", "brackets"):
        body = "“{}”".format(body) if how == "quotes" else f"({body})"
    elif how == "bullets":
        body = "\n".join(f"• {r}" if r else "" for r in bare)
    elif how == "numbers":
        count = 0
        for n, r in enumerate(bare):
            count += bool(r)
            bare[n] = f"{count}. {r}" if r else ""
        body = "\n".join(bare)
    elif how == "sort":
        body = "\n".join(sorted(filter(str.strip, rows), key=lambda r: WRONG_END.sub("", r.strip()).casefold()))
    elif how == "join":
        body = " ".join(r.strip() for r in rows if r.strip())
    return lead + body + tail


class Selection:
    COPY_S, PASTE_S = 0.8, 0.4  # how long an app may take to copy, and to take what is pasted

    def __init__(self, clipboard, hands):
        self.clipboard, self.hands = clipboard, hands  # with take(), give(text), and back(kept)

    def _keys(self, letter: str):
        self.hands.press(("cmd+" if sys.platform == "darwin" else "ctrl+") + letter)

    def carry_out(self, step: dict, open_page) -> str:
        """Does it, and gives what to tell."""
        kept = self.clipboard.take()  # and it is empty now, so that a copy shows
        try:
            self._keys("c")
            end = time.monotonic() + self.COPY_S
            while not (text := self.clipboard.text()) and time.monotonic() < end:
                self.hands.wait(0.02)
            if not text.strip():
                raise ValueError("no text is selected. Select some, then say it again")
            how = step["how"]
            if how == "count":
                words, letters = len(re.findall(r"\S*\w\S*", text)), len(text.strip())
                return f"{words:,} word{'' if words == 1 else 's'} and {letters:,} character{'' if letters == 1 else 's'}."
            if how == "google":
                words = " ".join(text.split())
                if len(words) > 300:
                    raise ValueError("that is too much text to search for")
                open_page("https://www.google.com/search?q=" + quote_plus(words))
                return "Here is what Google finds."
            new = changed(text, how)
            if new == text:
                return "It is like that already."
            self.clipboard.give(new)
            self._keys("v")
            step["changed"] = True
            self.hands.wait(self.PASTE_S)
            return "Done."
        finally:
            self.clipboard.back(kept)
