"""Clicks, drags and scrolls on a Mac without moving the person's pointer.

A click asks the control itself to act, through Accessibility. Scrolling is sent to the app alone, which
the real pointer does not follow. For anything else, and when that does not work, the methods return False
and hands.py borrows the real pointer for an instant. Clicks are not sent to the app alone, because an app
can ignore those without a sign.
"""
import os
import time

import ApplicationServices as AS
import Quartz as Q

from .hands import FLAGS_OF, parse_combo
from .mac_input import MARK

FIELDS = {"AXTextField", "AXSearchField", "AXComboBox"}
PRESSED = {"AXButton", "AXLink", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXMenuButton", "AXMenuItem",
           "AXMenuBarItem", "AXDisclosureTriangle", "AXDockItem", "AXTab", "AXTabButton", "AXSwitch"}
# Looking for something to press stops here: these hold many things, so pressing them would be a guess.
HOLDERS = {"AXWindow", "AXWebArea", "AXScrollArea", "AXTable", "AXOutline", "AXList", "AXApplication", "AXTextArea",
           "AXSheet", "AXMenuBar", "AXMenu"}
CANNOT_COMPLETE = -25204  # the app was busy, for instance with the dialog that the press opened
MENU_LAYER = 24
UNDER, HANDLES = 91, 92   # event fields: the window under the pointer, and the one that takes the event


class Pointer:
    def __init__(self):
        self.pid = None            # the app being worked in
        self._front = None         # the app last seen in front
        self.person_at = 0.0       # when the person last clicked or typed

    # Which app the work is in
    @staticmethod
    def _windows() -> list[dict]:
        found = Q.CGWindowListCopyWindowInfo(
            Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID) or []
        return [w for w in found if w["kCGWindowOwnerPID"] != os.getpid() and w.get("kCGWindowAlpha", 1) > 0]

    def front(self) -> int | None:
        return next((int(w["kCGWindowOwnerPID"]) for w in self._windows() if w["kCGWindowLayer"] == 0), None)

    def begin(self):
        self.pid = self._front = self.front()

    def app(self) -> int | None:
        """The app being worked in. It follows a new front app, unless the person brought that one forward."""
        before, self._front = self._front, self.front()
        ours = self._front != before and time.monotonic() - self.person_at > 1
        if self._front is not None and (ours or self.pid is None or not self._runs(self.pid)):
            self.pid = self._front
        return self.pid

    @staticmethod
    def _runs(pid) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            pass
        return True

    def focus(self):
        """Typing goes to the front app, so make that the one being worked in."""
        pid = self.app()
        ours = self._keys_go_to() == os.getpid()  # front() looks past our own windows, so it can't tell
        if pid is None or self.front() == pid and not ours and self._ready(pid):
            return
        if ours:
            self._let_go(pid)
        AS.AXUIElementSetAttributeValue(AS.AXUIElementCreateApplication(pid), "AXFrontmost", True)
        end = time.monotonic() + 0.6
        while (self.front() != pid or ours and self._keys_go_to() != pid) and time.monotonic() < end:
            time.sleep(0.02)
        if self.front() != pid or ours and self._keys_go_to() in (None, os.getpid()):
            raise ValueError("the app being worked in did not come to the front, so nothing was typed")

    def _ready(self, pid: int) -> bool:
        """Whether the app in front takes the keyboard. It can have its window on top without that. Then this asks for it, and
        gives up only if the app itself says that it is not the active one, as some apps never say who has the keyboard."""
        if self._keys_go_to() is not None:
            return True
        app, end = AS.AXUIElementCreateApplication(pid), time.monotonic() + 0.4

        def behind():
            return self._get(app, "AXFrontmost") not in (None, True)
        if behind():
            AS.AXUIElementSetAttributeValue(app, "AXFrontmost", True)
            while behind() and self._keys_go_to() is None:
                if time.monotonic() > end:
                    raise ValueError("the app in front does not take the keyboard, so nothing was typed. Click in it, then ask again")
                time.sleep(0.02)
        return True

    @classmethod
    def _keys_go_to(cls) -> int | None:
        """The app that has the keyboard, our own included. While that changes, there can be none."""
        app = cls._get(AS.AXUIElementCreateSystemWide(), "AXFocusedApplication")
        return AS.AXUIElementGetPid(app, None)[1] if app is not None else None

    @staticmethod
    def _let_go(pid: int):
        """Newer Macs bring another app forward only when the one in front, here our own, gives way to it."""
        from AppKit import NSApplication, NSRunningApplication
        target, own = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid), NSApplication.sharedApplication()
        if target is None:
            return
        if own.respondsToSelector_("yieldActivationToApplication:"):
            own.performSelectorOnMainThread_withObject_waitUntilDone_("yieldActivationToApplication:", target, False)
        own.performSelectorOnMainThread_withObject_waitUntilDone_("deactivate", None, False)
        time.sleep(0.05)
        target.activateWithOptions_(2)

    # What is at a point
    @staticmethod
    def _get(element, name):
        error, value = AS.AXUIElementCopyAttributeValue(element, name, None)
        return value if error == 0 else None

    def _hit(self, pid, x, y):
        app = AS.AXUIElementCreateApplication(pid)
        AS.AXUIElementSetMessagingTimeout(app, 0.4)
        error, element = AS.AXUIElementCopyElementAtPosition(app, x, y, None)
        return element if error == 0 else None

    def _at(self, x, y):
        """The app, window and element that a click there would reach. Bars and menus lie above windows."""
        for w in self._windows():
            b = w["kCGWindowBounds"]
            if not (b["X"] <= x < b["X"] + b["Width"] and b["Y"] <= y < b["Y"] + b["Height"]):
                continue
            pid, layer = int(w["kCGWindowOwnerPID"]), w["kCGWindowLayer"]
            if layer == 0:
                return pid, w, self._hit(pid, x, y)
            # Some system windows span the screen and are empty here, so only an element counts. The menu
            # bar is drawn by the system, but its menus belong to the front app.
            menu_bar = w.get("kCGWindowOwnerName") == "Window Server"
            if menu_bar and layer != MENU_LAYER:
                continue  # the system keeps invisible windows over the whole screen
            for owner in ((self.front(), pid) if menu_bar else (pid,)):
                element = self._hit(owner, x, y) if owner else None
                if element is not None and self._get(element, "AXRole") not in (None, "AXApplication", "AXWindow"):
                    return owner, w, element
        return None, None, None

    @staticmethod
    def _regular(pid) -> bool:
        """An app with windows of its own, not a helper that draws another app's dialogs."""
        from AppKit import NSRunningApplication
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        return app is not None and app.activationPolicy() == 0

    # Acting
    def click(self, x, y, button="left", count=1, hold="", control=False) -> bool:
        """control says that the target is a control of the app being worked in, not just text on the screen."""
        pid, window, element = self._at(x, y)
        if pid is None:
            return False
        if window["kCGWindowLayer"] == 0 and pid != self.pid and self._regular(pid):
            if control and self.pid is not None:
                raise ValueError("another window covers it")
            self.pid = pid  # the work moves to this app
        if button == "left" and count == 1 and not hold and element is not None and self._press(element):
            return True
        self._forward(pid, window, element, x, y)
        return False

    def _forward(self, pid, window, element, x, y):
        """The first click in a window that is not in use only brings it forward, so do that first."""
        if window["kCGWindowLayer"] != 0 or pid != self.pid:
            return
        came = self.front() != pid
        self.focus()
        own = self._get(element, "AXWindow") if element is not None else None
        if own is not None and self._get(own, "AXMain") is False:
            AS.AXUIElementPerformAction(own, "AXRaise")
            AS.AXUIElementSetAttributeValue(own, "AXMain", True)
            came = True
        if came:
            time.sleep(0.08)  # the app hears of it a little later than everyone else
            if (now := self._at(x, y)[1]) is None or now["kCGWindowNumber"] != window["kCGWindowNumber"]:
                raise ValueError("something else came up at that place")

    @staticmethod
    def held() -> bool:
        """Whether the person is holding a mouse button, as in a drag of their own."""
        return any(Q.CGEventSourceButtonState(Q.kCGEventSourceStateHIDSystemState, b) for b in (0, 1, 2))

    def _press(self, element) -> bool:
        for _ in range(5):
            role = self._get(element, "AXRole")
            if role in FIELDS:
                if (window := self._get(element, "AXWindow")) is not None:
                    AS.AXUIElementPerformAction(window, "AXRaise")
                AS.AXUIElementSetAttributeValue(element, "AXFocused", True)
                end = time.monotonic() + 0.1  # some apps take a moment to say so
                while not (focused := self._get(element, "AXFocused")) and time.monotonic() < end:
                    time.sleep(0.01)
                return bool(focused)
            if role is None or role in HOLDERS:
                return False
            error, actions = AS.AXUIElementCopyActionNames(element, None)
            if role in PRESSED and error == 0 and actions and "AXPress" in actions:
                if self._get(element, "AXEnabled") is False:
                    raise ValueError("that control is greyed out")
                AS.AXUIElementSetMessagingTimeout(element, 0.5)
                # Without an answer the press may well have worked, and pressing twice would be worse.
                return AS.AXUIElementPerformAction(element, "AXPress") in (0, CANNOT_COMPLETE)
            element = self._get(element, "AXParent")
            if element is None:
                return False
        return False

    @staticmethod
    def _post(pid, window, event, x, y):
        Q.CGEventSetLocation(event, (x, y))
        for field in (UNDER, HANDLES):
            Q.CGEventSetIntegerValueField(event, field, int(window["kCGWindowNumber"]))
        Q.CGEventSetIntegerValueField(event, Q.kCGEventSourceUserData, MARK)
        Q.CGEventPostToPid(pid, event)

    def _event(self, window, kind, x, y, count=1, flags=0):
        from AppKit import NSEvent
        b = window["kCGWindowBounds"]
        # Made as an app event first, because that ties it to the window.
        return NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_(
            kind, (x - b["X"], b["Height"] - (y - b["Y"])), flags, time.clock_gettime(time.CLOCK_UPTIME_RAW),
            int(window["kCGWindowNumber"]), None, 0, count, 1.0).CGEvent()

    def _mouse(self, pid, window, x, y, button, count, hold):
        """A click sent to the app alone. Used only by the self-test, to learn where it works."""
        down, up, number = {"left": (1, 2, 0), "right": (3, 4, 1), "middle": (25, 26, 2)}[button]
        flags = 0
        for key in parse_combo(hold) if hold else ():
            flags |= FLAGS_OF(key)
        self._post(pid, window, self._event(window, 5, x, y, 0, flags), x, y)
        time.sleep(0.012)
        for n in range(1, count + 1):
            for kind in (down, up):
                event = self._event(window, kind, x, y, n, flags)
                Q.CGEventSetIntegerValueField(event, Q.kCGMouseEventButtonNumber, number)
                self._post(pid, window, event, x, y)
                time.sleep(0.012)

    def drag(self, x, y) -> bool:
        """Only a real pointer can drag, so this just gets the window ready for it."""
        pid, window, element = self._at(x, y)
        if pid is not None:
            if window["kCGWindowLayer"] == 0 and self._regular(pid):
                self.pid = pid
            self._forward(pid, window, element, x, y)
        return False

    def middle(self) -> tuple[int, int] | None:
        """The middle of the front window of the app being worked in, to scroll at when no place was given."""
        pid = self.app()
        for w in self._windows():
            if w["kCGWindowLayer"] == 0 and w["kCGWindowOwnerPID"] == pid:
                b = w["kCGWindowBounds"]
                return round(b["X"] + b["Width"] / 2), round(b["Y"] + b["Height"] / 2)
        return None

    def move(self, x, y) -> bool:
        """Tells the app that a pointer is there, for menus and tips that open on hovering."""
        pid, window, _ = self._at(x, y)
        if pid is None:
            return False
        self._post(pid, window, self._event(window, 5, x, y, 0), x, y)
        return True

    def scroll(self, x, y, dx, dy) -> bool:
        """One notch."""
        pid, window, _ = self._at(x, y)
        if pid is None:
            return False
        self._post(pid, window, Q.CGEventCreateScrollWheelEvent(
            None, Q.kCGScrollEventUnitLine, 2, int(dy) * 3, int(-dx) * 3), x, y)
        return True
