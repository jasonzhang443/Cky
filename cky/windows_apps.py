"""Finds the open windows on Windows and brings one to the front."""
import ctypes
import functools
import os
import time
from ctypes import wintypes
from pathlib import PureWindowsPath

TOOL_WINDOW, EX_STYLE, CLOAKED, RESTORE, ALT, KEY_UP = 0x80, -20, 14, 9, 0x12, 2
NO_KEY = 0xE8  # a key number that no keyboard uses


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


@functools.lru_cache
def _shared():
    user32 = _api()
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32


def press_nothing():
    """Lets go of a key that does not exist. It does nothing, but whoever listens to the keyboard hears it."""
    _shared().keybd_event(NO_KEY, 0, KEY_UP, 0)


class _Key(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("gap", wintypes.DWORD), ("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("extra", ctypes.c_size_t), ("room", ctypes.c_ubyte * 8)]  # as long as the one for a mouse, which Windows asks for


def type_wide(char: str):
    """Types a character that Windows writes in two halves, such as most emoji. Each half is a key of its own, let go
    before the next one, as for any two letters. An app that gets both presses first may lose one."""
    units = char.encode("utf-16-le")
    halves = [int.from_bytes(units[n:n + 2], "little") for n in range(0, len(units), 2)]
    keys = [_Key(1, 0, 0, half, 0x4 | up) for half in halves for up in (0, KEY_UP)]  # 0x4: the character itself, not a key
    user32 = _shared()
    if user32.SendInput(len(keys), (_Key * len(keys))(*keys), ctypes.sizeof(_Key)) != len(keys):
        raise ValueError("Windows did not let me type here")


def _trust(process) -> int | None:
    """How far Windows trusts a program: more for one that runs as administrator. None if it won't say."""
    advapi32, kernel32 = ctypes.WinDLL("advapi32"), ctypes.WinDLL("kernel32")
    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD)]
    advapi32.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
    advapi32.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
    advapi32.GetSidSubAuthority.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    advapi32.GetSidSubAuthority.restype = ctypes.POINTER(wintypes.DWORD)
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    token, size, label = wintypes.HANDLE(), wintypes.DWORD(), (ctypes.c_void_p * 32)()
    if not advapi32.OpenProcessToken(process, 8, ctypes.byref(token)):  # 8: only to read about it
        return None
    try:
        if not advapi32.GetTokenInformation(token, 25, label, ctypes.sizeof(label), ctypes.byref(size)):
            return None
        return advapi32.GetSidSubAuthority(label[0], advapi32.GetSidSubAuthorityCount(label[0])[0] - 1)[0]
    finally:
        kernel32.CloseHandle(token)


@functools.lru_cache(maxsize=1)
def _is_above_us(window: int) -> bool:
    kernel32, owner = ctypes.WinDLL("kernel32"), wintypes.DWORD()
    kernel32.OpenProcess.restype = kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _shared().GetWindowThreadProcessId(window, ctypes.byref(owner))
    if owner.value == os.getpid():
        return False
    ours, process = _trust(kernel32.GetCurrentProcess()), kernel32.OpenProcess(0x1000, False, owner.value)
    if not process:
        return bool(_shared().IsWindow(window))  # not when it has only just closed
    theirs = _trust(process)
    kernel32.CloseHandle(process)
    return ours is not None and (theirs is None or theirs > ours)


def front_is_above_us() -> bool:
    """Whether the front window belongs to a program with more rights than ours. Windows hides its keys from us."""
    window = _shared().GetForegroundWindow()
    return bool(window) and _is_above_us(window)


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


def settings_window() -> int | None:
    """The window of the computer's settings, whatever language its title is in."""
    user32, owner = _api(), wintypes.DWORD()
    user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowExW.restype = wintypes.HWND
    for _, program, window in open_windows():
        if program.lower() == "applicationframehost":  # it holds the windows of several apps, each with its own inside
            inside = user32.FindWindowExW(window, None, "Windows.UI.Core.CoreWindow", None)
            user32.GetWindowThreadProcessId(inside, ctypes.byref(owner))
            program = _program(owner.value) if inside else ""
        if program.lower() == "systemsettings":
            return window
    return None


def settings_to_front(stopped=lambda: False, wait_s: float = 4) -> bool:
    """Windows can open the settings behind the other windows, when a program in the background asks for them."""
    end = time.monotonic() + wait_s
    while time.monotonic() < end and not stopped():
        if window := settings_window():
            return _shared().GetForegroundWindow() == window or bring_to_front(window)
        time.sleep(0.05)
    return False


def ask_to_close(window: int) -> None:
    """What the cross in its corner does."""
    user32 = _api()
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW(window, 0x10, 0, 0)


def minimize(window: int) -> None:
    _api().ShowWindow(window, 6)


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
