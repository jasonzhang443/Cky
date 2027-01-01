"""The person's own folders and their newest download, without Claude: "Open my downloads", "Open the documents folder",
"Open my last download", "Show me my last download". It also finds files by name: "Find the file called budget".

Something that could start a program or install one is only shown in its folder, never opened from here.
"""
import os
import re
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

ORDER = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}

NAMES = {"download": "Downloads", "document": "Documents", "desktop": "Desktop", "picture": "Pictures", "photo": "Pictures", "music": "Music", "video": "Movies",
         "movie": "Movies", "home": "Home"}
_N = "|".join(NAMES)
_OPEN = r"(?:open|show|go to|bring up|take me to|show me)(?: up)?"
FOLDER = re.compile(rf"{_OPEN} (?:(?P<my>my |the )?(?P<a>{_N})s? (?:folder|directory)|my (?P<b>downloads?|documents?)|(?P<c>downloads|documents))", re.I)
TRASH = re.compile(rf"{_OPEN} (?:my |the )?(?:trash|recycle bin|bin|trash can)(?: folder)?", re.I)
_NEW = r"(?:last|latest|newest|most recent)"
NEWEST = re.compile(rf"(?P<how>open|show me|show|find|where is|where's)(?: up)? (?:(?:my|the) {_NEW} download(?:ed file)?|(?:my|the) {_NEW} (?:file|thing) (?:that )?i(?:'ve| have)? downloaded"
                    r"|(?:what|the file|the thing) i just downloaded|the file i downloaded last)", re.I)
SCREENSHOT = re.compile(rf"(?P<how>open|show me|show|find|where is|where's)(?: up)? (?:my|the) (?:{_NEW} screenshot|screenshot i just took)", re.I)
HALF = {".crdownload", ".part", ".partial", ".download", ".tmp", ".opdownload"}  # still on its way
# Only these are opened. All else, such as programs, installers, scripts and archives, is shown in its folder.
SAFE = {".pdf", ".txt", ".md", ".rtf", ".csv", ".doc", ".docx", ".odt", ".pages", ".xls", ".xlsx", ".ods", ".numbers", ".ppt", ".pptx", ".odp", ".key", ".epub",
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".bmp", ".tif", ".tiff", ".mp3", ".m4a", ".wav", ".flac", ".ogg", ".mp4", ".mov", ".m4v", ".mkv", ".webm",
        ".avi", ".ics", ".vcf", ".srt"}

KINDS = {"pdf": {".pdf"}, "spreadsheet": {".xls", ".xlsx", ".ods", ".numbers", ".csv"}, "presentation": {".ppt", ".pptx", ".odp", ".key"},
         "document": {".pdf", ".txt", ".md", ".rtf", ".doc", ".docx", ".odt", ".pages"}, "picture": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".bmp", ".tif", ".tiff"},
         "video": {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}, "file": None, "folder": None}
KINDS |= {"doc": KINDS["document"], "photo": KINDS["picture"], "image": KINDS["picture"], "slides": KINDS["presentation"]}
CALLED = re.compile(rf"(?P<how>open|show me|show|find|look for|search for|where is|where's)(?: up)? (?:the |my |a )?(?P<k>{'|'.join(KINDS)}) "
                    r"(?:called|named|with the name|that is called|that's called) [\"“]?(?P<w>.+?)[\"”]?", re.I)
PICK = re.compile(rf"(?:(?P<how>open|show me|show) )?(?:the )?(?P<n>{'|'.join(ORDER)})(?: one| file)?", re.I)
PICK_S, LOOK_S, MOST = 60, 3.0, 5
SKIP = {"node_modules", "__pycache__", "library", "appdata", "site-packages"}
_found: list[Path] = []  # what was listed last, for "the second one"
_found_at = -999.0


def steps(text: str) -> list[dict] | None:
    text = re.sub(r"\s+", " ", text.strip().rstrip(".!?").replace("’", "'"))
    if m := CALLED.fullmatch(text):
        words = re.sub(r"\b(?:dot|point) (?=\w{2,4}$)", ".", m["w"], flags=re.I)
        return [{"do": "folder", "find": words, "kind": m["k"].lower(), "open": m["how"].lower() == "open"}] if _words(words) else None
    if _found and time.monotonic() - _found_at < PICK_S and (m := PICK.fullmatch(text)):
        n = ORDER[m["n"].lower()]
        if n <= len(_found):
            return [{"do": "folder", "file": str(_found[n - 1]), "open": not (m["how"] or "").lower().startswith("show")}]
    if m := FOLDER.fullmatch(text):
        return [{"do": "folder", "name": NAMES[(m["a"] or m["b"] or m["c"]).lower().removesuffix("s")]}]
    if m := SCREENSHOT.fullmatch(text):
        return [{"do": "folder", "name": "Screenshots", "newest": "open" if m["how"].lower() == "open" else "show"}]
    if TRASH.fullmatch(text):
        return [{"do": "folder", "name": "Trash"}]
    if m := NEWEST.fullmatch(text):
        return [{"do": "folder", "name": "Downloads", "newest": "open" if m["how"].lower() == "open" else "show"}]
    return None


def where(name: str) -> Path:
    """Asked from the system, because people move these, for instance into OneDrive."""
    from PySide6.QtCore import QStandardPaths
    places = QStandardPaths.StandardLocation
    kind = {"Downloads": places.DownloadLocation, "Documents": places.DocumentsLocation, "Desktop": places.DesktopLocation, "Pictures": places.PicturesLocation,
            "Music": places.MusicLocation, "Movies": places.MoviesLocation, "Home": places.HomeLocation}[name]
    return Path(QStandardPaths.writableLocation(kind))


def newest_screenshot() -> Path | None:
    """Windows has a folder for them. A Mac puts them on the desktop, unless it was told otherwise, under a name in its own language."""
    if sys.platform == "win32":
        folder = where("Pictures") / "Screenshots"
        return newest(folder) if folder.is_dir() else None
    folder, named = where("Desktop"), re.compile(r"(?:screen ?shot|bildschirmfoto|capture d.écran|captura de pantalla|schermata|schermafbeelding|screenshot)\b.*\.(?:png|jpe?g|heic)", re.I)
    if sys.platform == "darwin":
        told = subprocess.run(["defaults", "read", "com.apple.screencapture", "location"], capture_output=True, text=True, timeout=5).stdout.strip()
        folder = Path(told).expanduser() if told and Path(told).expanduser().is_dir() else folder
    with os.scandir(folder) as found:
        mine = [Path(one.path) for one in found if named.fullmatch(one.name)]
    return max(mine, key=lambda f: f.stat().st_mtime, default=None)


def newest(folder: Path) -> Path | None:
    """What came into this folder last. A file can carry an older date of its own, so the later of its two dates counts."""
    best = None
    with os.scandir(folder) as found:
        for one in found:
            if one.name.startswith((".", "~$")) or one.name.lower() in ("desktop.ini", "thumbs.db") or Path(one.name).suffix.lower() in HALF:
                continue
            try:
                at = one.stat()
            except OSError:
                continue  # gone in the meantime
            when = max(at.st_mtime, getattr(at, "st_birthtime", at.st_ctime))
            if best is None or when > best[0]:
                best = when, Path(one.path)
    return best and best[1]


def _words(name: str) -> list[str]:
    return re.findall(r"[^\W_]+", name.lower())


def find(name: str, kind: str, places: list[Path], check=lambda: None) -> tuple[list[Path], bool]:
    """Files or folders with all these words in their names, the best first, and whether all of it was looked at."""
    wanted, ends = _words(name), KINDS[kind]
    found, todo, seen, until, whole = [], deque((p, 0) for p in places), set(), time.monotonic() + LOOK_S, True
    while todo:
        folder, deep = todo.popleft()  # what lies at the top comes first
        check()
        if time.monotonic() > until:
            whole = False
            break
        try:
            real = os.path.realpath(folder)
            if real in seen:
                continue  # the desktop can lie in the documents folder
            seen.add(real)
            with os.scandir(folder) as inside:
                for one in inside:
                    if one.name.startswith((".", "~$")):
                        continue
                    is_folder, path = one.is_dir(follow_symlinks=False), Path(one.path)
                    whole_app = path.suffix.lower() in (".app", ".photoslibrary")
                    if is_folder and not whole_app and deep < 6 and one.name.lower() not in SKIP:
                        todo.append((path, deep + 1))
                    if is_folder != (kind == "folder") or ends and path.suffix.lower() not in ends or not is_folder and path.suffix.lower() in HALF:
                        continue
                    has = _words(one.name)
                    if all(any(h.startswith(w) for h in has) for w in wanted):
                        try:
                            when = one.stat().st_mtime
                        except OSError:
                            continue  # a link that leads nowhere
                        found.append((_words(path.stem) != wanted and has != wanted, -when, path))
        except PermissionError:
            whole = False
        except OSError:
            continue  # gone in the meantime, or on a drive that isn't there
    return [path for *_, path in sorted(found)], whole


def _open(path: str):
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


def _show(path: Path):
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{path}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        _open(str(path.parent))


def _bring(file: Path, wants_open: bool) -> str:
    # On a Mac, a folder with an ending can be a program or an installer, such as Tool.app or Setup.pkg.
    if wants_open and (file.is_dir() and not re.search(r"\.[A-Za-z]\w*$", file.name) or file.suffix.lower() in SAFE and file.is_file()):
        _open(str(file))
        return f"Opened {file.name}."
    if not file.exists():
        return f"{file.name} is no longer there."
    _show(file)
    return f"Here is {file.name}." + (" I only show it, because I don't open that kind of file by myself." if wants_open else "")


def _look(step: dict, check) -> str:
    global _found, _found_at
    places = [where(name) for name in ("Desktop", "Documents", "Downloads", "Pictures", "Movies", "Music")]
    found, whole = find(step["find"], step["kind"], places, check)
    if not found:
        return (f"I found no {step['kind']} called “{step['find']}” on your desktop or in your documents, downloads, pictures, videos or music."
                + ("" if whole else " I couldn't look everywhere."))
    if len(found) == 1:
        _found = []
        return _bring(found[0], step["open"])
    _found, _found_at = found[:MOST], time.monotonic()
    return (f"I found {len(found)}{'' if whole else ' or more'}: " + "; ".join(f"{n}. {f.name} in {f.parent.name}" for n, f in enumerate(_found, 1))
            + ". Say “the first one” to open it.")


def carry_out(step: dict, check=lambda: None) -> str:
    """Does it, and gives what to tell. check() stops it if the person said stop."""
    if "find" in step:
        return _look(step, check)
    if "file" in step:
        return _bring(Path(step["file"]), step["open"])
    name = step["name"]
    if name == "Trash":
        _open("shell:RecycleBinFolder" if sys.platform == "win32" else str(Path.home() / (".Trash" if sys.platform == "darwin" else ".local/share/Trash/files")))
        return "Here is the Recycle Bin." if sys.platform == "win32" else "Here is the Trash."
    if name == "Screenshots":
        try:
            file = newest_screenshot()
        except PermissionError as e:
            raise ValueError("I may not look where the screenshots are. Allow it in System Settings, under Privacy & Security, Files and Folders") from e
        return _bring(file, step["newest"] == "open") if file else "I found no screenshot."
    folder = where(name)
    if not folder.is_dir():
        raise ValueError(f"there is no {name} folder")
    if "newest" not in step:
        _open(str(folder))
        return f"Here is your {name} folder."
    try:
        file = newest(folder)
    except PermissionError as e:
        raise ValueError("I may not look into the Downloads folder. Allow it in System Settings, under Privacy & Security, Files and Folders") from e
    if file is None:
        return "Your Downloads folder is empty."
    if step["newest"] == "open" and file.suffix.lower() in SAFE and file.is_file():
        _open(str(file))
        return f"Opened {file.name}."
    _show(file)
    return f"{file.name} is the newest. " + ("I only show it, because I don't open that kind of file by myself." if step["newest"] == "open" else "Here it is.")
