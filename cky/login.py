"""Opening the app when the person signs in to the computer. The entry in the system is what counts, so nothing is saved
in our own settings, and turning it off in the system's settings works too."""
import plistlib
import sys
from pathlib import Path

from . import NAME

LABEL = f"local.{NAME.lower()}.login"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _program() -> Path:
    here = Path(__file__).parents[1]
    if getattr(sys, "packaged", False):
        return Path(sys.executable).parents[2] if sys.platform == "darwin" else Path(sys.executable)
    return here / f"Start {NAME}.{'bat' if sys.platform == 'win32' else 'command'}"


def _file() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    return Path.home() / ".config" / "autostart" / f"{NAME.lower()}.desktop"


def _entry() -> bytes:
    if sys.platform == "darwin":
        # "open" starts it the way the person would, so macOS ties its permissions to the same program.
        return plistlib.dumps({"Label": LABEL, "ProgramArguments": ["/usr/bin/open", str(_program())], "RunAtLoad": True})
    return f'[Desktop Entry]\nType=Application\nName={NAME}\nExec="{_program()}"\n'.encode()


def starts() -> bool:
    if sys.platform != "win32":
        try:
            return _file().read_bytes() == _entry()  # an entry for a copy that has moved would do nothing
        except OSError:
            return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return winreg.QueryValueEx(key, NAME)[0] == f'"{_program()}"'
    except OSError:
        return False


def set_starts(on: bool) -> None:
    """OSError if the system refuses."""
    if sys.platform != "win32":
        if on:
            _file().parent.mkdir(parents=True, exist_ok=True)
            _file().write_bytes(_entry())
        else:
            _file().unlink(missing_ok=True)
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if on:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, f'"{_program()}"')
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass
