"""Names and positions of the controls in the front window, from Windows UI Automation."""
import ctypes
import os
import time
from ctypes import wintypes
from dataclasses import replace

from .eye import BAR, Item, label

KINDS = {50000: "button", 50002: "checkbox", 50003: "dropdown", 50004: "field", 50005: "link",
         50007: "list item", 50011: "menu item", 50013: "radio button", 50015: "slider", 50019: "tab",
         50024: "tree item", 50029: "cell", 50030: "document", 50031: "split button"}
NAME, KIND, BOX, OFFSCREEN, HELP, IDENTIFIER, SECRET = 30005, 30003, 30001, 30022, 30013, 30011, 30019
NAMELESS = {"button", "checkbox", "dropdown", "field", "split button"}  # worth listing even without a name
SUBTREE = 4


class WindowsTree:
    LIMIT = 500
    BARS_S = 5  # how long a reading of the taskbar stays good
    target = staticmethod(lambda: None)  # gives the window being worked in, when that is not simply the front one
    _bars, _bars_at, _bars_area = (), -99.0, None

    def _window(self):
        return self.target() or ctypes.windll.user32.GetForegroundWindow()

    def open(self):
        # COM belongs to the thread that uses it, so this runs on the watcher's own thread.
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        self._com_error = comtypes.COMError
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as api
        self.uia = comtypes.client.CreateObject(api.CUIAutomation, interface=api.IUIAutomation)
        self.wanted = self.uia.CreateCacheRequest()
        for prop in (NAME, KIND, BOX, HELP, IDENTIFIER, SECRET):
            self.wanted.AddProperty(prop)
        # One call returns every property, instead of one slow call per control.
        self.shown = self.uia.CreateAndCondition(
            self.uia.ControlViewCondition, self.uia.CreatePropertyCondition(OFFSCREEN, False))

    def title(self) -> str:
        user32 = ctypes.windll.user32
        text = ctypes.create_unicode_buffer(300)
        user32.GetWindowTextW(self._window(), text, 300)
        return text.value

    def middle(self) -> tuple[int, int] | None:
        """The middle of the front window, unless that is one of ours."""
        user32, box, owner = ctypes.windll.user32, wintypes.RECT(), ctypes.c_ulong()
        window = self._window()
        user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
        if not window or owner.value == os.getpid() or not user32.GetWindowRect(window, ctypes.byref(box)):
            return None
        return (box.left + box.right) // 2, (box.top + box.bottom) // 2

    def controls(self, area: dict) -> list[Item]:
        window = self._window()
        return (self._in(window, area) if window else []) + self._taskbar(area)

    def _taskbar(self, area: dict) -> list[Item]:
        if time.monotonic() - self._bars_at > self.BARS_S or area is not self._bars_area:
            bar = ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None)
            found = self._in(bar, area) if bar else []
            self._bars = [replace(i, kind=BAR) for i in found if i.text and not i.text.startswith("(id ")]
            self._bars_at, self._bars_area = time.monotonic(), area
        return list(self._bars)

    def _in(self, window, area: dict) -> list[Item]:
        try:
            found = self.uia.ElementFromHandle(window).FindAllBuildCache(SUBTREE, self.shown, self.wanted)
            count = min(found.Length, self.LIMIT)
        except (self._com_error, ValueError):
            return []  # the window closed while we were asking
        items = []
        for i in range(count):
            try:
                e = found.GetElement(i)
                kind, box = KINDS.get(e.CachedControlType), e.CachedBoundingRectangle
                name = label(e.CachedName, e.CachedHelpText, identifier=e.CachedAutomationId if kind in NAMELESS else None)
                if e.CachedIsPassword:
                    name = f"{name} (password)".strip()  # this keeps the place out of every picture
            except (self._com_error, ValueError):
                continue
            w, h = box.right - box.left, box.bottom - box.top
            x, y = box.left + w // 2, box.top + h // 2
            on_screen = area["left"] <= x < area["left"] + area["width"] and \
                area["top"] <= y < area["top"] + area["height"]
            if kind and w > 0 and h > 0 and on_screen and (name or kind in NAMELESS):
                items.append(Item(kind, name, x, y, w, h))
        return items
