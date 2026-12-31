"""Moves windows on a Mac, through Accessibility."""
import os
import time

import ApplicationServices as AS
import Quartz as Q
from AppKit import NSScreen, NSWorkspace

STILL_S = 1.5  # how long a window takes at most to leave full screen


class Mover:
    @staticmethod
    def _get(element, name):
        error, value = AS.AXUIElementCopyAttributeValue(element, name, None)
        return value if error == 0 else None

    def find(self, target, apps, app):
        """The window, and the app that it belongs to."""
        if target:
            path = apps.find(target)
            app = next((int(a.processIdentifier()) for a in NSWorkspace.sharedWorkspace().runningApplications()
                        if a.bundleURL() is not None and path and os.path.realpath(a.bundleURL().path()) == os.path.realpath(path)), None)
            if app is None:
                return None
        element = AS.AXUIElementCreateApplication(app) if app else self._get(AS.AXUIElementCreateSystemWide(), "AXFocusedApplication")
        if element is None or AS.AXUIElementGetPid(element, None)[1] == os.getpid():
            return None
        AS.AXUIElementSetMessagingTimeout(element, 1.0)
        window = self._get(element, "AXFocusedWindow") or self._get(element, "AXMainWindow") or next(iter(self._get(element, "AXWindows") or []), None)
        return None if window is None else (window, element)

    def place(self, window) -> tuple:
        at, size = self._get(window[0], "AXPosition"), self._get(window[0], "AXSize")
        if at is None or size is None:
            raise ValueError("that window does not say where it is")
        (_, point), (_, box) = (AS.AXValueGetValue(at, AS.kAXValueCGPointType, None), AS.AXValueGetValue(size, AS.kAXValueCGSizeType, None))
        return round(point.x), round(point.y), round(box.width), round(box.height)

    def state(self, window) -> bool:
        return bool(self._get(window[0], "AXFullScreen"))

    def room(self, window) -> tuple:
        """The free part of the screen that the window is on. There, up is more; for windows, down is more."""
        x, y, w, h = self.place(window)

        def shared(box):
            return max(0, min(x + w, box[0] + box[2]) - max(x, box[0])) * max(0, min(y + h, box[1] + box[3]) - max(y, box[1]))
        return max(self.rooms(), key=shared)

    @staticmethod
    def rooms() -> list[tuple]:
        """The free part of every screen."""
        screens = NSScreen.screens()
        top = screens[0].frame().size.height
        return [tuple(round(v) for v in (f.origin.x, top - f.origin.y - f.size.height, f.size.width, f.size.height))
                for s in screens for f in (s.visibleFrame(),)]

    def put(self, window, place, full=False):
        element, app = window
        if full:
            AS.AXUIElementSetAttributeValue(element, "AXFullScreen", True)
            return
        if self.state(window):
            AS.AXUIElementSetAttributeValue(element, "AXFullScreen", False)
            end = time.monotonic() + STILL_S
            while time.monotonic() < end:
                time.sleep(0.1)
            if self.state(window):
                raise ValueError("that window does not leave full screen")
        point = AS.AXValueCreate(AS.kAXValueCGPointType, Q.CGPointMake(place[0], place[1]))
        size = AS.AXValueCreate(AS.kAXValueCGSizeType, Q.CGSizeMake(place[2], place[3]))
        # With this on, browsers glide to a new place, and end up in the wrong one when the size changes meanwhile.
        glides = bool(self._get(app, "AXEnhancedUserInterface"))
        if glides:
            AS.AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface", False)
        try:
            # The size first, or it may not fit at the new place, and again, because it may not have fitted at the old one.
            AS.AXUIElementSetAttributeValue(element, "AXSize", size)
            error = AS.AXUIElementSetAttributeValue(element, "AXPosition", point)
            AS.AXUIElementSetAttributeValue(element, "AXSize", size)
        finally:
            if glides:
                AS.AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface", True)
        if error:
            raise ValueError("macOS did not let that window be moved")
