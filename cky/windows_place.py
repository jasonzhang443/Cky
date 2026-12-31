"""Moves windows on Windows."""
import ctypes
import time
from ctypes import wintypes

from .apps import pick_window
from .windows_apps import _shared, open_windows

SEEN_EDGES, RESTORE, MAXIMIZE, STYLE, CAN_SIZE = 9, 9, 3, -16, 0x40000
NO_ORDER, NO_FOCUS, NEAREST = 0x4, 0x10, 2


class _Monitor(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("whole", wintypes.RECT), ("free", wintypes.RECT), ("flags", wintypes.DWORD)]


def _box(r) -> tuple[int, int, int, int]:
    return r.left, r.top, r.right - r.left, r.bottom - r.top


class Mover:
    def __init__(self):
        self.user32 = u = ctypes.WinDLL("user32")
        u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
        u.MonitorFromWindow.argtypes, u.MonitorFromWindow.restype = [wintypes.HWND, wintypes.DWORD], wintypes.HANDLE
        u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Monitor)]
        u.IsZoomed.argtypes = u.IsIconic.argtypes = [wintypes.HWND]
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        self.seen = ctypes.WinDLL("dwmapi").DwmGetWindowAttribute
        self.seen.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

    def find(self, target, apps, app):
        windows = open_windows()
        if target:
            return pick_window(windows, target)
        front = app or _shared().GetForegroundWindow()
        ours = [w for _, _, w in windows if not self.user32.IsIconic(w)]
        return front if front in ours else ours[0] if ours else None

    def _outer(self, window) -> tuple:
        r = wintypes.RECT()
        if not self.user32.GetWindowRect(window, ctypes.byref(r)):
            raise ValueError("that window is gone")
        return _box(r)

    def place(self, window) -> tuple:
        """What can be seen of it. Windows counts a see-through edge around a window as part of it."""
        r, outer = wintypes.RECT(), self._outer(window)
        if self.seen(window, SEEN_EDGES, ctypes.byref(r), ctypes.sizeof(r)) or r.right <= r.left:
            return outer
        return _box(r)

    def state(self, window) -> bool:
        return bool(self.user32.IsZoomed(window))

    def room(self, window) -> tuple:
        about = _Monitor()
        about.size = ctypes.sizeof(about)
        if not self.user32.GetMonitorInfoW(self.user32.MonitorFromWindow(window, NEAREST), ctypes.byref(about)):
            raise ValueError("Windows did not say how large the screen is")
        return _box(about.free)

    def rooms(self) -> list[tuple]:
        """The free part of every screen."""
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        def visit(monitor, _, __, ___):
            about = _Monitor()
            about.size = ctypes.sizeof(about)
            if self.user32.GetMonitorInfoW(monitor, ctypes.byref(about)):
                found.append(_box(about.free))
            return True
        self.user32.EnumDisplayMonitors(None, None, visit, 0)
        return found

    def put(self, window, place, maximized=False):
        if maximized:
            self.user32.ShowWindow(window, MAXIMIZE)
            return
        if self.user32.IsZoomed(window) or self.user32.IsIconic(window):
            self.user32.ShowWindow(window, RESTORE)
            time.sleep(0.05)
        x, y, w, h = place
        if not self.user32.GetWindowLongW(window, STYLE) & CAN_SIZE:  # it has one size only, so put it in the middle of the place
            _, _, wide, high = self.place(window)
            x, y, w, h = x + (w - wide) // 2, y + (h - high) // 2, wide, high
        for _ in range(2):  # moving to a screen with another scale changes the edges, so look again
            (ox, oy, ow, oh), (sx, sy, sw, sh) = self._outer(window), self.place(window)
            if not self.user32.SetWindowPos(window, None, x - (sx - ox), y - (sy - oy), w + ow - sw, h + oh - sh, NO_ORDER | NO_FOCUS):
                raise ValueError("Windows did not let that window be moved; it may belong to a program with more rights")
            if self.place(window) == (x, y, w, h):
                break
