"""Things that are easier said than typed: "Type a heart emoji", "Insert a check mark", "Type today's date". While dictating,
"see you soon smiley face emoji" becomes a sentence with the emoji in it."""
import re
import unicodedata

EMOJI = {n: e for names, e in {
    "smiley|smiley face|smile|smiling face|smiling|happy|happy face": "😊", "laughing|laugh|crying laughing|tears of joy|lol": "😂", "rolling on the floor laughing|rofl": "🤣",
    "grin|grinning": "😁", "wink|winking|winky|winky face|winking face": "😉", "heart eyes|love eyes": "😍", "kiss|kissing|blowing a kiss|kissy face": "😘", "cool|sunglasses": "😎",
    "thinking|thinking face|hmm": "🤔", "sad|sad face|frown": "😢", "crying|cry|sobbing": "😭", "angry|angry face|mad": "😠", "shocked|surprised|surprise": "😮", "scared|scream|screaming": "😱",
    "eye roll|rolling eyes": "🙄", "sleeping|sleepy|sleep": "😴", "sick": "🤒", "mind blown|exploding head": "🤯", "shrug|shrugging": "🤷", "facepalm|face palm": "🤦", "melting|melting face": "🫠",
    "upside down|upside down face": "🙃", "nervous|sweat|sweating|sweat smile": "😅", "party face|partying|partying face": "🥳", "hug|hugging|hugs": "🤗", "pleading|puppy eyes": "🥺",
    "skull|dead": "💀", "ghost": "👻", "poop|poo": "💩", "robot": "🤖", "clown": "🤡", "devil": "😈", "angel": "😇",
    "thumbs up|thumb up|like": "👍", "thumbs down|thumb down|dislike": "👎", "ok hand|okay hand|okay|ok|perfect": "👌", "clap|clapping|clapping hands|applause": "👏", "wave|waving|waving hand": "👋",
    "pray|praying|praying hands|folded hands|please|thank you|thanks": "🙏", "fist bump|fist": "👊", "muscle|strong|flex|biceps": "💪", "peace|peace sign|victory": "✌️", "fingers crossed|crossed fingers": "🤞",
    "handshake|shaking hands": "🤝", "raised hands|raising hands|hands up|hooray": "🙌", "pointing up": "☝️", "pointing right|point right": "👉", "pointing left|point left": "👈", "pointing down|point down": "👇",
    "eyes|looking": "👀", "brain": "🧠", "heart|red heart|love": "❤️", "blue heart": "💙", "green heart": "💚", "yellow heart": "💛", "purple heart": "💜", "orange heart": "🧡", "black heart": "🖤",
    "white heart": "🤍", "pink heart": "🩷", "broken heart|heartbreak": "💔", "two hearts": "💕", "sparkles|sparkle|sparkling|magic": "✨", "star": "⭐", "fire|flame|lit": "🔥", "hundred|100|one hundred": "💯",
    "party|party popper|tada|celebration|celebrate|confetti": "🎉", "balloon": "🎈", "gift|present": "🎁", "cake|birthday cake|birthday": "🎂", "trophy": "🏆", "medal|gold medal": "🥇", "rocket": "🚀",
    "light bulb|lightbulb|idea": "💡", "warning": "⚠️", "check mark|checkmark|green check|check|green check mark|tick": "✅", "cross mark|red x|x|cross": "❌", "question mark": "❓", "exclamation mark|exclamation point": "❗",
    "calendar": "📅", "clock": "🕐", "alarm|alarm clock": "⏰", "hourglass": "⏳", "phone": "📱", "laptop|computer": "💻", "email|envelope|mail": "📧", "pin|pushpin": "📌", "link": "🔗", "lock": "🔒", "key": "🔑",
    "money|money bag": "💰", "dollar": "💵", "chart|graph": "📈", "book": "📖", "books": "📚", "pencil": "✏️", "memo|note": "📝", "camera": "📷", "music|musical notes": "🎶", "microphone": "🎤", "headphones": "🎧",
    "coffee": "☕", "tea": "🍵", "beer": "🍺", "beers|cheers": "🍻", "wine": "🍷", "champagne": "🍾", "pizza": "🍕", "burger|hamburger": "🍔", "taco": "🌮", "sushi": "🍣", "apple": "🍎", "banana": "🍌", "avocado": "🥑",
    "ice cream": "🍦", "cookie": "🍪", "popcorn": "🍿", "dog|puppy": "🐶", "cat|kitty": "🐱", "bear": "🐻", "fox": "🦊", "lion": "🦁", "monkey": "🐵", "unicorn": "🦄", "bird": "🐦", "fish": "🐟", "turtle": "🐢", "butterfly": "🦋",
    "bee": "🐝", "bug": "🐛", "snake": "🐍", "flower|cherry blossom": "🌸", "rose": "🌹", "sunflower": "🌻", "tree": "🌳", "christmas tree": "🎄", "santa": "🎅", "pumpkin": "🎃", "sun|sunny": "☀️", "moon": "🌙", "rainbow": "🌈",
    "cloud": "☁️", "rain|umbrella": "☔", "lightning|lightning bolt|zap": "⚡", "snowflake|snow": "❄️", "snowman": "⛄", "wave of water|ocean": "🌊", "earth|globe|world": "🌍", "beach": "🏖️", "mountain": "⛰️", "house|home": "🏠",
    "car": "🚗", "bus": "🚌", "train": "🚆", "bike|bicycle": "🚲", "plane|airplane": "✈️", "soccer|football": "⚽", "basketball": "🏀", "tennis": "🎾", "running|runner": "🏃", "dancing|dancer": "💃", "baby": "👶"}.items() for n in names.split("|")}
SIGNS = {n: s for names, s in {
    "check mark|checkmark|tick": "✓", "cross mark": "✗", "bullet|bullet point": "•", "degree|degrees": "°", "copyright": "©", "trademark": "™", "registered|registered trademark": "®", "euro": "€", "pound sterling|british pound": "£",
    "yen": "¥", "cent": "¢", "dollar": "$", "bitcoin": "₿", "em dash|long dash": "—", "en dash": "–", "ellipsis": "…", "right arrow|arrow": "→", "left arrow": "←", "up arrow": "↑", "down arrow": "↓", "plus minus|plus or minus": "±",
    "multiplication|times": "×", "division|divided by": "÷", "not equal|not equals|not equal to": "≠", "approximately|about equal": "≈", "less than or equal|less than or equal to": "≤", "greater than or equal|greater than or equal to": "≥",
    "infinity": "∞", "pi": "π", "square root": "√", "squared": "²", "cubed": "³", "one half": "½", "section": "§", "paragraph": "¶", "at": "@", "hashtag|hash|pound": "#", "ampersand|and": "&", "percent": "%", "asterisk": "*",
    "underscore": "_", "backslash": "\\", "tilde": "~", "pipe|vertical bar": "|"}.items() for n in names.split("|")}
# These say what they are without "sign" or "symbol" after them.
CLEAR = {"check mark", "checkmark", "bullet point", "em dash", "en dash", "right arrow", "left arrow", "up arrow", "down arrow", "ellipsis", "ampersand", "asterisk", "backslash", "tilde"}
COUNT = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "": 1, "the": 1}
_PUT = r"(?:type|insert|add|put|write|enter)(?: in)?"
ONE = re.compile(rf"{_PUT} (?:(?P<n>{'|'.join(c for c in COUNT if c)}|\d\d?) )?(?P<w>[\w' ]+?)(?: (?P<k>emoji|sign|symbol|character)s?)?(?: here)?", re.I)
WHEN = re.compile(rf"{_PUT} (?:(?P<date>(?:today's|todays|the|the current) date)|(?P<time>(?:the current|the) time(?: now)?)|(?P<both>(?:the|today's|the current) date and (?:the )?time))(?: here)?", re.I)
INLINE = re.compile(r"(?P<w>(?:(?!emoji)[\w']+[ -]){1,5})emoji\b(?P<end>[.!?,]?)", re.I)


def emoji(name: str) -> str | None:
    """By our own names for them, and else by the one that Unicode gives."""
    name = re.sub(r"[\s-]+", " ", name.lower()).strip()
    for form in (name, name.removesuffix(" face"), name.removesuffix("s")):
        if form in EMOJI:
            return EMOJI[form]
    try:
        sign = unicodedata.lookup(name)
    except KeyError:
        return None
    return sign if ord(sign) >= 0x1F300 else None


def _today(which: str) -> str:
    from PySide6.QtCore import QDateTime, QLocale
    now, here = QDateTime.currentDateTime(), QLocale.system()
    here = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates) if here.language() == QLocale.Language.C else here
    american = here.territory() in (QLocale.Country.UnitedStates, QLocale.Country.Canada)
    day = here.toString(now.date(), "MMMM d, yyyy" if american else "d MMMM yyyy")
    clock = here.toString(now.time(), QLocale.FormatType.ShortFormat)
    return day if which == "date" else clock if which == "time" else f"{day}, {clock}"


def steps(text: str) -> list[dict] | None:
    """Typing the thing that is named. None if this names nothing that we know."""
    text = re.sub(r"\s+", " ", text.strip().rstrip(".!?").replace("’", "'"))
    if m := WHEN.fullmatch(text):
        return [{"do": "type", "text": _today(m.lastgroup)}]
    if not (m := ONE.fullmatch(text)):
        return None
    name, count, kind = m["w"].lower(), (m["n"] or "").lower(), (m["k"] or "").lower()
    times = COUNT.get(count) or int(count or 1)
    sign = emoji(name) if kind == "emoji" else SIGNS.get(name) if kind or name in CLEAR else None
    return [{"do": "type", "text": sign * times}] if sign and 0 < times <= 20 else None


def inline(text: str) -> str:
    """A dictated phrase with the emoji that it names. "I like the heart emoji" talks about one, so it stays as it is."""
    def put(m):
        words = m["w"].strip().split(" ")
        for n in range(len(words)):  # the longest name first
            if n and words[n - 1].lower() in ("the", "a", "an", "this", "that", "which", "my", "your", "no", "of"):
                continue
            if words[n].lower() in COUNT and words[n] and len(words) > n + 1 and words[n].lower() != "one":
                continue
            if sign := emoji(" ".join(words[n:])):
                before = " ".join(words[:n])
                return f"{before.rstrip()} {sign}".lstrip() + (m["end"] if m["end"] in "!?" else "")
        return m[0]
    return INLINE.sub(put, text)
