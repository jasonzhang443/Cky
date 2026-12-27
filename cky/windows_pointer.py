"""Clicks and scrolls on Windows without moving the person's pointer.

A click asks the control itself to act, through UI Automation. Scrolling is sent to the window under our own
pointer. For anything else, and when that does not work, the methods return False and hands.py borrows the
real pointer for an instant.
"""
import ctypes
import os
import threading
import time
from ctypes import wintypes

from .windows_apps import CLOAKED, EX_STYLE, TOOL_WINDOW, _api, bring_to_front

INVOKE, EXPAND, SELECT, TOGGLE = 10000, 10005, 10010, 10015  # ways in which a control can be told to act
FIELD = 50004
# What a click does to each kind of control, the first way it offers. Rows, cells and tree items are left to a real
# click, because asking those to act can open what a click would only select.
PRESSED = {50000: (INVOKE, TOGGLE, EXPAND), 50002: (TOGGLE, INVOKE), 50003: (EXPAND,), 50005: (INVOKE,),
           50011: (EXPAND, INVOKE, TOGGLE), 50013: (SELECT, INVOKE), 50019: (SELECT, INVOKE), 50031: (INVOKE,)}
# Looking for something to press goes up only through these, which just decorate what they are in.
DECORATION = {50006, 50020, 50026}  # image, text, group
LEAF, EXPANDED = 3, 1
NO_ANSWER = {-2146233083, -2147220991}  # too slow (0x80131505), or gone after the press, like a dialog that closed itself
WHEEL, WHEEL_SIDEWAYS, MOVED, NOTCH = 0x20A, 0x20E, 0x200, 120
ROOT, NEXT = 2, 2


class Pointer:
    """The app being worked in is known by its window here, not by its process as on a Mac."""

    def __init__(self):
        self.window = None         # the window being worked in
        self._front = None         # the window last seen in front
        self.person_at = 0.0       # when the person last clicked or typed
        self._mine = threading.local()
        self.user32 = u = _api()
        for name in ("GetForegroundWindow", "GetAncestor", "GetWindow", "GetTopWindow", "WindowFromPoint"):
            getattr(u, name).restype = wintypes.HWND
        u.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        u.GetTopWindow.argtypes = u.IsWindow.argtypes = [wintypes.HWND]
        u.WindowFromPoint.argtypes = [wintypes.POINT]
        u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self._cloaked = ctypes.WinDLL("dwmapi").DwmGetWindowAttribute
        self._cloaked.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

    # Which window the work is in
    def _process(self, window) -> int:
        owner = wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
        return owner.value

    def _box(self, window) -> wintypes.RECT:
        box = wintypes.RECT()
        self.user32.GetWindowRect(window, ctypes.byref(box))
        return box

    def _showing(self, window) -> bool:
        """The Start menu and the like are only hidden when they close, so existing is not enough."""
        hidden = wintypes.DWORD()
        self._cloaked(window, CLOAKED, ctypes.byref(hidden), ctypes.sizeof(hidden))
        return bool(self.user32.IsWindow(window) and self.user32.IsWindowVisible(window) and not hidden.value)

    def _regular(self, window) -> bool:
        """A window of an app, not a menu, a tip or the taskbar."""
        return bool(self.user32.GetWindowTextLengthW(window)
                    and not self.user32.GetWindowLongW(window, EX_STYLE) & TOOL_WINDOW)

    def front(self) -> int | None:
        window = self.user32.GetForegroundWindow()
        if window and self._process(window) != os.getpid():
            return window
        # The person is in our own bar, so take the first window behind it.
        window = self.user32.GetTopWindow(None)
        while window:
            if self._process(window) != os.getpid() and self._showing(window) and self._regular(window):
                return window
            window = self.user32.GetWindow(window, NEXT)
        return None

    def begin(self):
        self.window = self._front = self.front()

    def app(self) -> int | None:
        """The window being worked in. It follows a new front window, unless the person brought that one forward."""
        before, self._front = self._front, self.front()
        ours = self._front != before and time.monotonic() - self.person_at > 1
        if self._front is not None and (ours or self.window is None or not self._showing(self.window)):
            self.window = self._front
        return self.window

    def focus(self):
        """Typing goes to the front window, so make that the one being worked in."""
        window = self.app()
        if window is None or self.user32.GetForegroundWindow() == window:
            return
        if not bring_to_front(window):
            raise ValueError("the window being worked in did not come to the front, so nothing was typed")
        self._front = window

    # What is at a point
    def _under(self, x, y) -> tuple[int | None, int | None]:
        """The window that a click there would reach, and the part of it. None for our own."""
        part = self.user32.WindowFromPoint(wintypes.POINT(round(x), round(y)))
        whole = self.user32.GetAncestor(part, ROOT) if part else None
        return (whole, part) if whole and self._process(whole) != os.getpid() else (None, None)

    def _automation(self):
        """These objects belong to the thread that made them, so each thread gets its own."""
        if not hasattr(self._mine, "uia"):
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as api
            try:
                uia = comtypes.client.CreateObject(api.CUIAutomation8, interface=api.IUIAutomation2)
                uia.TransactionTimeout = 700  # a press that opens a dialog may not answer until that closes
            except comtypes.COMError:
                uia = comtypes.client.CreateObject(api.CUIAutomation, interface=api.IUIAutomation)
            self._mine.uia, self._mine.api, self._mine.error = uia, api, comtypes.COMError
        return self._mine

    # Acting
    def click(self, x, y, button="left", count=1, hold="", control=False) -> bool:
        """control says that the target is a control of the window being worked in, not just text on the screen."""
        window, _ = self._under(x, y)
        if window is None:
            return False
        if window != self.window and self._regular(window):
            if control and self.window is not None and self._process(window) != self._process(self.window):
                raise ValueError("another window covers it")
            self.window = window  # the work moves there
        return button == "left" and count == 1 and not hold and self._press(x, y)

    def _press(self, x, y) -> bool:
        try:
            mine = self._automation()
        except (OSError, AssertionError, ImportError):  # comtypes checks for the system's file with an assert
            return False
        try:
            element = mine.uia.ElementFromPoint(wintypes.POINT(round(x), round(y)))
            for _ in range(4):
                if not element:
                    return False
                kind = element.CurrentControlType
                if kind == FIELD or kind in PRESSED:
                    break
                if kind not in DECORATION:
                    return False
                element = mine.uia.ControlViewWalker.GetParentElement(element)
            else:
                return False
            if not element.CurrentIsEnabled:
                raise ValueError("that control is greyed out")
            if kind == FIELD:
                self.focus()
                element.SetFocus()
                return bool(element.CurrentHasKeyboardFocus)
            act = next(filter(None, (self._way(mine, element, way) for way in PRESSED[kind])), None)
        except mine.error:
            return False  # nothing was pressed yet, so a real click is safe
        if act is None:
            return False
        try:
            act()
        except mine.error as e:
            # Without an answer the press may well have worked, and pressing twice would be worse.
            return e.hresult in NO_ANSWER
        return True

    @staticmethod
    def _way(mine, element, way):
        """The call that makes the control act in this way, if it can."""
        found, api = element.GetCurrentPattern(way), mine.api
        if not found:
            return None
        if way == INVOKE:
            return found.QueryInterface(api.IUIAutomationInvokePattern).Invoke
        if way == TOGGLE:
            return found.QueryInterface(api.IUIAutomationTogglePattern).Toggle
        if way == SELECT:
            return found.QueryInterface(api.IUIAutomationSelectionItemPattern).Select
        opener = found.QueryInterface(api.IUIAutomationExpandCollapsePattern)
        state = opener.CurrentExpandCollapseState
        return None if state == LEAF else opener.Collapse if state == EXPANDED else opener.Expand

    def held(self) -> bool:
        """Whether the person is holding a mouse button, as in a drag of their own."""
        return any(self.user32.GetAsyncKeyState(b) & 0x8000 for b in (1, 2, 4))

    def drag(self, x, y) -> bool:
        """Only a real pointer can drag."""
        window, _ = self._under(x, y)
        if window is not None and self._regular(window):
            self.window = window
        return False

    def middle(self) -> tuple[int, int] | None:
        """The middle of the window being worked in, to scroll at when no place was given."""
        window = self.app()
        if window is None:
            return None
        box = self._box(window)
        return (box.left + box.right) // 2, (box.top + box.bottom) // 2

    @staticmethod
    def _pair(x, y) -> int:
        return (round(y) & 0xFFFF) << 16 | round(x) & 0xFFFF

    def move(self, x, y) -> bool:
        """Tells the window that a pointer is there, for menus and tips that open on hovering."""
        _, part = self._under(x, y)
        if part is None:
            return False
        at = wintypes.POINT(round(x), round(y))
        self.user32.ScreenToClient(part, ctypes.byref(at))
        return bool(self.user32.PostMessageW(part, MOVED, 0, self._pair(at.x, at.y)))

    def scroll(self, x, y, dx, dy) -> bool:
        """One notch."""
        _, part = self._under(x, y)
        if part is None:
            return False
        message, turn = (WHEEL, dy) if dy else (WHEEL_SIDEWAYS, dx)
        return bool(self.user32.PostMessageW(part, message, (turn * NOTCH & 0xFFFF) << 16, self._pair(x, y)))
