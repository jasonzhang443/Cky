"""Finds the open windows on Windows and brings one to the front."""
import ctypes
import os
import time
from ctypes import wintypes
from pathlib import PureWindowsPath

TOOL_WINDOW, EX_STYLE, CLOAKED, RESTORE, ALT, KEY_UP = 0x80, -20, 14, 9, 0x12, 2


def _api():
    # A copy of its own, so these settings do not reach other code that uses the shared one.
    user32 = ctypes.WinDLL("user32")
    # Window handles are pointers, so say so instead of letting ctypes pass them as plain numbers.
    for name in ("IsWindowVisible", "IsIconic", "SetForegroundWindow", "GetWindowTextLengthW", "BringWindowToTop"):
        getattr(user32, name).argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    return user32


def _program(process: int) -> str:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    handle = kernel32.OpenProcess(0x1000, False, process)  # may only ask for its name
    if not handle:
        return ""
    path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
    found = kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    return PureWindowsPath(path.value).stem if found else ""


def open_windows() -> list[tuple[str, str, int]]:
    """Title, program name and handle of each window a person could switch to, front one first."""
    user32, out = _api(), []
    cloaked = ctypes.WinDLL("dwmapi").DwmGetWindowAttribute
    cloaked.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(window, _):
        title, owner, hidden = ctypes.create_unicode_buffer(300), wintypes.DWORD(), wintypes.DWORD()
        if user32.IsWindowVisible(window) and user32.GetWindowTextLengthW(window) \
                and not user32.GetWindowLongW(window, EX_STYLE) & TOOL_WINDOW:
            cloaked(window, CLOAKED, ctypes.byref(hidden), ctypes.sizeof(hidden))
            user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
            if not hidden.value and owner.value != os.getpid():
                user32.GetWindowTextW(window, title, 300)
                out.append((title.value, _program(owner.value), window))
        return True
    user32.EnumWindows(visit, 0)
    return out


def bring_to_front(window: int) -> bool:
    user32 = _api()
    user32.GetForegroundWindow.restype = wintypes.HWND
    if user32.IsIconic(window):
        user32.ShowWindow(window, RESTORE)
    # Windows refuses this to a program in the background, unless it shares its input with the front window.
    me, front = ctypes.WinDLL("kernel32").GetCurrentThreadId(), user32.GetForegroundWindow()
    other = user32.GetWindowThreadProcessId(front, None) if front else 0
    joined = bool(other and other != me and user32.AttachThreadInput(me, other, True))
    try:
        user32.SetForegroundWindow(window)
        user32.BringWindowToTop(window)
    finally:
        if joined:
            user32.AttachThreadInput(me, other, False)
    if _in_front(user32, window):
        return True
    # The other known way: it is also allowed while Alt is down.
    user32.keybd_event(ALT, 0, 0, 0)
    try:
        user32.SetForegroundWindow(window)
    finally:
        user32.keybd_event(ALT, 0, KEY_UP, 0)
    return _in_front(user32, window)


def _in_front(user32, window: int) -> bool:
    for _ in range(20):
        if user32.GetForegroundWindow() == window:
            return True
        time.sleep(0.01)
    return False


def takes_lines() -> bool:
    """Whether Shift+Enter adds a line where the keyboard is now. In a Windows text box for one line, or one in a dialog
    whose button answers to Enter, it would press that button instead. Boxes that apps draw themselves can't be asked."""
    user32, focus = _api(), _Focus()
    focus.size = ctypes.sizeof(focus)
    user32.GetAncestor.restype = user32.GetParent.restype = wintypes.HWND
    user32.GetAncestor.argtypes, user32.GetParent.argtypes = [wintypes.HWND, wintypes.UINT], [wintypes.HWND]
    if not user32.GetGUIThreadInfo(0, ctypes.byref(focus)) or not focus.focus:
        return True

    def kind(window):
        name = ctypes.create_unicode_buffer(100)
        user32.GetClassNameW(wintypes.HWND(window), name, 100)
        return name.value.lower()
    name = kind(focus.focus)
    if "edit" not in name:
        return True
    style = user32.GetWindowLongW(focus.focus, -16)
    if not style & 0x4:  # not ES_MULTILINE
        return False
    if style & 0x1000:  # ES_WANTRETURN
        return True
    above, dialog = focus.focus, name.startswith("windowsforms")
    while above and not dialog:
        above = user32.GetParent(above)
        dialog = bool(above) and kind(above) == "#32770"
    return not dialog


class _Focus(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD),
                *((n, wintypes.HWND) for n in ("active", "focus", "capture", "menu", "moving", "caret")), ("at", wintypes.RECT)]
