"""Settings and timing log, kept in the usual per-user folder for app data."""
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from . import NAME


def data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("APPDATA") or Path.home() / ".config"
    path = Path(base) / NAME
    for old in (Path(base) / "Claudive", Path(base) / "Updraft"):  # the app's earlier names
        if old.is_dir() and not path.exists():
            try:
                old.rename(path)
            except OSError:
                pass  # still in use by a running copy
    path.mkdir(parents=True, exist_ok=True)
    return path


def host_app() -> str:
    """The name that macOS lists this program under when it asks for permissions."""
    return NAME if getattr(sys, "packaged", False) else "Terminal"


def macos_version() -> tuple:
    """Such as (27, 3), or nothing if it is not known. Python itself can be told an older number."""
    if sys.platform != "darwin":
        return ()
    try:
        said = subprocess.run(["/usr/bin/sw_vers", "-productVersion"], capture_output=True, text=True, timeout=5).stdout
        return tuple(int(n) for n in said.strip().split("."))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return ()


KEYS = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "cmd": "Win"}
if sys.platform == "darwin":
    KEYS = {"ctrl": "Control", "alt": "Option", "shift": "Shift", "cmd": "Command"}


def key_names(hotkey: str) -> str:
    """The keys as they are written on a keyboard: Ctrl + Alt + Space."""
    return " + ".join(KEYS.get(k, k.capitalize()) for k in hotkey.replace("<", "").replace(">", "").split("+"))


def key_problem(hotkey: str) -> str:
    """Empty if these keys can start and stop the app. They must never be keys that turn up in ordinary typing, or that
    the app presses itself, such as Ctrl + C."""
    *holds, last = hotkey.split("+")
    if (len(set(holds)) != len(holds) or any(h.strip("<>") not in KEYS or h[:1] != "<" for h in holds)
            or not re.fullmatch(r"[a-z0-9]|<space>|<f([1-9]|1[0-2])>", last)):
        return "Hold Ctrl, Alt or the like, and press a letter, a number, Space or F1 to F12.".replace("Ctrl, Alt", f"{KEYS['ctrl']}, {KEYS['alt']}")
    strong = [h for h in holds if h != "<shift>"]
    if last.startswith("<f") or len(strong) > 1 or strong and ("<shift>" in holds or last == "<space>"):
        return ""
    return "Those keys are used while typing. Hold one more key with them."


@dataclass
class Settings:
    model: str = "claude-sonnet-5-6"
    effort: str = "low"              # low is quickest; medium or high for harder tasks
    hotkey: str = "<ctrl>+<alt>+<space>"
    speech_model: str = "base.en"    # tiny.en is quicker, small.en is more accurate
    language: str = "en"             # what the person speaks. Other than en, speech_model is used without its .en
    microphone: str = ""             # its name. Empty, or not plugged in: the one the computer uses
    listen_at_start: bool = False
    pause_ms: int = 350              # silence that ends a phrase
    mic_off_minutes: int = 5         # turn the microphone off after this long unused
    watch_fps: int = 30              # how often the live watcher looks at the screen
    pictures: bool = True            # let Claude see pictures from the live view while it works; False sends text only
    pictures_agreed: bool = False    # the person was asked once, before the first picture went out
    own_pointer: bool = sys.platform in ("darwin", "win32")  # work with a separate pointer and leave the person's alone
    use_api_key: bool = False        # True lets a pay-per-use ANTHROPIC_API_KEY be used

    @classmethod
    def load(cls) -> "Settings":
        try:
            raw = json.loads((data_dir() / "settings.json").read_text("utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f.name: type(f.default) for f in fields(cls)}
        found = cls(**{k: v for k, v in raw.items() if k in known and type(v) is known[k]})
        if key_problem(found.hotkey):  # there must always be keys that stop it
            found.hotkey = cls.hotkey
        return found

    def save(self) -> None:
        (data_dir() / "settings.json").write_text(json.dumps(asdict(self), indent=2), "utf-8")


class Timings:
    """Appends how long each stage took. Never records what was said or shown."""

    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "timings.jsonl"

    def add(self, stage: str, started: float) -> float:
        ms = round((time.perf_counter() - started) * 1000, 1)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": round(time.time()), "stage": stage, "ms": ms}) + "\n")
        return ms
