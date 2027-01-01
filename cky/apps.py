"""Finds installed apps by spoken name and opens apps or web addresses."""
import difflib
import json
import re
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ALIASES = {"chrome": "google chrome", "edge": "microsoft edge", "vs code": "visual studio code",
           "explorer": "file explorer", "files": "file explorer", "word": "microsoft word", "task manager": "activity monitor"}


def keep_consoles_hidden() -> None:
    """A Windows program without a console makes a black window appear for every console program it starts, which
    Claude Code is. The SDK that starts it has no setting for that, so this changes it for the whole app."""
    if sys.platform != "win32":
        return
    start = subprocess.Popen.__init__

    def quietly(self, *args, creationflags=0, **more):
        if not creationflags & (subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED_PROCESS):
            creationflags |= NO_WINDOW
        start(self, *args, creationflags=creationflags, **more)

    subprocess.Popen.__init__ = quietly


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", name.lower()).strip()


def pick_window(windows: list[tuple], wanted: str) -> int | None:
    """The window meant by an app name or words from its title. Windows end their titles with the app's name."""
    names = {_key(wanted), ALIASES.get(_key(wanted), _key(wanted))} - {""}
    tests = (lambda title, program: _key(re.split(r" [-\u2013\u2014|] ", title)[-1]) in names or _key(program) in names,
             lambda title, program: any(f" {n} " in f" {_key(title)} " for n in names))
    for test in tests:
        for title, program, window in windows:
            if test(title, program):
                return window
    return None


def windows_of(windows: list[tuple], wanted: str) -> list[int]:
    """All windows of an app, by its own name only: a page that mentions the name in its title is not one of them."""
    names = {_key(wanted), ALIASES.get(_key(wanted), _key(wanted))} - {""}
    return [window for title, program, window in windows if title != "Program Manager"  # the desktop itself
            and (_key(program) in names or _key(re.split(r" [-\u2013\u2014|] ", title)[-1]) in names)]


class Apps:
    def __init__(self, known: dict[str, str] | None = None):
        self.known = {_key(k): v for k, v in (known or {}).items()}
        if known is None and sys.platform == "win32":
            threading.Thread(target=self._index, daemon=True).start()
        elif known is None and sys.platform == "darwin":
            places = [Path("/Applications"), Path("/System/Applications"), Path.home() / "Applications"]
            found = [a for p in places for pattern in ("*.app", "*/*.app") for a in p.glob(pattern)]
            found.append(Path("/System/Library/CoreServices/Finder.app"))
            self.known = {_key(a.stem): str(a) for a in found}

    def _index(self):
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
            capture_output=True, encoding="utf-8", creationflags=NO_WINDOW).stdout
        try:
            rows = json.loads(out)
        except ValueError:
            return  # The model can still open apps through the Start menu.
        rows = [rows] if isinstance(rows, dict) else rows
        self.known = {_key(r["Name"]): r["AppID"] for r in rows if r.get("Name") and r.get("AppID")}

    def find(self, spoken: str) -> str | None:
        name = re.sub(r"^(the|my) | app$", "", _key(spoken))
        for candidate in (name, ALIASES.get(name, name)):
            if candidate in self.known:
                return self.known[candidate]
        close = difflib.get_close_matches(name, self.known, n=1, cutoff=0.87)
        return self.known[close[0]] if close else None

    def open(self, target: str) -> None:
        if re.match(r"https?://\S+$", target):
            webbrowser.open(target)
            return
        app = self.find(target)
        if app is None:
            raise ValueError(f"no installed app is called {target!r}; look for it on screen or in the Start menu")
        self.launch(app)

    def switch(self, target: str) -> None:
        """Go to an open window. Opens the app when it has none."""
        if sys.platform == "win32":  # on a Mac, opening an app that runs already switches to it
            from .windows_apps import bring_to_front, open_windows
            window = pick_window(open_windows(), target)
            if window is not None:
                if not bring_to_front(window):
                    raise ValueError(f"Windows did not let {target!r} come to the front; click it in the taskbar")
                return
        self.open(target)

    def active(self, app: int | None = None) -> tuple[str, str]:
        """Title and app of the window that gets the keys. It isn't always the first in the list: some windows stay on top of the others.
        app: what our own pointer works in, which is a window on Windows and a program on a Mac."""
        if not app and sys.platform == "win32":
            from .windows_apps import _shared
            app = _shared().GetForegroundWindow()
        elif not app and sys.platform == "darwin":
            from AppKit import NSWorkspace
            front = NSWorkspace.sharedWorkspace().frontmostApplication()
            app = front is not None and int(front.processIdentifier())
        return next(iter(self.windows(app or -1)), ("", ""))

    def windows(self, only: int | None = None) -> list[tuple[str, str]]:
        """Title and app of each open window, front one first. only: just this window on Windows, or just those of this program on a Mac."""
        if sys.platform == "win32":
            from .windows_apps import open_windows
            # Windows ends a title with the name of the app. The name of the program itself is often a riddle, such as "applicationframehost".
            out, called = [], {"windowsterminal": "Windows Terminal", "explorer": "File Explorer", "systempropertiesperformance": "System Properties", **{k.replace(" ", ""): k.title() for k in self.known}}
            for title, program, window in open_windows():
                if only not in (None, window):
                    continue
                if re.match(r"[a-z]:\\", title, re.I):
                    title = title.rstrip("\\").rpartition("\\")[2] or title  # the last part of a path says enough
                *rest, app = re.split(r" [-\u2013\u2014|] ", title)
                if title != "Program Manager":  # the desktop itself
                    out.append((title[:len(title) - len(app) - 3], app) if rest else (title, title if program.lower() == "applicationframehost" else called.get(_key(program).replace(" ", ""), program.capitalize())))
            return out
        if sys.platform == "darwin":
            import os

            import Quartz as Q
            found = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID) or []
            return [(str(w.get("kCGWindowName") or ""), str(w.get("kCGWindowOwnerName") or "")) for w in found
                    if w["kCGWindowLayer"] == 0 and w["kCGWindowOwnerPID"] != os.getpid() and w.get("kCGWindowOwnerName")
                    and only in (None, w["kCGWindowOwnerPID"])]
        raise ValueError("this works on Windows and on a Mac only")

    def _running(self, target: str):
        """The app with this name, if it runs now, on a Mac."""
        import os

        from AppKit import NSWorkspace
        path = self.find(target)
        return next((a for a in NSWorkspace.sharedWorkspace().runningApplications()
                     if path and a.bundleURL() is not None and os.path.realpath(a.bundleURL().path()) == os.path.realpath(path)), None)

    def close(self, target: str, wait=time.sleep) -> str:
        """Asks an app to close, as its own menu would, so it can still ask about unsaved work. Gives what to tell."""
        if sys.platform == "win32":
            from .windows_apps import ask_to_close, open_windows
            mine = windows_of(open_windows(), target)
            for window in mine:
                ask_to_close(window)

            def open_still():
                return bool(windows_of(open_windows(), target))
        elif sys.platform == "darwin":
            mine = self._running(target)
            if mine is not None and not mine.terminate():
                raise ValueError(f"{target} can't be closed that way")

            def open_still():
                return not mine.isTerminated()
        else:
            raise ValueError("apps can only be closed on Windows and on a Mac")
        if not mine:
            return f"{target} isn't open."
        for _ in range(30):
            if not open_still():
                return f"{target} is closed."
            wait(0.1)
        return f"I asked {target} to close, but it is still open. It may be asking you something."

    def hide(self, target: str) -> str:
        if sys.platform == "win32":
            from .windows_apps import minimize, open_windows
            mine = windows_of(open_windows(), target)
            for window in mine:
                minimize(window)
        elif sys.platform == "darwin":
            mine = self._running(target)
            if mine is not None:
                mine.hide()
        else:
            raise ValueError("apps can only be hidden on Windows and on a Mac")
        return f"{target} is out of the way." if mine else f"{target} isn't open."

    @staticmethod
    def launch(app_id: str) -> None:
        if sys.platform == "win32":
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", app_id])
        else:
            subprocess.Popen([app_id])
