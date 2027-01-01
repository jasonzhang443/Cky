"""Websites by name, without Claude: "Open YouTube", "Search Amazon for headphones", "Directions to the airport".

They open in the person's own browser. An installed app with the same name comes first.
"""
import re
from urllib.parse import quote, quote_plus, unquote_plus

# name: its page, and where its search goes
_S = {
    "google": ("https://www.google.com", "https://www.google.com/search?q="),
    "youtube|you tube": ("https://www.youtube.com", "https://www.youtube.com/results?search_query="),
    "gmail|g mail|google mail": ("https://mail.google.com", "https://mail.google.com/mail/u/0/#search/"),
    "google maps|google map|maps": ("https://www.google.com/maps", "https://www.google.com/maps/search/?api=1&query="),
    "google images": ("https://images.google.com", "https://www.google.com/search?udm=2&q="),
    "google news": ("https://news.google.com", "https://news.google.com/search?q="),
    "google drive": ("https://drive.google.com", "https://drive.google.com/drive/search?q="),
    "google docs": ("https://docs.google.com/document", None), "google sheets": ("https://docs.google.com/spreadsheets", None),
    "google slides": ("https://docs.google.com/presentation", None), "google calendar": ("https://calendar.google.com", None),
    "google photos": ("https://photos.google.com", None), "google translate": ("https://translate.google.com", None),
    "google meet": ("https://meet.google.com", None),
    "amazon": ("https://www.amazon.com", "https://www.amazon.com/s?k="), "ebay|e bay": ("https://www.ebay.com", "https://www.ebay.com/sch/i.html?_nkw="),
    "etsy": ("https://www.etsy.com", "https://www.etsy.com/search?q="), "walmart": ("https://www.walmart.com", "https://www.walmart.com/search?q="),
    "target": ("https://www.target.com", "https://www.target.com/s?searchTerm="),
    "best buy": ("https://www.bestbuy.com", "https://www.bestbuy.com/site/searchpage.jsp?st="),
    "ikea": ("https://www.ikea.com", None), "airbnb": ("https://www.airbnb.com", None), "booking com|booking": ("https://www.booking.com", None),
    "wikipedia": ("https://www.wikipedia.org", "https://en.wikipedia.org/w/index.php?search="),
    "reddit": ("https://www.reddit.com", "https://www.reddit.com/search/?q="), "github|git hub": ("https://github.com", "https://github.com/search?q="),
    "stack overflow": ("https://stackoverflow.com", "https://stackoverflow.com/search?q="),
    "twitter|x com": ("https://x.com", "https://x.com/search?q="), "facebook": ("https://www.facebook.com", "https://www.facebook.com/search/top?q="),
    "instagram": ("https://www.instagram.com", None), "tiktok|tik tok": ("https://www.tiktok.com", "https://www.tiktok.com/search?q="),
    "linkedin|linked in": ("https://www.linkedin.com", "https://www.linkedin.com/search/results/all/?keywords="),
    "pinterest": ("https://www.pinterest.com", "https://www.pinterest.com/search/pins/?q="), "twitch": ("https://www.twitch.tv", "https://www.twitch.tv/search?term="),
    "whatsapp|whatsapp web": ("https://web.whatsapp.com", None), "messenger": ("https://www.messenger.com", None), "discord": ("https://discord.com/app", None),
    "netflix": ("https://www.netflix.com", "https://www.netflix.com/search?q="), "disney plus": ("https://www.disneyplus.com", None),
    "hulu": ("https://www.hulu.com", None), "prime video": ("https://www.primevideo.com", None),
    "spotify": ("https://open.spotify.com", "https://open.spotify.com/search/"), "soundcloud": ("https://soundcloud.com", "https://soundcloud.com/search?q="),
    "imdb": ("https://www.imdb.com", "https://www.imdb.com/find/?q="), "claude": ("https://claude.ai", None), "chatgpt|chat gpt": ("https://chatgpt.com", None),
    "notion": ("https://www.notion.so", None), "figma": ("https://www.figma.com", None), "canva": ("https://www.canva.com", None),
    "outlook": ("https://outlook.live.com", None), "icloud": ("https://www.icloud.com", None), "paypal": ("https://www.paypal.com", None),
    "duckduckgo|duck duck go": ("https://duckduckgo.com", "https://duckduckgo.com/?q="), "bing": ("https://www.bing.com", "https://www.bing.com/search?q=")}
SITES = {name: site for names, site in _S.items() for name in names.split("|")}
NEW = {"doc": "https://docs.new", "document": "https://docs.new", "sheet": "https://sheets.new", "spreadsheet": "https://sheets.new", "slides": "https://slides.new",
       "slide deck": "https://slides.new", "presentation": "https://slides.new", "form": "https://forms.new"}
_ANY = "|".join(sorted((re.escape(s) for s in SITES), key=len, reverse=True))
OPEN = re.compile(rf"(?:open|go to|visit|take me to|bring up|launch|start|show me)(?: up)? (?P<s>{_ANY})(?: (?:web ?site|page|in (?:my|the|a) browser|online|dot com))?", re.I)
SEARCH = (re.compile(rf"(?:search|look) (?:on |in |through )?(?P<s>{_ANY}) for (?P<w>.+)", re.I),
          re.compile(rf"(?:search for|search|look up|look for|find|play) (?P<w>.+) (?:on (?P<s>{_ANY})|in (?P<s2>wikipedia|google drive|google maps))", re.I))
GO_ON = re.compile(r"(?:search|look) (?:for|up) (?P<w>.+)|search (?P<w2>.+)", re.I)  # after "open YouTube and ..."
CREATE = re.compile(rf"(?:open|create|make|start)?(?: me)?(?: a)? ?new google (?P<k>{'|'.join(NEW)})", re.I)
WAY = re.compile(r"(?:(?:get|show|give|find|open)(?: me)? )?(?:the )?(?:(?P<by>walking|driving|cycling|bike|biking|transit|bus|train) )?directions (?:from (?P<a>.+?) )?to (?P<b>.+?)"
                 r"(?: from (?P<a2>.+?))?(?: by (?P<by2>car|bike|bus|train|transit|foot)| on foot)?", re.I)
MAP = re.compile(r"(?:show|find|open|where is|where's)(?: me)? (?P<w>.+?) on (?:the|a) map|(?:find|show|search for|look for)(?: me)? (?P<w2>.+? (?:near me|nearby|near here|around here))", re.I)
BY = {"walking": "walking", "foot": "walking", "driving": "driving", "car": "driving", "cycling": "bicycling", "bike": "bicycling", "biking": "bicycling",
      "transit": "transit", "bus": "transit", "train": "transit"}
# Words that point at something Cky has seen or heard, which only Claude can make out.
POINTS = re.compile(r"\b(?:this|that|these|those|it|its|them|they|he|she|his|her|him|their|my|our|your|the (?:one|same|first|second|last|next|selected)|here|the (?:video|song|page|post|link|item|article|product|word|name)$)\b(?! around)", re.I)


def _search(where: str, words: str) -> list[dict]:
    """In a query, + is a space. In the path of an address it would be a plus."""
    return _open(where + (quote(unquote_plus(words), safe="") if where.endswith("/") else words))


WEATHER = re.compile(r"(?:what(?:'s|’s| is| will)|how(?:'s|’s| is)|show me) (?:the )?weather(?: (?:like|be|be like|going to be|going to be like|forecast))*(?: (?:in|at|for) (?!the (?:text|article|picture))(?P<where>[\w .'-]+?))??"
                     r"(?: (?:on )?(?P<when>today|tonight|tomorrow|this weekend|this week|next week))?", re.I)


def _open(url: str) -> list[dict]:
    return [{"do": "open", "target": url}]


def _asked(words: str | None) -> str | None:
    """What is looked for, ready for an address. None if it is not plain words."""
    words = (words or "").strip(" .!?,\"“”")
    return quote_plus(words) if words and not POINTS.search(re.sub(r"\b(?:near|around) here$", "", words, flags=re.I)) else None


def steps(text: str, find_app=lambda name: None) -> list[dict] | None:
    """Opens a website, searches in it, or shows a place on the map. None if this is about something else."""
    text = re.sub(r"\s+", " ", text.strip().rstrip(".!?").strip())
    if m := OPEN.fullmatch(text):
        return _open(SITES[m["s"].lower()][0])
    if m := WEATHER.fullmatch(text):
        return _search("https://www.google.com/search?q=", quote_plus(" ".join(filter(None, ("weather", m["where"], m["when"])))))
    if m := CREATE.fullmatch(text):
        return _open(NEW[m["k"].lower()])
    if m := WAY.fullmatch(text):
        start, end = m["a"] or m["a2"], _asked(m["b"])
        if start and start.lower() in ("here", "my location", "where i am"):
            start = None  # that is where a map begins anyway
        if not end or start and not _asked(start):
            return None
        by = BY.get((m["by"] or m["by2"] or "").lower()) or ("walking" if text.lower().endswith(" on foot") else None)
        return _open("https://www.google.com/maps/dir/?api=1" + (f"&origin={_asked(start)}" if start else "") + f"&destination={end}" + (f"&travelmode={by}" if by else ""))
    if m := MAP.fullmatch(text):
        words = _asked(m["w"] or m["w2"])
        return words and _open(SITES["google maps"][1] + words)
    for pattern in SEARCH:
        if m := pattern.fullmatch(text):
            name = (m["s"] or m.groupdict().get("s2")).lower()
            if pattern is SEARCH[1] and SITES[name] == SITES["google mail"]:
                return None  # "find the bill on Gmail" is about one mail, not about words to look for
            if name in ("spotify", "netflix") and find_app(name):
                return None  # it plays there, not in the browser
            where, words = SITES[name][1], _asked(m["w"])
            return _search(where, words) if where and words else None
    return None


def go_on(before: dict, text: str) -> list[dict] | None:
    """ "Open YouTube and search for lofi beats": the search, in place of the page that would open first."""
    where = next((search for home, search in SITES.values() if before == {"do": "open", "target": home}), None)
    m = GO_ON.fullmatch(text.strip().rstrip(".!?"))
    words = m and _asked(m["w"] or m["w2"])
    return _search(where, words) if where and words else None
