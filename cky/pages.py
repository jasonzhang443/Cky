"""Pages of the computer's own settings, by name: "Open the Bluetooth settings". Also the free space, and what is on the
clipboard. None of it needs Claude, and opening a page changes nothing."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .commands import CALLED, FILLER, plain

# What people call it, the page on a Mac, and the page on Windows. "" is the first page, and None means there is no such page.
PAGES = [(re.compile(names), mac, windows) for names, mac, windows in (
    (r"system|computer|mac|macbook|windows|pc", "", ""),
    (r"wi ?fi|wireless", "wifi-settings-extension", "network-wifi"),
    (r"bluetooth", "BluetoothSettings", "bluetooth"),
    (r"network|internet|ethernet", "Network-Settings.extension", "network-status"),
    (r"vpn", "NetworkExtensionSettingsUI.NESettingsUIExtension", "network-vpn"),
    (r"displays?|screen|monitor|resolution|brightness", "Displays-Settings.extension", "display"),
    (r"night ?(?:light|shift)", "Displays-Settings.extension?nightShiftSection", "nightlight"),
    (r"sound|audio|speakers?|volume|microphone", "Sound-Settings.extension", "sound"),
    (r"notifications?", "Notifications-Settings.extension", "notifications"),
    (r"focus|do not disturb", "Focus-Settings.extension", "quiethours"),
    (r"battery", "Battery-Settings.extension", "batterysaver"),
    (r"power|sleep|energy", "Battery-Settings.extension", "powersleep"),
    (r"lock ?screen", "Lock-Screen-Settings.extension", "lockscreen"),
    (r"storage|disk", "settings.Storage", "storagesense"),
    (r"(?:software |system |windows |mac ?os )?updates?", "Software-Update-Settings.extension", "windowsupdate"),
    (r"wallpaper|(?:desktop )?background", "Wallpaper-Settings.extension", "personalization-background"),
    (r"appearance|dark mode|colou?rs?|themes?", "Appearance-Settings.extension", "colors"),
    (r"dock|task ?bar", "Desktop-Settings.extension", "taskbar"),
    (r"keyboard|typing", "Keyboard-Settings.extension", "typing"),
    (r"mouse|cursor", "Mouse-Settings.extension", "mousetouchpad"),
    (r"track ?pad|touch ?pad", "Trackpad-Settings.extension", "devices-touchpad"),
    (r"printers?|scanners?|printers? and scanners?", "Print-Scan-Settings.extension", "printers"),
    (r"language|region|language and region", "Localization-Settings.extension", "regionlanguage"),
    (r"(?:date|time|clock)(?: and time| and date)?|time ?zone", "Date-Time-Settings.extension", "dateandtime"),
    (r"accessibility|ease of access", "Accessibility-Settings.extension", "easeofaccess"),
    (r"privacy(?: and security)?|security", "settings.PrivacySecurity.extension", "privacy"),
    (r"users?|accounts?|users and groups", "Users-Groups-Settings.extension", "yourinfo"),
    (r"(?:apps|applications)|installed apps", None, "appsfeatures"),
    (r"default apps|default browser", "Desktop-Settings.extension", "defaultapps"),
    (r"start ?up(?: apps)?|login items", "LoginItems-Settings.extension", "startupapps"))]
# Websites and apps have pages with these names too, so the computer's own have to be called that.
SHARED = re.compile(r"notifications?|privacy.*|security|users?.*|accounts?|language.*|region|accessibility|appearance|colou?rs?|themes?|dark mode|apps|applications|date.*|time.*|focus|typing")
OURS = re.compile(r"(?:(?:computer|mac|macbook|windows|system|pc|laptop)s?) (?=\w)")
OPEN = re.compile(r"(?:open|show|go to|take me to|bring up|launch)(?: up)?(?: me)? (?:the |my )?(?:(?P<a>.+?) (?:settings?|preferences|options)(?: page| window)?"
                  r"|settings? (?:for|of) (?:the |my )?(?P<b>.+))")
SPACE = re.compile(r"how much (?:(?:free |disk |hard drive |storage )*(?:space|storage))(?: (?:do i have|is|have i got|is there))?(?: left| free| available)?(?: (?:do i have|on|in) .*?)?(?: left| free)?"
                   r"|how full is (?:the|my) (?:disk|drive|hard drive|computer|mac|macbook|pc|laptop|storage)|is (?:the|my) (?:disk|drive|hard drive|storage) full")
COPIED = re.compile(r"(?:whats|what is|what do i have|show me whats|read(?: me)?(?: whats)?|show(?: me)?)(?: (?:on|in))? (?:the|my) clipboard|what (?:did i|have i) (?:just |last )?(?:copy|copied)(?: last)?")
CLEAR = re.compile(r"(?:clear|empty|wipe|erase) (?:the|my) clipboard")


def _plain(text: str) -> str:
    return re.sub(r"(?: please| right now| now)+$", "", plain(FILLER.sub("", CALLED.sub("", text.strip()))))


def steps(text: str) -> list[dict] | None:
    if m := OPEN.fullmatch(_plain(text.replace("&", "and").replace("-", " "))):
        said = (m["a"] or m["b"]).removesuffix(" settings")
        name = OURS.sub("", said)
        if name == said and SHARED.fullmatch(name):
            return None
        for names, mac, windows in PAGES:
            if names.fullmatch(name):
                page = mac if sys.platform == "darwin" else windows
                return None if page is None else [{"do": "settings", "page": page}]
    return None


def address(page: str) -> str:
    if sys.platform == "darwin":
        return "x-apple.systempreferences:" + (f"com.apple.{page}" if page else "")
    return "ms-settings:" + page


def carry_out(step: dict, stopped=lambda: False):
    if sys.platform == "win32":
        from .windows_apps import settings_to_front
        os.startfile(address(step["page"]))
        settings_to_front(stopped)
    elif sys.platform == "darwin":
        if subprocess.run(["open", address(step["page"])], capture_output=True, timeout=10).returncode:
            raise ValueError("the settings did not open")
    else:
        raise ValueError("this works on Windows and on a Mac only")


def _size(n: int) -> str:
    unit = 1000 if sys.platform == "darwin" else 1024  # as each of them counts it
    for name in ("MB", "GB", "TB"):
        n /= unit * (unit if name == "MB" else 1)
        if n < 999.5 or name == "TB":
            return f"{n:.0f} {name}" if n >= 9.95 else f"{n:.1f}".removesuffix(".0") + f" {name}"


def said(text: str, clipboard=None) -> str | None:
    """Answers about the free space and the clipboard. Only for the bar: Claude does not get to know what was copied."""
    text = _plain(text)
    if SPACE.fullmatch(text):
        try:
            disk = shutil.disk_usage(Path.home())
        except OSError as e:
            return f"I can't tell: {e}."
        return f"{_size(disk.free)} of {_size(disk.total)} is free."
    if clipboard and COPIED.fullmatch(text):
        copied = " ".join(clipboard.text().split())
        return f"“{copied if len(copied) <= 300 else copied[:300].rsplit(' ', 1)[0] + ' …'}”" if copied else "There is no text on your clipboard."
    if clipboard and CLEAR.fullmatch(text):
        clipboard.give("")
        return "Your clipboard is empty now."
    return None
