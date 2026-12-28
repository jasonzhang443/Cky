"""What the system has to allow before the app can work, and where a person allows it. Only looks and opens pages:
allowing is always done by the person, in the system's own windows. Whether the app may work at all is up to guard.py.
"""
import os
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path

from . import NAME

PAGES = "x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension"


@lru_cache
def mac_version() -> tuple[int, int]:
    # Asked this way because macOS gives older programs an older number.
    out = subprocess.run(["/usr/bin/sw_vers", "-productVersion"], capture_output=True, text=True).stdout
    major, minor = [*map(int, out.strip().split(".")), 0][:2]
    return major, minor


def overrides() -> bool:
    """From macOS 27.3, the Accessibility page takes only apps that Apple has approved."""
    return mac_version() >= (27, 3)


def page(step: str) -> str:
    """The name of the page in the system's settings."""
    if step == "microphone":
        return "Microphone"
    if step == "screen":
        return "Screen & System Audio Recording" if mac_version() >= (15, 0) else "Screen Recording"
    if overrides():
        return "System & App Protection Override"
    return "Device Control and Data Access" if mac_version() >= (27, 0) else "Accessibility"


def steps() -> tuple[str, ...]:
    """What applies on this system, in the order to go through. All but the microphone are needed."""
    return {"darwin": ("microphone", "screen", "control"), "win32": ("microphone",)}.get(sys.platform, ())


def _capture():
    import objc
    found = {}
    objc.loadBundle("AVFoundation", found, "/System/Library/Frameworks/AVFoundation.framework")
    return found["AVCaptureDevice"].authorizationStatusForMediaType_("soun")  # 0: not asked yet, 3: allowed


def _windows_microphone() -> bool:
    import winreg
    place = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, place), (winreg.HKEY_CURRENT_USER, place), (winreg.HKEY_CURRENT_USER, place + r"\NonPackaged")):
        try:
            with winreg.OpenKey(root, key) as opened:
                if winreg.QueryValueEx(opened, "Value")[0] == "Deny":
                    return False
        except OSError:
            pass  # never set, which means allowed
    return True


def microphone() -> bool:
    return _capture() == 3 if sys.platform == "darwin" else _windows_microphone() if sys.platform == "win32" else True


def now() -> dict[str, str]:
    """For each step: allowed, missing, or restart when it is allowed but only for a fresh start of the app.
    Takes up to some seconds on a Mac, so not for the interface thread."""
    found = {"microphone": "allowed" if microphone() else "missing"}
    if sys.platform == "darwin":
        from .mac_tree import permission_states
        states = permission_states()
        found |= {"screen": states["Screen Recording"], "control": states["Accessibility"]}
    return found


def ask(step: str) -> None:
    """Lets the system ask, which also puts the app in its list, and opens the page where it is allowed."""
    if step == "microphone":
        # Opening it is what makes macOS ask. After a "no", it never asks again, and only the page helps.
        threading.Thread(target=_listen_a_moment, daemon=True).start()
    if sys.platform == "win32":
        os.startfile("ms-settings:privacy-microphone")
        return
    if sys.platform != "darwin":
        return
    import ApplicationServices as AS
    import Quartz
    # From macOS 27.3, the last of these opens System & App Protection Override (checked on 27.3).
    anchor = {"screen": "?Privacy_ScreenCapture", "microphone": "?Privacy_Microphone"}.get(step, "?Privacy_Accessibility")
    if step == "screen":
        Quartz.CGRequestScreenCaptureAccess()
    elif step == "control":
        AS.AXIsProcessTrustedWithOptions({AS.kAXTrustedCheckOptionPrompt: True})
    else:
        if _capture() == 0:
            return  # macOS shows its own question now
    subprocess.Popen(["/usr/bin/open", PAGES + anchor])


def _listen_a_moment():
    from .ear import Microphone
    done = threading.Event()
    ear = Microphone(16000, 480, lambda _: done.set(), lambda _: done.set())
    done.wait(60)
    ear.close()


def start_again() -> None:
    """Replaces this copy of the app by a new one. Call when everything else has ended."""
    if sys.platform == "darwin" and getattr(sys, "packaged", False):
        # Opened the way a person would, so that macOS sees the app and not a program started by something else.
        app = str(Path(sys.executable).parents[2])
        subprocess.Popen(["/bin/sh", "-c", 'while kill -0 "$1" 2>/dev/null; do sleep 0.1; done; exec /usr/bin/open "$2"', NAME,
                          str(os.getpid()), app], start_new_session=True)
    elif sys.platform == "win32":
        subprocess.Popen([sys.executable] if getattr(sys, "packaged", False) else [sys.executable, "-m", "cky"], cwd=Path(__file__).parents[1])
    else:
        os.chdir(Path(__file__).parents[1])
        os.execv(sys.executable, [sys.executable, "-m", "cky"])
