"""Names and positions of the controls in the front window, from macOS Accessibility."""
import os
import time
from dataclasses import replace

import ApplicationServices as AS

from .eye import BAR, Item, label

KINDS = {"AXButton": "button", "AXCheckBox": "checkbox", "AXPopUpButton": "dropdown", "AXComboBox": "dropdown",
         "AXTextField": "field", "AXTextArea": "field", "AXSearchField": "field", "AXLink": "link",
         "AXMenuItem": "menu item", "AXMenuBarItem": "menu", "AXMenuButton": "button", "AXRadioButton": "tab",
         "AXSlider": "slider", "AXDisclosureTriangle": "button", "AXDockItem": BAR}
WANTED = ["AXRole", "AXTitle", "AXDescription", "AXPosition", "AXSize", "AXChildren", "AXPlaceholderValue", "AXHelp",
          "AXIdentifier", "AXSubrole"]
NAMELESS = {"button", "checkbox", "dropdown", "field"}  # worth listing even without a name
# The round window buttons have no name of their own.
WINDOW_BUTTONS = {"AXCloseButton": "close window", "AXMinimizeButton": "minimize window",
                  "AXFullScreenButton": "full screen", "AXZoomButton": "zoom window"}
# Chromium browsers describe their pages only to a client that announces itself this way. It can disturb
# window arranging tools, so other apps get only the gentler request that Electron apps listen for.
BROWSERS = {"google chrome", "chromium", "microsoft edge", "brave browser", "arc", "vivaldi", "opera"}


class MacTree:
    LIMIT, BUDGET_S = 1500, 0.35  # elements visited, and time spent, per pass
    BARS_S = 5  # how long a reading of the Dock and the menu bar icons stays good
    target = staticmethod(lambda: None)  # gives the app being worked in, when that is not simply the front one
    _bars, _bars_at, _bars_area = (), -99.0, None

    def open(self):
        self._announced = None

    def _announce(self, app, name: str):
        if app == self._announced:
            return
        self._announced = app
        AS.AXUIElementSetAttributeValue(app, "AXManualAccessibility", True)
        if name.lower() in BROWSERS:
            AS.AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface", True)

    @staticmethod
    def _get(element, name):
        error, value = AS.AXUIElementCopyAttributeValue(element, name, None)
        return value if error == 0 else None

    def _window(self):
        # Asked of Accessibility itself: NSWorkspace goes stale in a process without a main event loop.
        pid = self.target()
        app = AS.AXUIElementCreateApplication(pid) if pid else \
            self._get(AS.AXUIElementCreateSystemWide(), "AXFocusedApplication")
        if app is None:
            return None, None, ""
        AS.AXUIElementSetMessagingTimeout(app, 0.3)
        return app, self._get(app, "AXFocusedWindow"), str(self._get(app, "AXTitle") or "")

    def title(self) -> str:
        _, window, name = self._window()
        inside = self._get(window, "AXTitle") if window else None
        return f"{name}: {inside}" if inside else name

    def middle(self) -> tuple[int, int] | None:
        """The middle of the front window, unless that is one of ours."""
        app, window, _ = self._window()
        if window is None or AS.AXUIElementGetPid(app, None)[1] == os.getpid():
            return None
        at, size = self._get(window, "AXPosition"), self._get(window, "AXSize")
        if at is None or size is None:
            return None
        (_, point), (_, box) = (AS.AXValueGetValue(at, AS.kAXValueCGPointType, None),
                                AS.AXValueGetValue(size, AS.kAXValueCGSizeType, None))
        return round(point.x + box.width / 2), round(point.y + box.height / 2)

    def controls(self, area: dict) -> list[Item]:
        app, window, app_name = self._window()
        if app is None:
            return []
        self._announce(app, app_name)
        return self._in([window, self._get(app, "AXMenuBar")], area) + self._system_bars(area)

    def _system_bars(self, area: dict) -> list[Item]:
        if time.monotonic() - self._bars_at > self.BARS_S or area is not self._bars_area:
            from AppKit import NSRunningApplication
            roots = []
            for bundle, attribute in (("com.apple.dock", "AXChildren"), ("com.apple.controlcenter", "AXExtrasMenuBar")):
                for process in NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle):
                    element = AS.AXUIElementCreateApplication(process.processIdentifier())
                    AS.AXUIElementSetMessagingTimeout(element, 0.3)
                    part = self._get(element, attribute)
                    roots.extend(part if attribute == "AXChildren" and part else [part])
            self._bars = [replace(i, kind=BAR) for i in self._in(roots, area) if i.text]
            self._bars_at, self._bars_area = time.monotonic(), area
        return list(self._bars)

    def _in(self, roots: list, area: dict) -> list[Item]:
        todo = [e for e in roots if e is not None]
        items, seen, end = [], 0, time.perf_counter() + self.BUDGET_S
        while todo and seen < self.LIMIT and time.perf_counter() < end:
            element = todo.pop(0)
            seen += 1
            error, values = AS.AXUIElementCopyMultipleAttributeValues(element, WANTED, 0, None)
            if error or values is None:
                continue
            role, title, about, at, size, children, hint, tip, identifier, subrole = values
            # Closed menus report their items too, so stop at the menu bar's own names.
            if role != "AXMenuBarItem" and hasattr(children, "__iter__"):
                todo.extend(children)
            kind = KINDS.get(str(role))
            ok_at, point = AS.AXValueGetValue(at, AS.kAXValueCGPointType, None) if at else (False, None)
            ok_size, box = AS.AXValueGetValue(size, AS.kAXValueCGSizeType, None) if size else (False, None)
            if not (kind and ok_at and ok_size and box.width > 0 and box.height > 0):
                continue
            name = label(title, about, hint, WINDOW_BUTTONS.get(str(subrole)), tip,
                         identifier=identifier if kind in NAMELESS else None)
            if str(subrole) == "AXSecureTextField":
                name = f"{name} (password)".strip()  # this keeps the place out of every picture
            x, y = round(point.x + box.width / 2), round(point.y + box.height / 2)
            on_screen = area["left"] <= x < area["left"] + area["width"] and \
                area["top"] <= y < area["top"] + area["height"]
            if on_screen and (name or kind in NAMELESS):
                items.append(Item(kind, name, x, y, round(box.width), round(box.height)))
        return items


def takes_lines() -> bool:
    """Whether Shift+Option+Return adds a line where the keyboard is now. A one-line box on a web page submits its form
    instead. Anything that can't be asked counts as a box for more lines."""
    app = MacTree()._window()[0]
    focus = MacTree._get(app, "AXFocusedUIElement") if app else None
    # Search boxes and password boxes have the first role too.
    return focus is None or MacTree._get(focus, "AXRole") not in ("AXTextField", "AXComboBox")


def missing_permissions(ask: bool = True, screen: bool = True) -> list[str]:
    """What macOS does not allow yet. With ask it shows its own question, which also lists the app in System Settings.
    Listening to the keys needs no permission of its own when Accessibility is on."""
    import Quartz
    missing = []
    if not AS.AXIsProcessTrustedWithOptions({AS.kAXTrustedCheckOptionPrompt: ask}):
        missing.append("Accessibility")
    if screen and not Quartz.CGPreflightScreenCaptureAccess():
        if ask:
            Quartz.CGRequestScreenCaptureAccess()
        missing.append("Screen Recording")
    return missing


def permission_states() -> dict[str, str]:
    """For each permission: "allowed", "missing", or "restart" when it is on but this run of the app can't use it yet.
    Never shows a question. It can take up to some seconds, so don't call it from the interface's own thread."""
    import subprocess
    import sys

    import Quartz
    states = {"Accessibility": "allowed" if AS.AXIsProcessTrusted() else "missing",
              "Screen Recording": "allowed" if Quartz.CGPreflightScreenCaptureAccess() else "missing"}
    if "missing" in states.values():
        # A running app can go on hearing the old answer. A new process of the same app hears the present one.
        try:
            said = subprocess.run([sys.executable, "-c", FRESH], capture_output=True, text=True, timeout=10).stdout.split()
        except (OSError, subprocess.TimeoutExpired):
            said = []
        for name, now in zip(states, said):
            if states[name] == "missing" and now == "1":
                states[name] = "restart"
    return states


FRESH = """import ctypes
for path, name in (("ApplicationServices", "AXIsProcessTrusted"), ("CoreGraphics", "CGPreflightScreenCaptureAccess")):
    ask = getattr(ctypes.CDLL(f"/System/Library/Frameworks/{path}.framework/{path}"), name)
    ask.restype = ctypes.c_bool
    print(int(ask()))"""
