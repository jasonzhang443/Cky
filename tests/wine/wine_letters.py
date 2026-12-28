"""Under Wine: how many backspaces delete a word in a Windows text box? Run: bash tests/wine/wine.sh 'Z:\\...\\tests\\wine\\wine_letters.py'"""
import ctypes
from ctypes import wintypes

from cky.dictation import letters

u = ctypes.WinDLL("user32")
u.CreateWindowExW.restype = wintypes.HWND
u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4,
                              wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
for name, text in (("Hindi", "नमस्ते"), ("Thai", "ที่นี่"), ("Hebrew", "שָׁלוֹם"), ("Arabic", "مَرْحَبًا"), ("Accents", "café")):
    box = u.CreateWindowExW(0, "EDIT", "keep" + text, 0x4, 0, 0, 300, 100, None, None, None, None)
    u.SendMessageW(box, 0xB1, 99, 99)  # the cursor at the end
    for _ in range(letters(text)):
        u.SendMessageW(box, 0x102, 8, 0)
    left = ctypes.create_unicode_buffer(100)
    u.GetWindowTextW(wintypes.HWND(box), left, 100)
    print("PASS" if left.value == "keep" else "FAIL", name, ascii(left.value), flush=True)
