"""Hands the keyboard back to the person's window after they type in the bar.

Without this, everything Cky types next would land in its own text box.
"""
import os
import sys


class Focus:
    def __init__(self, front=None, activate=None):
        self._front = front or getattr(self, f"_front_{sys.platform}", lambda: None)
        self._activate = activate or getattr(self, f"_activate_{sys.platform}", lambda window: None)
        self.last = None

    def remember(self):
        """Called a few times a second on the interface thread."""
        if (window := self._front()) is not None:
            self.last = window

    def give_back(self):
        if self.last is not None:
            self._activate(self.last)

    @staticmethod
    def _front_win32():
        import ctypes
        user32, owner = ctypes.windll.user32, ctypes.c_ulong()
        window = user32.GetForegroundWindow()
        user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
        return window if window and owner.value != os.getpid() else None

    @staticmethod
    def _activate_win32(window):
        import ctypes
        ctypes.windll.user32.SetForegroundWindow(window)

    @staticmethod
    def _front_darwin():
        from AppKit import NSWorkspace
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return app if app is not None and app.processIdentifier() != os.getpid() else None

    @staticmethod
    def _activate_darwin(app):
        app.activateWithOptions_(2)
