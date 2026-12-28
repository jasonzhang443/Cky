"""Under Wine: "new line" in Windows text boxes. Run: bash tests/wine/wine.sh 'Z:\\...\\tests\\wine\\wine_lines.py'

A dialog with a default button, as Windows programs have them. Shift+Enter must add a line, or not be pressed at all.
"""
import ctypes
import threading
import time
from ctypes import wintypes

from cky.hands import Hands
from cky.windows_apps import takes_lines

u = ctypes.WinDLL("user32")
u.CreateWindowExW.restype = wintypes.HWND
u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4,
                              wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u.SetFocus.argtypes = u.SetForegroundWindow.argtypes = [wintypes.HWND]
u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.IsDialogMessageW.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.MSG)]
u.GetDlgItem.restype = wintypes.HWND
VISIBLE, CHILD, TAB = 0x10000000, 0x40000000, 0x10000


def box(style):
    """What Shift+Enter does in a box of this style: (whether we would press it, the text, whether the button was pressed)."""
    got, ready = {}, threading.Event()

    def run():
        dialog = u.CreateWindowExW(0, "#32770", "Box", VISIBLE | 0xCF0000, 100, 100, 500, 300, None, None, None, None)
        edit = u.CreateWindowExW(0, "EDIT", "", VISIBLE | CHILD | TAB | style, 10, 10, 400, 100, dialog, 5, None, None)
        u.CreateWindowExW(0, "BUTTON", "Send", VISIBLE | CHILD | TAB | 1, 10, 150, 100, 30, dialog, 1, None, None)
        pressed = []
        proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, proc]
        u.SetWindowLongPtrW.restype = ctypes.c_void_p
        u.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.CallWindowProcW.restype = ctypes.c_ssize_t

        def listen(window, message, w, l):  # noqa: E741
            if message == 0x111 and w & 0xFFFF == 1:
                pressed.append(1)
                return 0
            return u.CallWindowProcW(old, window, message, w, l)
        keep = proc(listen)
        old = u.SetWindowLongPtrW(dialog, -4, keep)
        u.SetForegroundWindow(dialog)
        u.SetFocus(edit)
        ready.set()
        message, end = wintypes.MSG(), time.monotonic() + 3
        while time.monotonic() < end:
            while u.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                if not u.IsDialogMessageW(dialog, ctypes.byref(message)):
                    u.TranslateMessage(ctypes.byref(message))
                    u.DispatchMessageW(ctypes.byref(message))
            time.sleep(0.005)
        text = ctypes.create_unicode_buffer(200)
        u.GetWindowTextW(edit, text, 200)
        got.update(text=text.value, pressed=bool(pressed))
        u.DestroyWindow(dialog)
    thread = threading.Thread(target=run)
    thread.start()
    ready.wait()
    time.sleep(0.8)
    would, hands = takes_lines(), Hands()
    hands.type("one")
    hands.press("shift+enter")
    hands.type("two")
    thread.join()
    return would, got["text"], got["pressed"]


for name, style, want in (("one line", 0, False), ("lines, Enter for the button", 0x4, False), ("lines", 0x1004, True)):
    would, text, pressed = box(style)
    print("PASS" if would == want and pressed != want and ("\r\n" in text) == want else "FAIL",
          f"{name}: pressed there {would}, text {text!r}, button {pressed}", flush=True)
