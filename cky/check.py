"""Tests the app on this computer and writes a short report. Run: python -m cky.check

It opens its own practice window and only works inside that window. If another window lies over the place where it wants
to act, or has the keyboard, it stops and says so. Please leave the mouse alone while it runs. The report holds timings and pass/fail lines, and nothing from your screen.
Claude gets only the practice window, as that window draws itself, and never the screen.
"""
import base64
import contextlib
import json
import os
import platform
import queue
import statistics
import subprocess
import sys
import threading
import time

import cv2
import numpy as np

from . import NAME, __version__
from .config import Settings, data_dir, host_app


class Practice:
    def __init__(self, view: bool = False):
        self.p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "cky.practice", *(["--view"] if view else []), *(["--keys"] if os.environ.get("CI") and sys.platform == "darwin" else [])],
                                  stdout=subprocess.PIPE, encoding="utf-8")
        self.q, self.view = queue.Queue(), None
        threading.Thread(target=self._listen, daemon=True).start()
        self.place, self.pid = "", None
        self.expect("ready", timeout=20)

    def _listen(self):
        for line in self.p.stdout:
            event = line.strip().split("|")
            if event[0] == "view":
                x, y, image = int(event[1]), int(event[2]), np.frombuffer(base64.b64decode(event[3]), np.uint8)
                self.view = x, y, cv2.cvtColor(cv2.imdecode(image, cv2.IMREAD_COLOR), cv2.COLOR_BGR2BGRA)
            else:
                self.q.put(event)

    def picture(self, area: dict) -> np.ndarray:
        """An empty screen with only this window on it, from the window's own drawing of itself."""
        screen = np.full((area["height"], area["width"], 4), 128, np.uint8)
        if self.view:
            x, y, image = self.view
            x, y = x - area["left"], y - area["top"]
            part = image[max(0, -y):max(0, area["height"] - y), max(0, -x):max(0, area["width"] - x)]
            screen[max(0, y):, max(0, x):][:part.shape[0], :part.shape[1]] = part
        return screen

    def expect(self, kind, value=None, timeout=8) -> float:
        end = time.monotonic() + timeout
        while (left := end - time.monotonic()) > 0:
            try:
                e = self.q.get(timeout=left)
            except queue.Empty:
                break
            if e[0] == "ready":
                self.place, self.pid = e[1], int(e[2])
            if e[0] == kind and value in (None, e[1]):
                return float(e[2])
        raise AssertionError(f"never saw {kind} {value or ''}")

    def close(self):
        self.p.kill()
        self.p.wait()


def whose() -> tuple:
    """Two functions that give the process whose window is at a point, and the one that has the keyboard."""
    if sys.platform == "win32":
        from .windows_pointer import Pointer
        p = Pointer()

        def owner(window):
            return p._process(window) if window else None
        return lambda x, y: owner(p._under(x, y)[0]), lambda: owner(p.front())
    if sys.platform == "darwin":
        from .mac_pointer import Pointer
        p = Pointer()
        return lambda x, y: p._at(x, y)[0], p.front
    return None, None


class Fence:
    """Lets nothing be clicked, scrolled or typed unless the practice window is what gets it."""

    def __init__(self, hands, ours, at, front):
        self.hands, self.ours, self.at, self.front = hands, ours, at, front   # ours() gives the window's process
        self.refused, self.spent, self.acted = "", 0.0, 0.0  # seconds that these looks and the acts took
        self._place = None  # where an act is going on, or "keys"
        self._check, hands.check = hands.check, self.check
        for name in ("click", "drag", "scroll"):
            setattr(hands, name, self._at_place(getattr(hands, name), name))
            if hands.pointer:
                setattr(hands.pointer, name, self._last_look(getattr(hands.pointer, name)))
        for name in ("press", "type"):
            setattr(hands, name, self._with_keys(getattr(hands, name)))

    def look(self, place):
        began = time.perf_counter()
        try:
            self._look(place)
        finally:
            self.spent += time.perf_counter() - began

    def _look(self, place):
        if place == "keys":
            fine, what = self.front() == self.ours(), "Another window has the keyboard"
        else:
            fine, what = self.at(*place) == self.ours(), f"Another window covers the practice window at {place[0]:.0f},{place[1]:.0f}"
        if not fine:
            self.refused = f"{what}, so nothing was done there. Close or move it, then run this again"
            raise ValueError(self.refused)

    def check(self):
        self._check()
        if self._place:
            self.look(self._place)

    def _during(self, place, act, *args, **more):
        before, self._place = self._place, place
        try:
            return act(*args, **more)
        finally:
            self._place = before

    def _at_place(self, act, name):
        def fenced(*args, **more):
            if name == "scroll":
                direction, amount, *at = args
                at = at[0] if at else more.get("at")
                if not at:
                    at = self.hands.pointer.middle() if self.hands.pointer else tuple(self.hands.mouse.position)
                args, more = (direction, amount, at), {}
                if not at:
                    raise ValueError("there is no window to scroll in")
            else:
                at = args[:2]
            if name == "drag":
                self.look(args[2:4])
            self.look(at)
            return self._during(at, act, *args, **more)
        return fenced

    def _last_look(self, act):
        """The pointer takes a moment to get there, so once more just before it acts."""
        def fenced(x, y, *args, **more):
            self.look((x, y))
            began = time.perf_counter()
            try:
                return act(x, y, *args, **more)
            finally:
                self.acted += time.perf_counter() - began
        return fenced

    def _with_keys(self, act):
        def fenced(*args, **more):
            if self.hands.pointer:
                self.hands.pointer.focus()
            self.look("keys")
            return self._during("keys", act, *args, **more)
        return fenced


def spoken() -> str:
    """Tries the computer's own voice. Only on test machines, because it makes a sound."""
    from .speaker import Speaker
    speaker, trouble = Speaker(), []
    into_memory = ""
    if sys.platform == "win32":  # works without speakers too
        import comtypes.client
        comtypes.CoInitialize()
        try:
            voice, sound = (comtypes.client.CreateObject(f"SAPI.{name}", dynamic=True) for name in ("SpVoice", "SpMemoryStream"))
            into_memory = f"{voice.GetVoices().Count} voices, {voice.GetAudioOutputs().Count} sound outputs, "
            voice.AudioOutputStream = sound
            voice.Speak("This is a test.", 16)
            into_memory += f"{len(sound.GetData())} bytes of speech into memory. "
        except Exception as e:  # reported like everything here
            into_memory += f"speech into memory failed: {e}. "
    speaker.on_trouble = trouble.append
    if not speaker.voice:
        return "this computer has none"
    took = []
    for cut in (False, True):  # once to the end, and once cut short
        began = time.perf_counter()
        speaker.say("This is a test of the voice that says the answers out loud, with a sentence that takes some seconds.")
        while not speaker._talking and not trouble and time.perf_counter() - began < 5:
            time.sleep(0.005)
        if cut:
            time.sleep(0.5)
            began = time.perf_counter()
            speaker.hush()
        while speaker._talking and time.perf_counter() - began < 30:
            time.sleep(0.005)
        took.append(time.perf_counter() - began)
    return into_memory + (trouble[0] if trouble else f"spoke for {took[0]:.1f} s, and was silent {took[1] * 1000:.0f} ms after being cut short")


def ways_to_look(eye, overlay) -> str:
    """In which kinds of picture the numbers can be seen, and which windows the system lists as ours. For the report."""
    import Quartz

    from .mac_screen import Others
    others, (boxes, color), area = Others(), overlay.tags(), eye.area  # not the watcher's own, which is in use
    ids = others._wanted()
    listed = Quartz.CGWindowListCopyWindowInfo(1, 0) or []
    mine = [w for w in listed if int(w["kCGWindowOwnerPID"]) == os.getpid()]

    def seen(shot):
        if shot is None:
            return "no picture"
        wide = shot.shape[1] / area["width"]
        spots = [shot[round((y - area["top"]) * wide):round((y - area["top"] + h) * wide), round((x - area["left"]) * wide):round((x - area["left"] + w) * wide)]
                 for x, y, w, h in boxes]
        return f"{sum(s.size > 0 and eye._share(s, color) > 0.3 for s in spots)} of {len(boxes)}"

    def picture(names):
        others._wanted = lambda: names
        return others.picture(area)
    numbers = [int(w["kCGWindowNumber"]) for w in mine]
    kinds = ", ".join(f"level {w.get('kCGWindowLayer')} sharing {w.get('kCGWindowSharingState')}" for w in mine)
    return (f"{len(listed)} windows, {len(mine)} ours ({kinds}), {sum(n in ids for n in numbers)} of them asked for by mistake; numbers seen: "
            f"without ours {seen(picture(ids))}, only ours {seen(picture(numbers))}, only the back half {seen(picture(ids[len(ids) // 2:]))}")


def steady_numbers(eye, runner, window) -> tuple[bool, str]:
    """Puts numbers on everything, as "show numbers on everything" does, and sees if they stay and can be clicked."""
    from PySide6.QtGui import QRegion
    from PySide6.QtWidgets import QApplication

    from . import ui
    from .numbers import Numbers
    app = QApplication.instance() or QApplication([])
    if sys.platform == "darwin":
        from AppKit import NSApp
        NSApp.setActivationPolicy_(1)  # no icon in the Dock, and the practice window stays in front
    overlay, bridge = ui.Overlay(), ui.Bridge()
    eye.saw_tags = False
    overlay.area = lambda: eye.area

    def draw(shapes):
        overlay.set_shapes(shapes)
        if sys.platform not in ("win32", "darwin"):  # a plain Linux desktop shows see-through parts as black, so cut them off
            cut = QRegion()
            for x, y, w, h in overlay.tags()[0]:
                cut = cut.united(QRegion(x + 2, y + 2, w - 4, h - 4))
            overlay.setMask(cut)
    if sys.platform not in ("win32", "darwin"):
        overlay.setMask(QRegion(-9, -9, 1, 1))  # before it first shows, or one black frame gets through
    bridge.draw.connect(draw)
    eye.tags = overlay.tags
    eye.drawn = lambda: bool(overlay.shapes)
    numbers = Numbers(eye.scene, bridge.draw.emit)

    def wait(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)

    def ours():
        """The numbers in the practice window. Anything else on the screen may well change meanwhile."""
        items = {i.id: i.text for i in eye.scene.items}
        named = {n: items.get(item, "") for n, item in dict(numbers.shown).items()}
        return {n: text for n, text in named.items() if text in ("Continue", "Flash", "Confirm seats") or text.startswith("Row number")}
    try:
        numbers.said("show numbers on everything")
        wait(0.3)
        first = ours()
        if sys.platform == "darwin" and eye.others:
            try:
                eye.seen_how = ways_to_look(eye, overlay)
            except Exception as e:  # only for the report
                eye.seen_how = f"could not be told: {e!r}"
        wait(2.5)
        kept = sum(ours().get(n) == text for n, text in first.items())
        flash = next((n for n, text in ours().items() if text == "Flash"), None)
        steps = numbers.steps(str(flash)) if flash else None
        numbers.hide()
        wait(0.2)
        if steps:
            runner.run(steps, from_user=True)
            window.expect("clicked", "Flash")
        return bool(first and steps and kept == len(first)), (
            f"{kept} of {len(first)} stayed, {'one was clicked' if steps else 'none could be clicked'}, the system "
            f"{'does not leave them' if eye.saw_tags else 'leaves them'} out of what {NAME} sees")
    finally:
        numbers.hide()
        wait(0.1)
        overlay.close()
        eye.tags, eye.drawn = lambda: ([], (0, 0, 0)), lambda: False


def arranged(runner, hands, fence, window) -> tuple[bool, str, str]:
    """Puts the practice window in the left half of the screen, and back where it was."""
    from . import arrange, commands
    fence.look("keys")
    move = arrange.mover()
    handle = move.find(None, None, hands.pointer.app() if hands.pointer else None)
    before, half = move.place(handle), arrange.where("left half", move.room(handle), move.place(handle))
    steps, began = commands.parse("Put this window on the left half", lambda name: None), time.perf_counter()
    runner.run(steps, from_user=True)
    took, there = (time.perf_counter() - began) * 1000, move.place(handle)
    runner.run(commands.backwards(steps), from_user=True)
    back = move.place(handle)
    # A small screen can be too narrow for half of it to hold the window.
    fits = all(abs(a - b) < 4 for a, b in zip(there[:2], half[:2])) and there[2] >= half[2] - 4 and there[3] >= half[3] - 4
    return fits and max(abs(a - b) for a, b in zip(before, back)) < 4, "a window in the left half and back", (
        f"{took:.0f} ms, from {before} to {there}, wanted {half}, back to {back}")


def corrected(runner, hands, window, before: str) -> str:
    """Dictates into the field that has the keyboard, and corrects it by voice, as a person would."""
    from types import SimpleNamespace

    from .dictation import Dictation
    quiet = SimpleNamespace(said=lambda text: None, status=lambda text: None, failed=lambda text: None)
    d = Dictation(SimpleNamespace(runner=runner, ui=quiet, acting=contextlib.nullcontext, dictated=lambda text: None))
    try:
        for said, there in (("See you on Monday", "See you on Monday"), ("at noon.", "See you on Monday at noon."),
                            ("Change Monday to Tuesday", "See you on Tuesday at noon."), ("Delete the last two words", "See you on Tuesday"),
                            ("Scratch that", "")):
            began = time.perf_counter()
            d._phrase(said, hands.stops)
            if said.startswith("Change"):
                sent = (time.perf_counter() - began) * 1000
            window.expect("text", before + there, timeout=4)
            if said.startswith("Change"):
                took = (time.perf_counter() - began) * 1000
    finally:
        d.close()
    return f"{took:.0f} ms to change a word, {sent:.0f} of them to send the keys"


def emoji(hands, window) -> str:
    """How many of 20 emoji arrive in the field that has the keyboard, typed our way and with both halves pressed at once. Only for test machines."""
    told = []

    def ends(with_it) -> bool:
        end = time.monotonic() + 1
        while time.monotonic() < end:
            with contextlib.suppress(queue.Empty):
                e = window.q.get(timeout=0.1)
                if e[0] == "text" and e[1].endswith("🎈") == with_it:
                    return True
        return False

    def corrected(char):
        hands.type("quick")
        hands.press("backspace", 5)
        hands.type(char)
    for how, act in (("ours", hands.type), ("both halves at once", hands.keys.type), ("right after a correction", corrected)):
        came = 0
        for _ in range(20):
            hands.check()
            act("🎈")
            if ends(True):
                came += 1
                hands.press("backspace")
                ends(False)
        told.append(f"{how}: {came}")
    return ", ".join(told)


def closed(name: str) -> str:
    """Opens an app that comes with the computer, hides it and closes it. Only for test machines, as it opens a window."""
    from PySide6.QtWidgets import QApplication

    from .apps import Apps, windows_of
    app, told = QApplication.instance() or QApplication([]), []

    def work():
        try:
            apps = Apps()

            def runs():
                if sys.platform == "darwin":
                    return apps._running(name) is not None
                from .windows_apps import open_windows
                return bool(windows_of(open_windows(), name))

            def until(is_so, seconds=15):
                end = time.monotonic() + seconds
                while not is_so() and time.monotonic() < end:
                    time.sleep(0.1)
                return is_so()
            if not until(lambda: apps.find(name)) or runs():
                return told.append(f"not tried, {name} is missing or was open already")
            apps.open(name)
            if not until(runs):
                return told.append(f"{name} never opened")
            time.sleep(2)
            if sys.platform == "win32":
                from .windows_apps import _shared, open_windows
                told.append("it came to the front: " + ("yes" if _shared().GetForegroundWindow() in windows_of(open_windows(), name) else "no"))
            told.append("open: " + "; ".join(f"{app} ({title})" for title, app in apps.windows()))
            told.append(apps.hide(name))
            if sys.platform == "darwin":
                told.append("hidden: " + ("yes" if until(lambda: apps._running(name).isHidden(), 3) else "no"))
            began = time.perf_counter()
            told.append(apps.close(name))
            told.append(f"{(time.perf_counter() - began) * 1000:.0f} ms")
        except Exception as e:
            told.append(f"{type(e).__name__}: {e}")
    return "; ".join(told + ["it took too long"] * (not beside(work, app, 45)))


def page_in_browser(hands, fence) -> str:
    """Opens a small page of our own in a browser, copies its link, and closes the browser. Only for test machines."""
    import subprocess
    import tempfile
    from pathlib import Path

    from PySide6.QtWidgets import QApplication

    from . import browser
    from .apps import Apps
    from .ui import borrowed
    app, told = QApplication.instance() or QApplication([]), []
    clipboard, folder = borrowed(app), Path(tempfile.mkdtemp())
    page = folder / "garden.html"
    page.write_text("<title>Garden ideas</title><h1>Garden ideas</h1>", "utf-8")

    def start():
        if sys.platform == "darwin":
            return subprocess.Popen(["open", "-a", "Safari", str(page)])
        edge = next((e for root in ("ProgramFiles(x86)", "ProgramFiles") for e in [Path(os.environ.get(root, "")) / "Microsoft/Edge/Application/msedge.exe"] if e.exists()), None)
        if not edge:
            raise ValueError("Edge is missing")
        return subprocess.Popen([str(edge), "--no-first-run", "--disable-features=msEdgeWelcomePage", f"--user-data-dir={folder / 'edge'}", page.as_uri()])

    def work():
        apps, started, ours = Apps(), None, fence and fence.ours
        try:
            started = start()
            end, front = time.monotonic() + 20, ("", "")
            while "Garden ideas" not in front[0] and time.monotonic() < end:
                time.sleep(0.2)
                front = apps.active()
            told.append("in front: {1} ({0})".format(*front))
            if fence and "Garden ideas" in front[0]:
                theirs = fence.front()
                fence.ours = lambda: theirs  # this window only
            time.sleep(1)
            began = time.perf_counter()
            told.append(browser.carry_out({"what": "link"}, hands, apps.active, clipboard, None))
            told.append(f"{(time.perf_counter() - began) * 1000:.0f} ms")
        except Exception as e:
            told.append(f"{type(e).__name__}: {e}")
        finally:
            if fence:
                fence.ours = ours
            # Whatever happened, or the test machine waits for the browser to end
            with contextlib.suppress(Exception):
                if sys.platform == "darwin":
                    told.append(apps.close("Safari"))
                elif started:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(started.pid)], capture_output=True, timeout=10)
                    told.append("Edge is closed.")
    return "; ".join(told + ["it took too long"] * (not beside(work, app, 45)))


def settings_pages() -> str:
    """Opens some pages of the computer's settings, tells the titles of their windows, and closes them. Only for test machines."""
    from PySide6.QtWidgets import QApplication

    from . import pages
    from .apps import Apps
    name, told = "System Settings" if sys.platform == "darwin" else "Settings", []

    def titles():
        if sys.platform == "darwin":
            import Quartz as Q
            found = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, Q.kCGNullWindowID) or []
            return [str(w.get("kCGWindowName") or "no title") for w in found if w.get("kCGWindowOwnerName") == name and w["kCGWindowLayer"] == 0]
        from .windows_apps import open_windows
        return [title for title, *_ in open_windows() if title == name]

    def front():
        if sys.platform == "darwin":
            return ""
        from .windows_apps import _shared, settings_window
        return " in front" if settings_window() == _shared().GetForegroundWindow() else " NOT in front"

    def work():
        try:
            for said in ("wifi", "sound", "storage", "privacy", "displays"):
                pages.carry_out(pages.steps(f"open the computer's {said} settings")[0])
                time.sleep(3)
                told.append(f"{said}: {', '.join(titles()) or 'nothing opened'}{front()}")
            told.append(Apps().close(name))
        except Exception as e:
            told.append(f"{type(e).__name__}: {e}")
    return "; ".join(told + ["it took too long"] * (not beside(work, QApplication.instance() or QApplication([]), 40)))


def beside(work, app, seconds) -> bool:
    """Runs this as the app itself would, on a thread of its own while the interface goes on. Whether it ended in time."""
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    end = time.monotonic() + seconds
    while worker.is_alive() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)
    return not worker.is_alive()


def everyday(runner, hands, window) -> str:
    """Everyday commands in the practice window, by what it says happened, and dark mode there and back. Only on test machines."""
    from . import commands, computer
    told = []

    def say(words):
        runner.run(commands.parse(words, lambda name: None), from_user=True)

    def clear():
        while not window.q.empty():
            window.q.get_nowait()

    def tried(name, work):
        try:
            clear()
            began = time.perf_counter()
            work()
            told.append(f"{name}: yes, {(time.perf_counter() - began) * 1000:.0f} ms")
        except Exception as e:
            told.append(f"{name}: NO, {type(e).__name__}: {e}")

    def fresh(text="one two three"):
        say("select all")
        runner.run([{"do": "type", "text": text}])
        window.expect("text", text, timeout=4)
        clear()

    def last_word():
        fresh()
        say("Select the last word")
        window.expect("selected", "5", timeout=3)

    def line():
        fresh()
        say("Go to the start of the line")
        runner.run([{"do": "type", "text": "A"}])
        window.expect("text", "Aone two three", timeout=3)
        say("Go to the end of the line")
        runner.run([{"do": "type", "text": "Z"}])
        window.expect("text", "Aone two threeZ", timeout=3)

    def gone():
        fresh()
        say("Delete this line")
        window.expect("text", "", timeout=3)

    def here():
        fresh()
        field = runner.eye.wait_for("one two three", 5, hands.stop)[0]
        say("select all")
        window.expect("selected", "13", timeout=3)
        was = tuple(hands.mouse.position)
        hands.mouse.position = (field.x, field.y)
        try:
            time.sleep(0.1)
            say("Click here")
            window.expect("selected", "0", timeout=3)
        finally:
            hands.mouse.position = was

    def dark():
        system = computer.here()
        was, step = system.dark(), computer.steps("turn on dark mode")[0]
        try:
            for on in (not was, was):
                computer.carry_out({**step, "on": on}, hands, system)
                end = time.monotonic() + 3
                while system.dark() != on:
                    assert time.monotonic() < end, f"dark mode did not become {on}"
                    time.sleep(0.05)
        finally:
            system.set_dark(was)
    _, front = whose() if sys.platform in ("win32", "darwin") else (None, lambda: window.pid)
    if front() != window.pid:
        told.append("the practice window did not have the keyboard at first")
        try:
            runner.run([{"do": "click", "target": "Full name", "real": True}])
        except Exception as e:
            told.append(f"a real click did not work: {type(e).__name__}: {e}")
        end = time.monotonic() + 3
        while front() != window.pid and time.monotonic() < end:
            time.sleep(0.05)
        told.append(f"after a real click it {'has' if front() == window.pid else 'does NOT have'} it")
    for name, work in (("last word", last_word), ("start and end of the line", line), ("delete this line", gone), ("click here", here), ("dark mode and back", dark)):
        tried(name, work)
    told += [computer.said(q) or "no answer" for q in ("what computer is this", "how long has this computer been on", "am I online")]
    return "; ".join(told)


def reworded(runner, hands, window) -> str:
    """Makes the text of the practice window's field uppercase, by way of the clipboard, and looks if that is as it was. Only on test machines."""
    from PySide6.QtWidgets import QApplication

    from . import commands
    from .selection import Selection
    from .ui import borrowed
    app, told = QApplication.instance() or QApplication([]), []
    if sys.platform == "darwin":
        from AppKit import NSApp
        NSApp.setActivationPolicy_(1)  # as in the app, and the practice window keeps the keyboard
    clipboard = borrowed(app)
    runner.selection, before = Selection(clipboard, hands), clipboard.text()
    clipboard.give("kept")
    front = whose()[1] if sys.platform == "darwin" else None

    def work():
        try:
            clipboard.give("")
            runner.run(commands.parse("select all", lambda name: None), from_user=True)
            was = clipboard.state()
            runner.run([{"do": "key", "keys": commands.SHORTCUTS["copy"]}], from_user=True)
            time.sleep(0.5)
            told.append(f"copying alone gave {len(clipboard.text())} characters (before: {was}, after: {clipboard.state()}), "
                        f"the practice window {'has' if not front or front() == window.pid else 'does NOT have'} the keyboard")
            clipboard.give("kept")
            runner.run(commands.parse("select all", lambda name: None), from_user=True)
            began = time.perf_counter()
            steps = commands.parse("Make this uppercase", lambda name: None)
            runner.run(steps, from_user=True)
            window.expect("text", "ADA LÖVE 42🚀", timeout=4)
            told.append(f"{steps[0]['told']} {(time.perf_counter() - began) * 1000:.0f} ms")
            count = commands.parse("count the words in this", lambda name: None)
            runner.run(commands.parse("select all", lambda name: None) + count, from_user=True)
            told.append(count[0]["told"])
            began = time.perf_counter()
            runner.run(commands.parse("select all", lambda name: None) + commands.parse("paste without formatting", lambda name: None), from_user=True)
            window.expect("text", "kept", timeout=4)
            told.append(f"pasted plain in {(time.perf_counter() - began) * 1000:.0f} ms")
            runner.selection.finish()
        except Exception as e:
            told.append(f"{type(e).__name__}: {e}")
    ended = beside(work, app, 20)
    told.append("the clipboard is as it was" if clipboard.text() == "kept" else "the clipboard is NOT as it was")
    clipboard.give(before)
    return "; ".join(told + ["it took too long"] * (not ended))


def shortcuts_on_a_mac(hands, window, board, out: list[str]):
    """Tells which keys arrive in the practice window, and if selected text can be copied and changed in TextEdit. Only on test machines.
    What it finds goes into out as it goes. The clipboard has to be made on the interface's thread, or giving it back waits for ever."""
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

    from ApplicationServices import AXUIElementCopyAttributeValue, AXUIElementCreateApplication, AXUIElementCreateSystemWide, AXUIElementGetPid

    from .apps import Apps
    from .mac_input import Keyboard
    from .selection import Selection
    from .snippets import Snippets

    def get(element, name):
        error, value = AXUIElementCopyAttributeValue(element, name, None) if element is not None else (0, None)
        return value if error == 0 else None

    def owner():
        app = get(AXUIElementCreateSystemWide(), "AXFocusedApplication")
        pid = AXUIElementGetPid(app, None)[1] if app is not None else None
        return named(pid)

    def named(pid):
        return {window.pid: "the practice window", os.getpid(): "the self-test itself", None: "nobody"}.get(pid, f"process {pid}")

    asked, ask = [], hands.pointer and hands.pointer._keys_go_to

    def listened():  # what focus() is told, in order
        asked.append(pid := ask())
        return pid
    if hands.pointer:
        hands.pointer._keys_go_to = listened

    def arrived(seconds=0.5):
        time.sleep(seconds)
        got = []
        while not window.q.empty():
            event = window.q.get()
            if event[0] in ("key", "selected", "text"):
                got.append(" ".join(event[:2]))
        return ", ".join(got) or "nothing"
    arrived(0.1)
    for keys in ("right", "cmd+a", "right"):
        had = owner()
        asked.clear()
        try:
            hands.press(keys)
            out.append(f"keys, {keys}: {arrived()} (the keyboard was with {had}, then with {owner()}; focus() worked in {named(hands.pointer and hands.pointer.pid)} and heard: "
                       f"{', '.join(named(p) for n, p in enumerate(asked) if not n or p != asked[n - 1]) or 'nothing'})")
        except Exception as e:
            out.append(f"keys, {keys}: {type(e).__name__}: {e} (the keyboard was with {had})")
    apps, keyboard = Apps(), Keyboard()

    def press(letter):
        from pynput.keyboard import Key, KeyCode
        for act, key in ((keyboard.press, Key.cmd), (keyboard.press, KeyCode.from_char(letter)), (keyboard.release, KeyCode.from_char(letter)), (keyboard.release, Key.cmd)):
            act(key)
        time.sleep(0.8)
    try:
        with tempfile.TemporaryDirectory() as place:
            path = os.path.join(place, "keys.txt")
            with open(path, "w") as f:
                f.write("hello")
            subprocess.run(["open", "-a", "TextEdit", path], check=True, timeout=10)
            time.sleep(4)
            app, was = apps._running("TextEdit"), board.state()
            press("a")
            marked = get(get(AXUIElementCreateApplication(app.processIdentifier()), "AXFocusedUIElement"), "AXSelectedText")
            press("c")
            out.append(f"TextEdit, the keyboard is with {owner()} (it is {app.processIdentifier()}): {len(marked or '')} of 5 selected, clipboard {was}, then "
                       f"{board.state()} with {len(board.text())} characters")
            step = {"do": "selected", "how": "upper"}
            selection = Selection(board, SimpleNamespace(press=lambda combo: press(combo[-1]), wait=time.sleep))
            told = selection.carry_out(step, None)

            def written():
                return get(get(AXUIElementCreateApplication(app.processIdentifier()), "AXFocusedUIElement"), "AXValue")
            out.append(f"TextEdit, selected text to uppercase: {told} hello became {written()}")
            selection.snippets = Snippets(Path(place) / "snippets.json")
            press("a")
            told = selection.carry_out({"do": "selected", "how": "keep", "name": "word", "copied": False}, None)
            out.append(f"TextEdit, saving the text: {told}")
            keyboard.type("x")
            time.sleep(0.5)
            typed = written()
            told = selection.carry_out({"do": "selected", "how": "insert", "name": "word"}, None)
            selection.finish()
            out.append(f"TextEdit, a saved text: {told} {typed} became {written()}")
            press("a")
            selection.carry_out(step := {"do": "selected", "how": "words"}, None)
            told = selection.carry_out({"do": "selected", "how": "replace", "was": step["chosen"], "text": "Hello, all."}, None)
            selection.finish()
            out.append(f"TextEdit, new words for the selected text: {told} {step['chosen']} became {written()}")
    except Exception as e:
        out.append(f"TextEdit: {type(e).__name__}: {e}")


class Quiet:
    """Stands in for the interface and records when the model finishes."""

    def __init__(self):
        self.done, self.text = threading.Event(), ""

    def busy(self, on):
        if not on:
            self.done.set()

    def notes(self):
        return ""

    def reply(self, text):
        self.text = text

    def failed(self, text):
        self.text = "FAILED: " + text

    def status(self, text):
        pass

    def draw(self, shapes):
        pass

    def approval(self, summary):
        return False


class Stages:
    def __init__(self):
        self.ms = {}

    def add(self, stage, started):
        ms = round((time.perf_counter() - started) * 1000)
        self.ms.setdefault(stage, []).append(ms)
        return ms


def run(with_model: bool = True) -> tuple[list[str], bool]:
    lines, good = [], True

    def note(ok, name, detail=""):
        nonlocal good
        good &= bool(ok)
        lines.append(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
        print(lines[-1], flush=True)

    lines.append(f"{NAME} {__version__} on {platform.platform()}, {platform.processor() or platform.machine()}, "
                 f"Python {platform.python_version()}")
    print(lines[0], flush=True)
    if sys.platform == "darwin":
        from . import permissions
        from .mac_tree import missing_permissions
        if missing := missing_permissions():
            note(False, "macOS permissions", "turn on " + " and ".join(permissions.page("control" if m == "Accessibility" else "screen") for m in missing) + f" for {host_app()}, then run this again")
            return lines, False
    from .eye import make_eye
    from .hands import Hands
    from .runner import Runner

    problems = []
    eye, hands = make_eye(), Hands(Settings.load().own_pointer)
    eye.on_error = problems.append
    borrowed = []
    step = "the text field"
    hands.on_borrow = lambda: borrowed.append(step)
    last = ["nothing", None, 0.0]  # what was done last, where, and when

    def remember(what, act, place):
        def done(*args, **more):
            last[:] = what, place(*args, **more), time.perf_counter()
            return act(*args, **more)
        return done
    hands.click = remember("click", hands.click, lambda x, y, *_, **__: (x, y))
    hands.scroll = remember("scroll", hands.scroll, lambda direction, amount, at=None: at)
    hands.scrolled = eye.scrolled
    if hands.pointer:
        eye._tree.target = hands.pointer.app
    start = tuple(hands.mouse.position)
    eye.on.set()
    eye.start()
    window = Practice()
    at, front = whose()
    fence = Fence(hands, lambda: window.pid, at, front) if at else None
    try:
        found = eye.wait_for("Continue", 20, hands.stop)
        note(found, "the live watcher reads the practice window", f"on a screen of {eye.width}x{eye.height}")
        if not found:
            lines.extend(problems)
            return lines, False
        if sys.platform in ("win32", "darwin"):
            end = time.monotonic() + 3  # an app can list its controls later than it draws them
            while not (kinds := {i.kind for i in eye.scene.items} - {"text"}) and time.monotonic() < end:
                time.sleep(0.05)
            note(kinds, "control names from the system", ", ".join(sorted(kinds)))
        r = Runner(eye, hands, None)
        r.run([{"do": "click", "target": "Full name"}])
        step = "typing"
        r.run([{"do": "type", "text": "Ada LÖVE 42"}])
        window.expect("text", "Ada LÖVE 42")
        note(True, "typing with accents")
        step = "dictation"
        note(True, "dictation, corrected by voice", corrected(r, hands, window, "Ada LÖVE 42"))
        r.run([{"do": "type", "text": "🚀"}])
        try:
            began = time.perf_counter()
            window.expect("text", "Ada LÖVE 42🚀", timeout=30)  # the first one can take a window seconds to show, while it loads the font
            took = time.perf_counter() - began
        except AssertionError:
            lines.append(f"      after the lost emoji: {emoji(hands, window)}")
            print(lines[-1], flush=True)
            raise
        note(True, "typing an emoji", f"the window had it after {took:.1f} s")
        if os.environ.get("CI") and sys.platform == "win32":
            lines.append(f"      emoji, 20 each way: {emoji(hands, window)}")
            print(lines[-1], flush=True)
        if os.environ.get("CI") and threading.current_thread() is threading.main_thread():
            step = "selected text"
            lines.append(f"      selected text to uppercase: {reworded(r, hands, window)}")
            print(lines[-1], flush=True)
            if sys.platform == "darwin":
                from PySide6.QtWidgets import QApplication

                from .apps import Apps
                from .mac_clipboard import MacClipboard
                tried, board = [], MacClipboard()
                if not beside(lambda: shortcuts_on_a_mac(hands, window, board, tried), QApplication.instance(), 40):
                    tried.append("looking at shortcuts took too long, after the line above")
                if left := Apps()._running("TextEdit"):  # it would cover the practice window
                    left.forceTerminate()
                    time.sleep(1)
                for told in list(tried):
                    lines.append(f"      {told}")
                    print(lines[-1], flush=True)
                r.run([{"do": "click", "target": "Full name"}])  # the practice window has the keyboard again
            step = "click here"  # that one is meant to use the person's own pointer
            lines.append(f"      everyday commands: {everyday(r, hands, window)}")
            print(lines[-1], flush=True)
        step = "a button"
        r.run([{"do": "click", "target": "Continue"}, {"do": "click", "target": "Confirm seats"},
               {"do": "wait_for", "target": "Seats confirmed", "seconds": 5}])
        window.expect("clicked", "Confirm seats")
        note(True, "clicks a button that appears later")
        step = "scrolling"
        r.run([{"do": "scroll", "target": "Row number 3 in the list", "direction": "down", "amount": 3}])
        window.expect("scrolled")
        note(True, "scrolling")
        if hands.pointer:
            now = tuple(hands.mouse.position)
            # Fields and buttons must never need the person's pointer. Scrolling may, for an instant.
            note(max(abs(a - b) for a, b in zip(start, now)) < 2 and set(borrowed) <= {"scrolling", "click here"},
                 "your own pointer was left alone",
                 f"from {start[0]:.0f},{start[1]:.0f} to {now[0]:.0f},{now[1]:.0f}, "
                 f"borrowed for: {', '.join(borrowed) or 'nothing'}")
            spot = eye.scene.matches("Flash")[0]
            if sys.platform == "darwin":
                fence.look((spot.x, spot.y))
                pid, over, _ = hands.pointer._at(spot.x, spot.y)
                hands.pointer._mouse(pid, over, spot.x, spot.y, "left", 1, "")
                try:
                    window.expect("clicked", "Flash", timeout=2)
                    note(True, "a click sent to the app itself")
                except AssertionError:
                    note(True, "a click sent to the app itself", f"it had no effect; {NAME} does not depend on it")
            hands.click(spot.x, spot.y, real=True)
            window.expect("clicked", "Flash")
            back = tuple(hands.mouse.position)
            note(max(abs(a - b) for a, b in zip(now, back)) < 2, "borrowing your pointer and putting it back",
                 f"from {now[0]:.0f},{now[1]:.0f} to {back[0]:.0f},{back[1]:.0f}")
            step, before = "a later click", len(borrowed)
            shown = eye.wait_for("Changed 2 times", 3, hands.stop) or eye.wait_for("Changed 1 times", 1, hands.stop)
            earlier = 2 if shown and "2" in shown[0].text else 1
        else:
            earlier = 0
        clicks, held, looks, acts, reads, stood_in = [], [], [], [], [], 0
        founds, look_for = [], eye.wait_for

        def timed(*args):
            began = time.perf_counter()
            try:
                return look_for(*args)
            finally:
                founds.append((time.perf_counter() - began) * 1000)
        for times in eye.took.values():
            times.clear()
        for _ in range(12):
            if fence:
                fence.spent = fence.acted = 0.0
            began = time.perf_counter()
            eye.wait_for = timed
            r.run([{"do": "click", "target": "Flash"}])
            eye.wait_for = look_for
            down = window.expect("pressed", "Flash")
            clicks.append((down - began) * 1000)
            held.append((window.expect("clicked", "Flash") - down) * 1000)
            if fence:
                looks.append(fence.spent * 1000)
                acts.append(fence.acted * 1000)
            changed = window.expect("shown")
            value = f"Changed {len(reads) + 1 + earlier} times"
            assert eye.wait_for(value, 5, hands.stop), f"never read {value!r}"
            reads.append((time.perf_counter() - changed) * 1000)
            stood_in += bool(getattr(eye._reader, "standing_in", False))
        if hands.pointer:
            note(len(borrowed) == before, "pressing a button 12 times without your pointer",
                 f"borrowed {len(borrowed) - before} times")
        note(True, "command to click", f"{statistics.median(clicks):.0f} ms median, {max(clicks):.0f} ms worst")
        if fence:
            lines.append(f"      of that, the test's own looks at what lies there took {statistics.median(looks):.0f} ms, and the click itself {statistics.median(acts):.0f} ms, "
                         f"after {statistics.median(founds):.0f} ms to find the button; the button was let go {statistics.median(held):.0f} ms after that")
            print(lines[-1], flush=True)
        note(True, "screen change to text read", f"{statistics.median(reads):.0f} ms median, {max(reads):.0f} ms worst")
        spent = ", ".join(f"{step} {statistics.median(list(t)) * 1000:.0f} ({max(list(t)) * 1000:.0f})" for step, t in eye.took.items() if t)
        lines.append(f"      ms for each step, median and worst: {spent}")
        print(lines[-1], flush=True)
        if sys.platform == "darwin":
            lines.append(f"      the reader of macOS was ready {len(reads) - stood_in} of {len(reads)} times")
            print(lines[-1], flush=True)
            lines.append(f"      a few lines at a time: {getattr(eye._reader, 'few', 'not timed')}")
            print(lines[-1], flush=True)
        note(True, "live watcher", f"{eye.frame_rate:.0f} frames per second at {eye.width}x{eye.height}")
        if threading.current_thread() is threading.main_thread():
            step = "a number"
            steady, how = steady_numbers(eye, r, window)
            note(steady, "numbers stay in place", how)
            if eye.trust_note:
                lines.append(f"      ways to look: {getattr(eye, 'seen_how', 'not tried')}")
                print(lines[-1], flush=True)
                lines.append(f"      a picture without {NAME}'s own windows: {eye.trust_note}; "
                             f"while one was showing, {eye.left_out} pictures without it and {eye.left_in} with it; "
                             f"a number was seen in {eye.tags_left_out} of the pictures without")
                print(lines[-1], flush=True)
        step = "the volume"
        try:
            from .computer import here
            system = here()
            level, muted = system.sound()
            system.set_level(level)
            system.set_mute(muted)
            told = f"read as {level}%, set to the same, and read as {system.sound()[0]}% again"
        except Exception as e:  # a test machine may have no speaker
            told = f"can't be set here: {e}"
        lines.append(f"      the volume: {told}")
        print(lines[-1], flush=True)
        if fence:
            step = "a window"
            note(*arranged(r, hands, fence, window))
        from .ear import Microphone, microphones
        waits, trouble, heard, plugged_in = [], [], False, microphones()
        for _ in range(10 if plugged_in else 0):  # the sound itself is thrown away
            sound, began = threading.Event(), time.perf_counter()
            ear = Microphone(16000, 480, lambda data: sound.set(), lambda why: (trouble.append(why), sound.set()))
            heard = sound.wait(10)
            waits.append((time.perf_counter() - began) * 1000)
            ear.close()
            ear.process.wait(3)
            if trouble or not heard:
                break
        if plugged_in:
            note(heard and not trouble, "microphone on and off 10 times",
                 trouble[0] if trouble else f"{statistics.median(waits):.0f} ms median to start")
        else:
            lines.append("SKIPPED  microphone on and off: no microphone was found")
            print(lines[-1], flush=True)
        if os.environ.get("CI"):  # says what happened, and fails nothing: such a machine may have no sound
            lines.append(f"      the computer's own voice: {spoken()}")
            print(lines[-1], flush=True)
            if sys.platform in ("win32", "darwin") and threading.current_thread() is threading.main_thread():
                name = "TextEdit" if sys.platform == "darwin" else "Notepad"
                lines.append(f"      hiding and closing {name}: {closed(name)}")
                print(lines[-1], flush=True)
                lines.append(f"      settings pages: {settings_pages()}")
                print(lines[-1], flush=True)
                lines.append(f"      a page in the browser: {page_in_browser(hands, fence)}")
                print(lines[-1], flush=True)
        if with_model:
            from . import account
            from . import brain as brains
            settings = Settings.load()
            account.prepare(settings)
            if not account.signed_in():
                note(False, "Claude", f"not signed in. Open {NAME}, press the button that connects Claude, then run this again")
            else:
                # From here on the watcher has only the window's own drawing, so nothing else can reach Claude.
                eye.close()
                window.close()
                window = Practice(view=True)
                eye = make_eye(window.picture)
                eye.on_error = problems.append
                eye.on.set()
                eye.start()
                hands.scrolled = eye.scrolled
                if not eye.wait_for("Flash", 20, hands.stop):
                    raise AssertionError("never read the practice window's own picture")
                lines.append("      Claude gets only the practice window, not your screen")
                print(lines[-1], flush=True)
                stages, quiet = Stages(), Quiet()
                b = brains.ClaudeCodeBrain(settings, Runner(eye, hands, None), quiet, stages)
                b.start()
                time.sleep(6)
                for ask in ("Click the Flash button in the practice window.", "Click Flash again."):
                    quiet.done.clear()
                    began = time.perf_counter()
                    b.ask(ask)
                    finished = quiet.done.wait(60)
                    note(finished and not quiet.text.startswith("FAILED"), "Claude task",
                         f"{time.perf_counter() - began:.1f} s in all. {quiet.text[:200]}")
                    window.expect("clicked", "Flash")
                note(True, "Claude timings in ms", json.dumps(stages.ms))
                b.close()
    except (AssertionError, ValueError, subprocess.TimeoutExpired) as e:
        note(False, "stopped early", fence.refused if fence and fence.refused else str(e))
        what, at, when = last  # numbers only, nothing that was read from the screen
        lines.append(f"      screen {eye.width}x{eye.height} at {eye.area['left']},{eye.area['top']}, practice window {window.place}, "
                     f"last {what} at {f'{at[0]:.0f},{at[1]:.0f}' if at else 'no place'}, the screen "
                     f"{'changed' if eye.last_any > when else 'did not change'} after it, "
                     f"pointer borrowed for: {', '.join(borrowed) or 'nothing'}")
        print(lines[-1], flush=True)
    finally:
        window.close()
        eye.close()
    lines.extend(problems)
    return lines, good and not problems


if __name__ == "__main__":
    report, ok = run("--no-model" not in sys.argv)
    path = data_dir() / "check-report.txt"
    path.write_text("\n".join(report) + "\n", "utf-8")
    print(f"\n{'All good.' if ok else 'Something needs attention.'} Report saved to {path}")
    sys.exit(0 if ok else 1)
