"""The person's own folders and their newest download, without Claude: "Open my downloads", "Open the documents folder",
"Open my last download", "Show me my last download".

Something that could start a program or install one is only shown in its folder, never opened from here.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

NAMES = {"download": "Downloads", "document": "Documents", "desktop": "Desktop", "picture": "Pictures", "photo": "Pictures", "music": "Music", "video": "Movies",
         "movie": "Movies", "home": "Home"}
_N = "|".join(NAMES)
_OPEN = r"(?:open|show|go to|bring up|take me to|show me)(?: up)?"
FOLDER = re.compile(rf"{_OPEN} (?:(?P<my>my |the )?(?P<a>{_N})s? (?:folder|directory)|my (?P<b>downloads?|documents?)|(?P<c>downloads|documents))", re.I)
TRASH = re.compile(rf"{_OPEN} (?:my |the )?(?:trash|recycle bin|bin|trash can)(?: folder)?", re.I)
_NEW = r"(?:last|latest|newest|most recent)"
NEWEST = re.compile(rf"(?P<how>open|show me|show|find|where is|where's)(?: up)? (?:(?:my|the) {_NEW} download(?:ed file)?|(?:my|the) {_NEW} (?:file|thing) (?:that )?i(?:'ve| have)? downloaded"
                    r"|(?:what|the file|the thing) i just downloaded|the file i downloaded last)", re.I)
HALF = {".crdownload", ".part", ".partial", ".download", ".tmp", ".opdownload"}  # still on its way
# Only these are opened. All else, such as programs, installers, scripts and archives, is shown in its folder.
SAFE = {".pdf", ".txt", ".md", ".rtf", ".csv", ".doc", ".docx", ".odt", ".pages", ".xls", ".xlsx", ".ods", ".numbers", ".ppt", ".pptx", ".odp", ".key", ".epub",
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".bmp", ".tif", ".tiff", ".mp3", ".m4a", ".wav", ".flac", ".ogg", ".mp4", ".mov", ".m4v", ".mkv", ".webm",
        ".avi", ".ics", ".vcf", ".srt"}


def steps(text: str) -> list[dict] | None:
    text = re.sub(r"\s+", " ", text.strip().rstrip(".!?").replace("’", "'"))
    if m := FOLDER.fullmatch(text):
        return [{"do": "folder", "name": NAMES[(m["a"] or m["b"] or m["c"]).lower().removesuffix("s")]}]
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


def carry_out(step: dict) -> str:
    """Does it, and gives what to tell."""
    name = step["name"]
    if name == "Trash":
        _open("shell:RecycleBinFolder" if sys.platform == "win32" else str(Path.home() / (".Trash" if sys.platform == "darwin" else ".local/share/Trash/files")))
        return "Here is the Recycle Bin." if sys.platform == "win32" else "Here is the Trash."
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
