"""Settings and timing log, kept in the usual per-user folder for app data."""
import json
import os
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


@dataclass
class Settings:
    model: str = "claude-opus-5-6"
    effort: str = "low"              # low is quickest; medium or high for harder tasks
    hotkey: str = "<ctrl>+<alt>+<space>"
    speech_model: str = "base.en"    # tiny.en is quicker, small.en is more accurate
    pause_ms: int = 350              # silence that ends a phrase
    mic_off_minutes: int = 5         # turn the microphone off after this long unused
    watch_fps: int = 30              # how often the live watcher looks at the screen
    own_pointer: bool = sys.platform in ("darwin", "win32")  # work with a separate pointer and leave the person's alone
    use_api_key: bool = False        # True lets a pay-per-use ANTHROPIC_API_KEY be used

    @classmethod
    def load(cls) -> "Settings":
        try:
            raw = json.loads((data_dir() / "settings.json").read_text("utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f.name: type(f.default) for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known and type(v) is known[k]})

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
