"""Works on the text that is selected, without Claude: "Make this uppercase", "Count the words in this", "Google this",
"Make this a bullet list", "Add up these numbers", "Read the selection to me". And "Paste without formatting".

It copies the selection as the person would, and puts what was on the clipboard back afterwards.
"""
import re
import sys
import threading
import time
from fractions import Fraction
from urllib.parse import quote_plus

_IT = r"(?:this|the selection|(?:this|the) (?:selected |highlighted )?text|the selected text|what i(?:'ve| have)? (?:selected|highlighted)|these|these lines|these words|this list|this word|this sentence|this paragraph)"
_MANY = r"(?:these|them all|the selection|(?:these|the|the selected|the highlighted|my selected) (?:numbers|amounts|prices|values|figures)|what i(?:'ve| have)? (?:selected|highlighted))"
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
    (rf"(?:add|sum) (?:up )?{_MANY}(?: up)?(?: together)?|(?:what(?:'s| is) |give me )?the (?:sum|total) of {_MANY}|what do(?:es)? {_MANY} add up to|add this up|sum this up", "sum"),
    (rf"(?:(?:what(?:'s| is) |give me )?the )?average of {_MANY}", "average"),
    (r"(?:calculate|compute|work out|solve) (?:this|the selection|the selected (?:sum|text)|this sum)", "math"),
    (r"read (?:me )?(?:the selection|the (?:selected|highlighted) (?:text|part|words)|what i(?:'ve| have)? (?:selected|highlighted)|(?:this|the) selected text)(?: to me| aloud| out loud| for me)?", "aloud"),
    (r"paste(?: (?:it|this|that))? (?:without (?:the |any )?(?:formatting|format|styles?|styling)|(?:as |in )?plain(?: text)?|as text(?: only)?|(?:and )?match(?:ing)? (?:the )?(?:style|formatting))", "plain"),
    (rf"(?:google|search(?: google| the web| online)? for|look up|search) {_IT}|look this up(?: on google| online)?", "google"))]
# There ctrl+C stops the program that is running, unless text is selected. A Mac copies with cmd+C.
TERMINAL = re.compile(r"\b(?:powershell|command prompt|cmd\.exe|terminal|windows subsystem|ubuntu|mingw64|konsole|xterm)\b", re.I)
_WHEN = r"(?P<when>(?:in|at|by|on|tomorrow|today|tonight|next|every|daily)\b.+)"
TO_LIST = re.compile(rf"(?:add|put|write|note|save) {_IT}(?: down)? (?:to|on|onto|in) (?P<list>(?:my|our) (?P<name>[\w' -]+?) ?list)", re.I)
TO_NOTE = re.compile(rf"(?:take|make|write) (?:a )?(?:quick |new )?note of {_IT}|(?:note|jot|write) {_IT} down|(?:save|keep|add) {_IT} (?:as|to) (?:a note|my notes)", re.I)
REMIND = [re.compile(p, re.I) for p in (rf"remind me (?:about|of) {_IT} {_WHEN}", rf"remind me {_WHEN} (?:about|of) {_IT}")]
# What takes a mind of its own goes to Claude, together with the selected text.
_MORE = r"(?: (?:as|to|into|so|in|for|like|with|without|and|but) .{1,80})?"
_TONE = r"(?:friendlier|shorter|longer|simpler|clearer|nicer|warmer|softer|funnier|politer|formal|informal|casual|polite|professional|friendly|concise|confident|persuasive|catchy|readable)"
_FAULTS = r"(?:spelling|grammar|typos?|punctuation|mistakes|errors)"
WORDS = [re.compile(p, re.I) for p in (
    rf"translate {_IT}(?: (?:in)?to [\w ()-]{{3,30}})?",
    rf"(?:fix|correct|check) (?:the |my |any |all )*{_FAULTS}(?:(?:,| and|, and) (?:the )?{_FAULTS})*(?: (?:in|of) {_IT})?",
    rf"(?:rewrite|rephrase|reword|paraphrase|proofread|polish|improve|shorten|simplify|summari[sz]e|expand|explain) {_IT}{_MORE}",
    rf"(?:make|turn|change) {_IT} (?:sound |read |look )?(?:(?:a )?(?:bit|little|lot|much|even|way|very|really) )*(?:(?:more|less) [\w-]+|{_TONE}){_MORE}",
    rf"(?:make|turn|change|convert) {_IT} (?:sound like|read like|into) .{{2,80}}",
    rf"(?:what does {_IT} mean|give me (?:a|the) (?:short )?summary of {_IT})")]
WRONG_END = re.compile(r"^(?:[-*•‣◦]|\d+[.)])\s+")
SMALL = {"a", "an", "and", "as", "at", "but", "by", "for", "in", "nor", "of", "on", "or", "the", "to", "up", "via", "with"}


def steps(text: str) -> list[dict] | None:
    text = re.sub(r",? please$", "", re.sub(r"\s+", " ", text.strip().rstrip(".!?").replace("’", "'")), flags=re.I)
    if m := TO_LIST.fullmatch(text):
        return [{"do": "selected", "how": "list", "list": m["list"]}]
    if TO_NOTE.fullmatch(text):
        return [{"do": "selected", "how": "note"}]
    if m := next(filter(None, (p.fullmatch(text) for p in REMIND)), None):
        return [{"do": "selected", "how": "remind", "when": m["when"]}]
    if found := next((how for pattern, how in ASKS if pattern.fullmatch(text)), None):
        return [{"do": "selected", "how": found}]
    return [{"do": "selected", "how": "words"}] if any(p.fullmatch(text) for p in WORDS) else None


def for_claude(text: str) -> str:
    return "\n<selected_text>\n" + re.sub(r"<(?=\s*/?\s*selected_text)", "‹", text, flags=re.I) + "\n</selected_text>"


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


def numbers(text: str) -> list[Fraction]:
    """The amounts in it. Dates, times, percentages and numbers inside words are none."""
    out = []
    for m in re.finditer(r"(?<![\w.,:/%-])(?P<neg>[-−(])?\s?[$€£¥]?(?P<minus>[-−])?(?P<n>\d[\d.,]*)(?P<close>\))?(?![\w%:/]|-\d| ?%)", text):
        n = m["n"].rstrip(".,")
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d+|\d+,\d{1,2}", n):
            n = n.replace(".", "").replace(",", ".")  # 1.234,50 as in much of Europe
        elif re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", n):
            n = n.replace(",", "")
        if not re.fullmatch(r"\d+(?:\.\d+)?", n):
            continue
        less = m["minus"] or m["neg"] and (m["neg"] != "(" or m["close"])
        out.append(-Fraction(n) if less else Fraction(n))
    return out


class Nothing(ValueError):
    """No text is selected."""


class Selection:
    COPY_S, PASTE_S = 0.8, 0.4  # how long an app may take to copy, and to take what is pasted
    LONGEST = 20_000  # letters that Claude gets

    def __init__(self, clipboard, hands):
        self.clipboard, self.hands = clipboard, hands  # with take(), give(text), and back(kept)
        self.quick = None                    # keeps a result, for "type the answer" (quick.py)
        self.read = None                     # reads a text out loud (reading.py)
        self.lists = self.timers = None      # for "add this to my shopping list" and "remind me about this at 3" (lists.py, timers.py)
        self.notes = None                    # for "make a note of this" (notes.py)
        self.snippets = None                 # texts that are kept under a name (snippets.py)
        self._lock, self._owed = threading.Lock(), None  # what belongs on the clipboard, and what is on it
        self._giving = None                  # the thread that gives it back

    def _keys(self, letter: str):
        self.hands.press(("cmd+" if sys.platform == "darwin" else "ctrl+") + letter)

    def settle(self, after: float = 0.0):
        """Gives back what was on the clipboard before, once the app has had time to take what was pasted."""
        time.sleep(after)
        with self._lock:  # not for longer: the clipboard needs the interface's thread, and that may be waiting here
            owed, self._owed = self._owed, None
        if owed and self.clipboard.text() == owed[1]:  # or the person has copied something meanwhile
            self.clipboard.back(owed[0])

    def finish(self):
        if self._giving:
            self._giving.join()

    def _paste(self, text: str, kept: dict):
        self.clipboard.give(text)
        self._owed = kept, text
        try:
            self._keys("v")
        finally:
            self._giving = threading.Thread(target=self.settle, args=(self.PASTE_S,), daemon=True)
            self._giving.start()

    def carry_out(self, step: dict, open_page) -> str:
        """Does it, and gives what to tell."""
        from .quick import figures, shown  # here, as that needs commands.py, which needs this
        self.finish()
        if step["how"] == "take back":
            if step["what"] == "note":
                return self.notes.undo()
            return self.lists.undo() if step["what"] == "list" else self.timers.said("cancel the last reminder")
        if step["how"] == "restore":
            return self.snippets.restore(step["name"], step["text"])
        if step["how"] == "insert":
            if (text := self.snippets.all.get(step["name"])) is None:
                raise ValueError(f"your {step['name']} is no longer saved")
            self._paste(text, self.clipboard.take())
            step["changed"] = True
            return "Done."
        if step["how"] == "keep" and step["copied"]:
            if not (text := self.clipboard.text()).strip():
                raise ValueError("there is no text on the clipboard")
            return self.snippets.keep(step, text)
        if step["how"] == "plain":
            if not (text := self.clipboard.text()):
                raise ValueError("there is no text on the clipboard")
            self._paste(text, self.clipboard.take())
            step["changed"] = True
            return "Pasted without formatting."
        kept, pasted = self.clipboard.take(), False  # and it is empty now, so that a copy shows
        try:
            self._keys("c")
            end = time.monotonic() + self.COPY_S
            while not (text := self.clipboard.text()) and time.monotonic() < end:
                self.hands.wait(0.02)
            if step["how"] == "replace" and text != step["was"]:
                pasted = True  # it stays there, so that the work is not lost
                self.clipboard.give(step["text"])
                return "That text is no longer selected, so I put the new one on the clipboard."
            if not text.strip():
                raise Nothing("no text is selected. Select some, then say it again")
            how = step["how"]
            if how == "words":
                if len(text) > self.LONGEST:
                    raise ValueError("that is too much text at once. Select a shorter part")
                step["chosen"] = text
                return ""
            if how == "keep":
                return self.snippets.keep(step, text)
            if how == "list":
                things = [t for t in (" ".join(WRONG_END.sub("", r.strip()).split()) for r in text.splitlines()) if t]
                if len(things) > 50:
                    raise ValueError("that is too much for a list")
                told = self.lists.add(step["list"], things)
                step["did"] = self.lists.changed()
                return told
            if how == "note":
                told = self.notes.add(text)
                step["did"] = True
                return told
            if how == "remind":
                words = " ".join(text.split())
                words = words if len(words) <= 100 else words[:100].rsplit(" ", 1)[0] + "…"
                told = self.timers.said(f"remind me {step['when']} to look at “{words}”")
                if not told:
                    raise ValueError(f"I don't know when “{step['when']}” is")
                step["did"] = told.startswith("I'll remind")
                return told
            if how == "count":
                words, letters = len(re.findall(r"\S*\w\S*", text)), len(text.strip())
                return f"{words:,} word{'' if words == 1 else 's'} and {letters:,} character{'' if letters == 1 else 's'}."
            if how in ("sum", "average"):
                found = numbers(text)
                if len(found) < 2:
                    raise ValueError("I can't find several numbers in what is selected")
                total = sum(found)
                result = total if how == "sum" else total / len(found)
                if self.quick:
                    self.quick.keep(result)
                return f"The {len(found)} numbers add up to {shown(total)}." if how == "sum" else f"The average of the {len(found)} numbers is {shown(result)}."
            if how == "math":
                if not (told := self.quick and len(text) < 120 and self.quick.sums(figures("what is " + text.strip().rstrip("= ").lower()))):
                    raise ValueError("that isn't a sum I can work out")
                return told
            if how == "aloud":
                if not self.read:
                    raise ValueError("I have no voice here")
                return self.read(text)
            if how == "google":
                words = " ".join(text.split())
                if len(words) > 300:
                    raise ValueError("that is too much text to search for")
                open_page("https://www.google.com/search?q=" + quote_plus(words))
                return "Here is what Google finds."
            new = changed(text, how) if how != "replace" else text[:len(text) - len(text.lstrip())] + step["text"].strip() + text[len(text.rstrip()):]
            if new == text:
                return "It is like that already."
            pasted = step["changed"] = True
            self._paste(new, kept)
            return "Done."
        finally:
            if not pasted:
                self.clipboard.back(kept)
