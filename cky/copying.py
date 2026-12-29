"""Copies something that can be seen on the screen: "Copy the email address", "Copy the code", "Copy the text on this page".

It takes the words that the watcher has read, so it also works where nothing can be selected, such as in a picture, a paused video
or a dialog. All on this computer: Claude is told that something was copied, not what.
"""
import re
import time

from .commands import CALLED, FILLER, plain
from .eye import BAR, HIDDEN, Item, norm
from .numbers import ORDER
from .reading import blocks, column, lines

_HERE = r"(?: (?:on|from|in|of) (?:the|my|this|that) (?:screen|page|window|picture|image|photo|video|article))?"
_NTH = rf"(?:(?P<nth>{'|'.join(ORDER)}) )?"
KINDS = {"email address": r"(?:e ?-?mail(?: address)?)", "phone number": r"(?:(?:tele)?phone(?: number)?|mobile number)",
         "link": r"(?:link|url|web ?address|web ?site)",
         "code": r"(?:(?:verification |security |login |log in |sign in |confirmation |one time |discount |promo |coupon |tracking |booking )?code)"}
ONE = re.compile(rf"copy (?:the |that |this |my )?{_NTH}(?:{'|'.join(f'(?P<{k.split()[0]}>{p})' for k, p in KINDS.items())}){_HERE}")
PAGE = re.compile(r"copy (?:all )?(?:of )?(?:the )?(?:text|words|article)(?: (?:on|from|in|of) (?:the|this|that) (?:page|article|window|picture|image|photo|video))?")
ALL = re.compile(r"copy (?:everything|all (?:the |of the )?(?:text|words)|the (?:text|words)) (?:on|from) (?:the|my|this) screen")
LINE = re.compile(rf"copy the {_NTH}(?:line|row|sentence) (?:that says|that contains|saying|with|about|containing)(?: the words?)? (?P<w>.+)")
PICK = re.compile(rf"(?:copy )?(?:the )?(?P<nth>{'|'.join(ORDER)})(?: one)?")

ENDS = "com|org|net|edu|gov|info|biz|app|dev|page|shop|online|site|io|ai|co|me|tv|us|uk|ca|au|nz|ie|de|fr|es|it|nl|be|ch|at|se|no|dk|fi|pl|cz|pt|eu|in|jp|kr|br|mx"
EMAIL = re.compile(r"[\w.+-]*\w ?@ ?[\w-]+(?:\.[\w-]+)+")
LINK = re.compile(rf"(?<![\w@.-])(?:https?://[^\s\"“”<>|]+|(?:[a-z0-9-]+\.)+(?:{ENDS})\b(?!@)(?:/[^\s\"“”<>|]*)?)", re.I)
PHONE = re.compile(r"(?<![\w.,/$€£#-])\+?\(?\d[\d ()./-]{5,18}\d(?![\w%-]|[.,/]\d)")
DATE = re.compile(r"\d{4}[-/.]\d\d?[-/.]\d\d?|\d\d?[-/.]\d\d?[-/.]\d{2,4}|(?:19|20)\d\d ?- ?(?:19|20)\d\d|\d{1,3}(?:\.\d{1,3}){3}")
CODE = re.compile(r"(?<![\w.,$€£-])(?:G-(?=\d{6}\b))?(?:[A-Z]-\d{4,8}|\d{3}[ -]\d{3}|\d{4,8}|(?=[A-Z-]*\d)[A-Z0-9]{2,}(?:-[A-Z0-9]{2,})*|[A-Z0-9]{3,}(?:-[A-Z0-9]{3,})+)(?![\w%-]|[.,:]\d)")
NEAR = re.compile(r"\b(?:codes?|otp|coupon|voucher|tracking|booking reference)\b", re.I)


def _phone(text: str) -> bool:
    return 7 <= len(re.sub(r"\D", "", text)) <= 15 and not DATE.fullmatch(text) and (text[0] in "+(0" or bool(re.search(r"\d[ ()./-]+\d", text)))


def find(kind: str, items: list[Item]) -> list[str]:
    """All of this kind that can be seen, from the top down, each once."""
    items = sorted((i for i in items if i.kind != BAR and HIDDEN not in i.text), key=lambda i: (i.y, i.x))
    got = []
    if kind == "email address":
        got = [m[0].replace(" ", "") for i in items for m in EMAIL.finditer(i.text)]
    elif kind == "link":
        got = [m[0].rstrip(".,;:!?)…") for i in items for m in LINK.finditer(EMAIL.sub(" ", i.text))]
    elif kind == "phone number":
        got = [m[0].strip() for i in items for m in PHONE.finditer(i.text) if _phone(m[0].strip())]
    else:  # a code is only a code if something says so, on its line or just above or below
        says = [i for i in items if NEAR.search(i.text)]
        best = []
        for i in items:
            for m in CODE.finditer(i.text):
                away = [abs(i.y - s.y) / max(s.h, 12) for s in says if i is s or abs(i.x - s.x) < (i.w + s.w) / 2 + 40 and abs(i.y - s.y) < 6 * max(s.h, 12)]
                word = m[0][2:] if re.fullmatch(r"G-\d{6}", m[0]) else m[0]  # there, the G is in the box already
                if away and not re.fullmatch(r"(?:19|20)\d\d", word):
                    best.append((min(away) > 0, re.sub(r"^(\d{3})[ -](\d{3})$", r"\1\2", word)))
        got = [code for far, code in best if not far] or [code for _, code in best]
    seen = set()
    return [g for g in got if not (norm(g) in seen or seen.add(norm(g)))]


def written(found: list) -> str:
    """Lines as paragraphs, with an empty line between them."""
    out = []
    for block in blocks(found):
        text = ""
        for l in block:
            text = text[:-1] + l.text if re.search(r"[^\W\d_]-$", text) and l.text[:1].islower() else f"{text} {l.text}".strip()
        out.append(text)
    return "\n\n".join(out)


class Copying:
    PICK_S = 60  # how long "the second one" can follow a question

    def __init__(self, scene, clipboard):
        self.scene, self.clipboard = scene, clipboard  # clipboard(text) keeps it, clipboard(None) brings the last one back
        self._choice, self._asked = [], -999.0
        self._new = False

    def changed(self) -> bool:
        """Whether something was copied since the last look."""
        new, self._new = self._new, False
        return new

    def undo(self) -> str:
        return "Your clipboard has what it had before." if self.clipboard(None) else "There was no text on your clipboard before, so I left it."

    def _copy(self, text: str, what: str) -> str:
        self.clipboard(text)
        self._choice, self._new = [], True
        return f"Copied {what}. Say “paste” to use it."

    def _one_of(self, found: list[str], nth: str | None, name: str) -> str | None:
        if nth:
            at = ORDER[nth]
            if at > len(found):
                return f"I see only {len(found)} here."
            return self._copy(found[at - 1 if at > 0 else -1], f"“{self._short(found[at - 1 if at > 0 else -1])}”")
        if len(found) == 1:
            return self._copy(found[0], f"“{self._short(found[0])}”")
        self._choice, self._asked = found, time.monotonic()
        shown = "; ".join(f"{n}. {self._short(f, 50)}" for n, f in enumerate(found[:5], 1))
        more = f"; and {len(found) - 5} more" if len(found) > 5 else ""
        return f"I see {len(found)} {name}{'es' if name.endswith('s') else 's'}: {shown}{more}. Say “the second one”, for example."

    @staticmethod
    def _short(text: str, most: int = 90) -> str:
        return text if len(text) <= most else text[:most - 1].rstrip() + "…"

    def said(self, text: str) -> str | None:
        """Copies what was asked for. None if this was about something else, or if it can't be seen, so that Claude can look."""
        text = plain(FILLER.sub("", CALLED.sub("", text.strip()))).removesuffix(" please")
        if self._choice and time.monotonic() - self._asked < self.PICK_S and (m := PICK.fullmatch(text)):
            return self._one_of(self._choice, m["nth"], "")
        items = list(self.scene.items)
        if m := ONE.fullmatch(text):
            kind = next(k for k in KINDS if m[k.split()[0]])
            return self._one_of(found, m["nth"], kind) if (found := find(kind, items)) else None
        if m := LINE.fullmatch(text):
            words = norm(m["w"])
            fits = [l.text for l in lines([i for i in items if i.kind != BAR]) if f" {words} " in f" {norm(l.text)} "]
            return self._one_of(list(dict.fromkeys(fits)), m["nth"], "line") if words and fits else None
        found = lines(items) if ALL.fullmatch(text) else column(items) if PAGE.fullmatch(text) else []
        if not found:
            return None
        text = written(found)
        return self._copy(text, f"{len(text.split())} words, from “{self._short(found[0].text, 40)}” on")
