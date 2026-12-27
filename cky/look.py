"""How the app itself looks, and changing that while it runs from what the person says or types.

parse() handles plain requests ("make yourself bigger") at once, with no model call. It only acts when the sentence
is clearly about the app, or follows straight after another change to its look. Anything else goes to the model,
which has the restyle tool for it. Limits here keep every look readable. The words on Stop and on the approval
buttons are not part of a look, so nothing can hide or rename them.
"""
import colorsys
import json
import re
import threading
from dataclasses import asdict, dataclass, field, fields, replace

ORANGE, PURPLE = "#f0713c", "#8b3df0"
WORDS = {"hint": "Say it, or type it here", "ready": "Ready", "listening": "Listening", "off": "Microphone off"}
LONGEST = 60  # letters in one of the words above
LIMITS = {"scale": (0.75, 2.0), "width": (320, 760), "text_size": (0.85, 1.6), "opacity": (0.75, 1.0),
          "corners": (0.0, 1.0), "pointer_scale": (0.7, 2.5)}
COLORS = {
    "red": "#e5484d", "orange": ORANGE, "yellow": "#f5c542", "gold": "#d4a72c", "green": "#30a46c", "lime": "#99d52a",
    "mint": "#7ce2c4", "teal": "#12a594", "turquoise": "#2dd4bf", "cyan": "#22c7e0", "blue": "#3b82f6",
    "navy": "#1b2a52", "navy blue": "#1b2a52", "sky blue": "#7cc4fa", "baby blue": "#a9d6fb", "indigo": "#5b5bd6",
    "purple": PURPLE, "violet": "#7c5cf0", "lavender": "#b9a5f2", "lilac": "#c8a8ea", "magenta": "#d6409f",
    "pink": "#ec6cb0", "hot pink": "#ff3d9a", "rose": "#e8527a", "maroon": "#7a1f35", "burgundy": "#6d1a36",
    "coral": "#ff7f61", "salmon": "#fa9080", "peach": "#ffb38a", "brown": "#8b5e3c", "tan": "#cfae86",
    "beige": "#eadfc8", "cream": "#fbf3dc", "white": "#ffffff", "black": "#0b0b0d", "gray": "#8b8d98",
    "grey": "#8b8d98", "silver": "#c3c5cd", "charcoal": "#2b2d33", "olive": "#7d7a2e",
}
DARK, LIGHT = "#17181d", "#fcfcfd"


# Colors, as "#rrggbb"
def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def mix(a: str, b: str, part: float) -> str:
    return "#" + "".join(f"{round(x + (y - x) * part):02x}" for x, y in zip(_rgb(a), _rgb(b)))


def contrast(a: str, b: str) -> float:
    def light(color):
        r, g, b_ = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (c / 255 for c in _rgb(color)))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b_
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def ink_for(on: str) -> str:
    return max(("#ffffff", "#0b0b0d"), key=lambda c: contrast(c, on))


def readable(color: str, on: str, need: float) -> str:
    """The color itself, or the nearest one that can be told apart from what is behind it."""
    for step in range(11):
        if contrast(made := mix(color, ink_for(on), step / 10), on) >= need:
            return made
    return ink_for(on)


def color_of(words: str) -> str | None:
    words = re.sub(r"^(?:the |a |an )?(?:colou?r )?(?:of )?|\s*(?:colou?r(?:ed)?|please)$", "", words.strip().lower()).strip()
    if re.fullmatch(r"#?[0-9a-f]{6}", words):
        return "#" + words[-6:]
    if words in COLORS:
        return COLORS[words]
    if m := re.fullmatch(r"(very )?(light|pale|pastel|soft|dark|deep|bright|vivid)[ -](.+)", words):
        if m[3] in COLORS:
            toward, part = {"light": ("#ffffff", .4), "pale": ("#ffffff", .55), "pastel": ("#ffffff", .5), "soft": ("#ffffff", .3),
                            "dark": ("#000000", .45), "deep": ("#000000", .3)}.get(m[2], ("#ffffff", 0))
            return mix(COLORS[m[3]], toward, min(.75, part * (1.4 if m[1] else 1)))
    return None


@dataclass(frozen=True)
class Look:
    scale: float = 1.0
    width: float = 430
    text_size: float = 1.0
    theme: str = "auto"      # auto follows the computer; or dark, light
    accent: str = ORANGE     # the mark, the main button and the light that runs while working
    highlight: str = ""      # the second color, which accent runs into. Empty: one that goes with accent
    pointer: str = ""        # empty: the same as accent
    background: str = ""     # empty: from the theme
    text: str = ""           # empty: whatever reads best on the background
    font: str = ""           # empty: the computer's own
    opacity: float = 1.0
    corners: float = 1.0     # 0 is square, 1 is fully round
    pointer_scale: float = 1.0
    place: str = "top right"
    compact: bool = False    # without the typing field
    motion: bool = True
    words: dict = field(default_factory=dict)  # only what differs from WORDS

    def word(self, key: str) -> str:
        return self.words.get(key, WORDS[key])


@dataclass(frozen=True)
class Skin:
    """The exact colors and sizes to paint, worked out from a look."""
    scale: float
    width: float
    text_size: float
    opacity: float
    corners: float
    pointer_scale: float
    paper: str
    raised: str
    line: str
    ink: str
    quiet: str
    accent: str
    on_accent: str
    glow: str
    pointer: str
    pointer_glow: str
    font: str


def partner(color: str) -> str:
    """A second color to go with this one: purple for the usual orange, otherwise a neighbor on the color wheel."""
    if color == ORANGE:
        return PURPLE
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in _rgb(color)))
    return "#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hls_to_rgb((h + 0.14) % 1, l * 0.85, s))


def skin(look: Look, dark: bool) -> Skin:
    dark = dark if look.theme == "auto" else look.theme == "dark"
    paper = look.background or mix(DARK if dark else LIGHT, look.highlight or partner(look.accent), 0.03)
    best = ink_for(paper)
    raised = mix(paper, best, 0.09)
    if contrast(best, raised) < 4.5:  # a middling background: go the other way, so that text stays clear
        raised = mix(paper, ink_for(best), 0.12)
    behind = min(paper, raised, key=lambda c: contrast(best, c))
    ink = readable(look.text or mix(best, paper, 0.05), behind, 4.5)
    accent, pointer = readable(look.accent, paper, 3), look.pointer or look.accent
    return Skin(look.scale, look.width, look.text_size, look.opacity, look.corners, look.pointer_scale,
                paper, raised, mix(paper, best, 0.16), ink, readable(mix(ink, paper, 0.36), behind, 4.5),
                accent, ink_for(accent), look.highlight or partner(look.accent), pointer,
                look.highlight or partner(pointer), look.font)


def between(a: Skin, b: Skin, part: float) -> Skin:
    if part >= 1:
        return b
    out = {}
    for f in fields(Skin):
        x, y = getattr(a, f.name), getattr(b, f.name)
        out[f.name] = y if f.name == "font" else mix(x, y, part) if isinstance(x, str) else x + (y - x) * part
    return Skin(**out)


# Checking and setting single values, for the model, the saved file and parse()
def _number(name: str, value, now: float) -> float:
    if isinstance(value, str):
        if not (m := re.fullmatch(r"x\s*(\d+(?:\.\d+)?)", value.strip())):
            raise ValueError(f"{name} needs a number, or a factor such as x1.2")
        value = now * float(m[1])
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise ValueError(f"{name} needs a number")
    low, high = LIMITS[name]
    return round(min(high, max(low, value)), 3)


def _place(value: str) -> str:
    words = str(value).lower().replace("centre", "center").split()
    across = next((w for w in words if w in ("left", "right")), None)
    down = next((w for w in words if w in ("top", "bottom")), None)
    if across is None and down is None and not {"center", "middle"} & set(words):
        raise ValueError("place is such as top right, bottom center or middle left")
    return f"{down or 'middle'} {across or 'center'}"


def _font(value: str, fonts) -> str:
    said = str(value).strip().lower()
    if said in ("", "default", "normal", "system", "standard"):
        return ""
    kinds = {"serif": ("New York", "Georgia", "Cambria", "Times New Roman", "DejaVu Serif"),
             "mono": ("SF Mono", "Menlo", "Cascadia Mono", "Consolas", "DejaVu Sans Mono"),
             "rounded": ("SF Pro Rounded", "Arial Rounded MT Bold", "Nunito", "Quicksand"),
             "handwriting": ("Bradley Hand", "Segoe Print", "Ink Free", "Noteworthy")}
    kinds |= {"monospace": kinds["mono"], "coding": kinds["mono"], "typewriter": ("American Typewriter", "Courier New"),
              "handwritten": kinds["handwriting"], "round": kinds["rounded"]}
    have = {f.lower(): f for f in fonts}
    for name in kinds.get(said, (said,)):
        if name.lower() in have:
            return have[name.lower()]
    raise ValueError(f"I can't find the font {value} on this computer.")


def restyled(look: Look, changes: dict, fonts=()) -> Look:
    """A new look with these changes. ValueError says what was wrong, and then nothing has changed."""
    new = {}
    for name, value in changes.items():
        if name in LIMITS:
            new[name] = _number(name, value, getattr(look, name))
        elif name in ("accent", "highlight", "pointer", "background", "text"):
            made = "" if value in ("", "default") else color_of(str(value))
            if made is None:
                raise ValueError(f"I don't know the color {value}.")
            new[name] = made or (ORANGE if name == "accent" else "")
        elif name == "theme":
            if value not in ("auto", "dark", "light"):
                raise ValueError("theme is auto, dark or light")
            new[name] = value
            if "background" not in changes:
                new |= {"background": ""} | ({} if "text" in changes else {"text": ""})
        elif name == "font":
            new[name] = _font(value, fonts)
        elif name == "place":
            new[name] = _place(value)
        elif name in ("compact", "motion"):
            if not isinstance(value, bool):
                raise ValueError(f"{name} is true or false")
            new[name] = value
        elif name == "words":
            if not isinstance(value, dict) or not all(isinstance(v, str) for v in value.values()) or set(value) - set(WORDS):
                raise ValueError("words can set " + ", ".join(WORDS))
            words = dict(look.words)
            for key, said in value.items():
                said = " ".join(said.split())
                if len(said) > LONGEST:
                    raise ValueError(f"That's too long for the bar. Up to {LONGEST} letters fit.")
                words[key] = said
            new[name] = {k: v for k, v in words.items() if v and v != WORDS[k]}
        else:
            raise ValueError(f"unknown part {name!r}")
    return replace(look, **new)


def describe(old: Look, new: Look) -> str:
    """One short sentence on what changed."""
    if old == new:
        return "That's already how I look."
    said = []
    for f in fields(Look):
        a, b = getattr(old, f.name), getattr(new, f.name)
        if a == b:
            continue
        if f.name in ("scale", "text_size", "pointer_scale"):
            low, high = LIMITS[f.name]
            end = " (the smallest)" if b == low else " (the largest)" if b == high else ""
            said.append({"scale": "size", "text_size": "text", "pointer_scale": "pointer"}[f.name] + f" {b:.0%}{end}")
        elif f.name == "words":
            said.append("new text")
        elif f.name == "place":
            said.append("moved to the " + b)
        elif f.name == "theme":
            said.append("matching your computer" if b == "auto" else f"{b} mode")
        elif f.name == "compact":
            said.append("compact" if b else "full bar")
        elif f.name == "motion":
            said.append("animations on" if b else "animations off")
        elif f.name == "font":
            said.append("font " + (b or "back to standard"))
        elif f.name in ("accent", "highlight", "pointer", "background", "text"):
            name = next((k for k, v in COLORS.items() if v == b), b or "back to standard")
            said.append(f"{f.name} {name}" if f.name != "text" else f"text color {name}")
        else:
            said.append({"width": "wider" if b > a else "narrower", "opacity": "more solid" if b > a else "more see-through",
                         "corners": "rounder" if b > a else "squarer"}[f.name])
    line = ", ".join(said)
    return line[0].upper() + line[1:] + "."


# Understanding a sentence
# The app's name as speech recognition may write it, and its earlier names.
NAME = r"(?:cky|ckye|sky|skye|kai|kye|ski|c\.? ?k\.? ?y\b\.?|see ?k ?y|claudives?|claude|(?:claude|cloud)[ -]?dives?|cky)"
_THING = r"(?:bar|interface|ui|look|appearance|size|design|style|theme|widget)"
OWNER = rf"(?:your|{NAME}(?:'s|’s)?|its)"
WHOLE = re.compile(rf"(?:{NAME}|yourself|you|your ?self|{OWNER} (?:own )?(?:whole |entire )?{_THING}|the (?:bar|interface|ui)|the {NAME} {_THING})")
PARTS = {"text": r"text|words|letters|lettering|writing|placeholder|hint|greeting|message|prompt", "font": r"font|typeface",
         "pointer": r"(?:mouse )?(?:pointer|cursor)|arrow|mouse", "background": r"background|backdrop",
         "accent": r"accent|buttons?|main colou?r", "highlight": r"highlights?|second colou?r", "corners": r"corners|edges"}
LEAD = re.compile(r"^(?:(?:hey|hi|ok|okay|um|uh|so|now|please|just|also|and|then|can you|could you|would you|will you|"
                  r"i want you to|i'd like you to|i want to|let's|go ahead and)\b[\s,]*)+", re.I)
HOW_MUCH = {"a little": .1, "a little bit": .1, "a bit": .1, "a tiny bit": .05, "slightly": .1, "somewhat": .1, "even": .2,
            "much": .5, "a lot": .5, "way": .5, "far": .5, "": .2}
UP = {"bigger", "larger", "big", "large", "huge", "giant", "as big as possible", "as big as you can", "massive"}
DOWN = {"smaller", "tinier", "small", "tiny", "little", "littler", "as small as possible", "as small as you can"}
MOST = {"huge", "giant", "massive", "tiny"}
# If a new text ends in one of these, the sentence probably holds a second request.
VERBS = r"(?:make|change|move|open|type|search|go|turn|set|click|press|send|close|switch|find|play|delete|write)"
QUOTES = "\"“”'‘’"


def _part_of(words: str, recent: bool) -> str | None:
    words = re.sub(r"\s+", " ", words.strip().lower())
    if WHOLE.fullmatch(words):
        return "all"
    if recent and words in ("it", "that", "this", "everything", "size", "the size", "the whole thing"):
        return "all"
    tail = r"(?: (?:size|colou?r|shape|style))?"
    for part, names in PARTS.items():
        owner = rf"{OWNER} (?:own )?" if not recent else rf"(?:{OWNER} (?:own )?|the )?"
        if re.fullmatch(rf"{owner}(?:{names}){tail}", words) or re.fullmatch(rf"the (?:{names}){tail} (?:in|on|of) (?:{WHOLE.pattern})", words):
            return part
    if recent and re.fullmatch(r"(?:the |your )?colou?r", words):
        return "all"
    if re.fullmatch(rf"{OWNER} colou?r", words):
        return "all"
    return None


def _sized(part: str, value: str) -> dict | None:
    name = {"all": "scale", "text": "text_size", "font": "text_size", "pointer": "pointer_scale"}.get(part)
    if not name:
        return None
    if value in ("normal size", "regular size", "the normal size", "its normal size", "your normal size", "standard size"):
        return {name: 1.0} | ({"compact": False} if part == "all" else {})
    if m := re.fullmatch(r"(?:by )?(\d+) ?(?:%|percent)(?: (bigger|larger|smaller))?", value):
        n = int(m[1]) / 100
        return {name: f"x{1 + n:.3f}"} if m[2] in ("bigger", "larger") else {name: f"x{max(0, 1 - n):.3f}"} if m[2] else {name: n}
    if value in ("twice as big", "twice as large", "twice the size", "double the size", "double size", "double", "two times bigger"):
        return {name: "x2"}
    if value in ("half the size", "half as big", "half size", "half"):
        return {name: "x0.5"}
    if m := re.fullmatch(rf"(?:({'|'.join(sorted(filter(None, HOW_MUCH), key=len, reverse=True))}) )?(.+)", value):
        much, word = m[1] or "", m[2]
        if word in MOST or word.startswith("as "):
            return {name: LIMITS[name][word in UP]}
        if word in UP:
            return {name: f"x{1 + HOW_MUCH[much]:.3f}"}
        if word in DOWN:
            return {name: f"x{1 / (1 + HOW_MUCH[much]):.3f}"}
    return None


def _valued(part: str, value: str, look: Look, fonts) -> dict | None:
    """What setting this part to this value changes, or None when the value makes no sense for it."""
    value = re.sub(r"^(?:be |look |to be |to )|(?: again| instead| please)$", "", value.strip().lower().rstrip(".!?,")).strip()
    if (got := _sized(part, value)) is not None:
        return got
    much = next((k for k in sorted(HOW_MUCH, key=len, reverse=True) if k and value.startswith(k + " ")), "")
    bare = value[len(much):].strip()
    more = re.sub(r"^more ", "", bare)
    if part in ("all", "background"):
        if bare in ("dark", "dark mode", "a dark theme", "dark theme", "night mode", "light", "light mode", "a light theme", "light theme", "bright"):
            return {"theme": "dark" if re.search("dark|night", bare) else "light"}
        if bare in ("darker", "lighter", "brighter"):
            now = look.background or {"dark": DARK, "light": LIGHT}.get(look.theme)
            if not now or (bare == "darker") == (ink_for(now) != "#ffffff") and not look.background:
                return {"theme": "dark" if bare == "darker" else "light"}
            return {"background": mix(now, "#000000" if bare == "darker" else "#ffffff", 0.3)}
        if more in ("transparent", "see-through", "see through", "translucent", "glassy"):
            return {"opacity": look.opacity - 0.1 if more != bare else 0.8}
        if more in ("solid", "opaque"):
            return {"opacity": 1.0}
    if part in ("all", "corners"):
        if more in ("round", "rounder", "rounded", "rounded corners", "round corners"):
            return {"corners": min(1.0, look.corners + 0.35) if more == "rounder" else 1.0}
        if more in ("square", "squarer", "sharp", "sharper", "boxy", "boxier", "square corners", "sharp corners"):
            return {"corners": 0.1 if more in ("square", "sharp", "boxy", "square corners", "sharp corners") else look.corners - 0.35}
    if part == "all":
        if bare in ("wider", "wide", "longer"):
            return {"width": f"x{1 + HOW_MUCH[much]:.3f}"}
        if bare in ("narrower", "narrow", "shorter", "thinner"):
            return {"width": f"x{1 / (1 + HOW_MUCH[much]):.3f}"}
        if more in ("compact", "minimal", "mini", "collapsed", "minimalist"):
            return {"compact": True}
        if more in ("expanded", "full", "full size"):
            return {"compact": False}
    if made := color_of(value):
        if part == "all" and value in ("black", "white"):
            return {"background": value, "text": ""}
        name = {"all": "accent", "font": "text"}.get(part, part)
        return {name: made} if name in ("accent", "highlight", "text", "pointer", "background") else None
    if part == "font" or part == "text" and value in ("serif", "mono", "monospace", "rounded", "handwriting", "handwritten"):
        return {"font": _font(value, fonts), }
    return None


def _word_key(words: str, look: Look, recent: bool) -> str | None:
    """Which of the app's own words this names: by what it says now, or as "your listening text"."""
    owned = re.match(rf"{OWNER} ", words, re.I)
    bare = re.sub(rf"^(?:{OWNER} |the )", "", words.strip(), flags=re.I)
    if m := re.fullmatch(r"(hint|ready|listening|off|microphone off) (?:text|word|words|message|label|status)", bare, re.I):
        return m[1].lower().replace("microphone ", "") if owned or recent else None
    bare = bare.strip(QUOTES + " ")
    key = next((k for k in WORDS if look.word(k).lower().rstrip(".") == bare.lower().rstrip(".")), None)
    return key if key and (owned or recent or key == "hint") else None


def _one(text: str, look: Look, recent: bool, fonts) -> dict | None:
    text = LEAD.sub("", text.strip()).strip()
    named = re.match(rf"{NAME}\b[\s,]+", text, re.I)
    if named and not re.match(r"['’]s\b", text[named.end() - 1:]):
        text = LEAD.sub("", text[named.end():])
        # "Cky bigger", "Cky, dark mode"
        if (got := _valued("all", text, look, ()) if not re.match(r"(?:make|change|set|turn|move)\b", text, re.I) else None) is not None:
            return got
    text = re.sub(r"(?:,?\s+(?:please|for me|now|right now|thanks|thank you))+[.!?]*$", "", text, flags=re.I).strip()
    if not re.search(rf"[{QUOTES}]$", text):
        text = text.rstrip("., ")
    self_, low = bool(named) or recent, text.lower().rstrip(".!?, ")

    if re.fullmatch(rf"(?:turn|switch) (?:off|on) {OWNER} (?:animations?|motion)|(?:turn|switch) {OWNER} (?:animations?|motion) (?:off|on)|stop {OWNER} animations?", low):
        return {"motion": bool(re.search(r"\bon\b", low))}

    # Words
    said = None
    if m := re.fullmatch(rf"(?:make|have|let) (.+?) (?:say|read) (.+?)(?: instead of (.+))?", text, re.I | re.S):
        if _part_of(m[1], recent) in ("all", "text"):
            said = (_word_key(m[3], look, True) if m[3] else "hint"), m[2]
    elif m := re.fullmatch(r"(?:say|write|put) (.+?) instead of (.+)", text, re.I | re.S):
        said = (_word_key(m[2], look, True) if self_ else None), m[1]
    elif m := re.fullmatch(r"(?:change|set|replace|rename|switch|turn) (.+?) (?:to say|to read|to|with|into) (.+)", text, re.I | re.S):
        part, value = _part_of(m[1], recent), m[2].strip()
        quoted = value[:1] in QUOTES
        if part and not quoted and (got := _valued(part, value, look, fonts)) is not None:
            return got
        said = _word_key(m[1], look, recent) or ("hint" if part == "text" else None), value
        if part == "all" and quoted:
            said = "hint", value
    if said:
        key, value = said[0], said[1].strip()
        if not key or not value.strip(QUOTES) or value[0] not in QUOTES and re.search(rf"\b(?:and|then) {VERBS}\b", value, re.I):
            return None
        return {"words": {key: value.strip(QUOTES)}}

    if m := re.fullmatch(rf"(?:make|turn|paint|color|colour|set) (.+)", low):
        # The value is the longest ending that fits a known part before it.
        spots = [i.start() for i in re.finditer(" ", m[1])]
        for spot in reversed(spots):
            if part := _part_of(m[1][:spot], recent):
                return _valued(part, m[1][spot:], look, fonts)
        return None
    if m := re.fullmatch(r"(?:be|get|become|grow|look) (.+)", low):
        return _sized("all", m[1]) if not self_ else _valued("all", m[1], look, fonts)
    if m := re.fullmatch(r"(shrink|enlarge|grow|widen|expand|collapse) (.+?)(?: (a little|a bit|a little bit|a lot|slightly))?(?: by (\d+) ?(?:%|percent))?", low):
        if not (part := _part_of(m[2], recent)):
            return None
        if m[1] in ("expand", "collapse"):
            return {"compact": m[1] == "collapse"} if part == "all" else None
        if m[1] == "widen":
            return {"width": "x1.2"} if part == "all" else None
        word = "smaller" if m[1] == "shrink" else "bigger"
        return _sized(part, f"{m[4]}% {word}" if m[4] else f"{m[3]} {word}" if m[3] else word)
    if m := re.fullmatch(r"(?:move|put|go|slide|place|stick)(?: (.+?))??(?: over)?(?: back)?(?: to| in| at| on)?(?: the| my)? "
                         r"((?:(?:top|bottom|upper|lower|left|right|middle|center|centre)(?:[ -]|$))+)"
                         r"(?:(?:hand )?(?:corner|side|edge))?(?: ?of (?:the|my) screen)?", low):
        if _part_of(m[1], recent) == "all" if m[1] else self_:
            words = m[2].replace("-", " ").replace("upper", "top").replace("lower", "bottom").replace("centre", "center").split()
            down, across = look.place.split()
            if len(words) == 1 and words[0] in ("left", "right"):
                return {"place": f"{down} {words[0]}"}
            if len(words) == 1 and words[0] in ("top", "bottom"):
                return {"place": f"{words[0]} {across}"}
            return {"place": " ".join(words)}
        return None
    if self_:
        if low in ("bigger", "smaller", "larger") or re.fullmatch(r"(?:(?:even|a bit|a little|a little bit|a lot|much) )?(?:bigger|smaller|larger|wider|narrower|darker|lighter|rounder)|(?:more|less) .+", low):
            return _valued("all", low, look, fonts)
        if m := re.fullmatch(r"(?:go|use|switch to|try) (.+)", low):
            return _valued("all", m[1], look, fonts)
    return None


def undoes(text: str, recent: bool) -> bool:
    low = LEAD.sub("", text.strip().lower()).strip(" .!?,")
    if recent and low in ("undo", "undo that", "undo it", "change it back", "put it back", "change that back", "revert", "revert that",
                          "go back", "never mind that", "turn it back"):
        return True
    return bool(re.fullmatch(rf"(?:undo|revert) {OWNER} (?:last )?(?:look|change|style|appearance)(?: change)?|(?:change|turn|put) (?:yourself|{NAME}) back", low))


def resets(text: str, recent: bool) -> bool:
    low = re.sub(rf"^{NAME},? ", "", LEAD.sub("", text.strip().lower())).strip(" .!?,")
    who = rf"(?:yourself|{NAME}|{OWNER} (?:whole )?{_THING}" + ("|it|everything)" if recent else ")")
    return bool(re.fullmatch(rf"reset {who}|(?:make|turn|change|set) {who} (?:back )?(?:to )?(?:normal|default|the default|original|the original)(?: again| look)?|"
                             rf"go back to {OWNER} (?:normal|default|original|old|usual) (?:look|self|style|appearance)", low))


def parse(text: str, look: Look, recent: bool = False, fonts=()) -> Look | None:
    """The new look, or None if the sentence is not surely about the app's own look."""
    # Quoted words are kept whole while the sentence is split.
    quoted = re.findall(r'["“][^"”]+["”]', text)
    hidden = re.sub(r'["“][^"”]+["”]', "\0", text.strip())
    parts = [re.sub("\0", lambda _: quoted.pop(0), part) for part in re.split(r",?\s+(?:and then|then|and)\s+|,\s+", hidden)]
    if len(parts) > 1:
        new = look
        for i, part in enumerate(parts):
            got = _one(part, new, recent or i > 0, fonts)
            if got is None and i:  # "make yourself smaller and blue"
                got = _valued("all", part, new, fonts)
            if got is None:
                break
            if i and "words" in got and not re.search(r'["”]', part):
                break
            new = restyled(new, got, fonts)
        else:
            return new
    got = _one(text, look, recent, fonts)
    return None if got is None else restyled(look, got, fonts)


class Looks:
    """The look in use. Keeps it for the next start and remembers earlier ones for undo. Safe to use from any thread."""

    def __init__(self, path, on_change=lambda look: None, fonts=()):
        self.path, self.on_change, self.fonts = path, on_change, fonts
        self._lock, self._before = threading.RLock(), []
        self.now = Look()
        try:
            raw = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            return
        for name, value in raw.items() if isinstance(raw, dict) else ():
            try:  # one bad value must not cost the others
                self.now = restyled(self.now, {name: value}, fonts)
            except (ValueError, TypeError):
                pass

    def _wear(self, new: Look, remember=True) -> str:
        said, old = describe(self.now, new), self.now
        if new == old:
            return said
        if remember:
            self._before = [*self._before[-19:], old]
        self.now = new
        self.on_change(new)
        try:
            self.path.write_text(json.dumps(asdict(new), indent=2), "utf-8")
        except OSError:
            said += " I couldn't save it for next time."
        return said

    def said(self, text: str, recent: bool = False) -> str | None:
        """Changes the look if the sentence asks for that, and says what changed. Otherwise None."""
        with self._lock:
            if undoes(text, recent):
                return self._undo()
            if resets(text, recent):
                self._wear(Look())
                return "Back to my standard look."
            new = parse(text, self.now, recent, self.fonts)
            return None if new is None else self._wear(new)

    def _undo(self) -> str:
        if not self._before:
            return "There's no earlier look to go back to."
        self._wear(self._before.pop(), remember=False)
        return "Changed back."

    def restyle(self, changes: dict) -> str:
        """For the model: the same, from exact values. Returns the whole look, so that it can build on it."""
        with self._lock:
            changes = dict(changes)
            if changes.pop("undo", False):
                self._undo()
            start = Look() if changes.pop("reset", False) else self.now
            self._wear(restyled(start, changes, self.fonts))
            return json.dumps(asdict(self.now) | {"words": WORDS | self.now.words})
