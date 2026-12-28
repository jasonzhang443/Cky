"""How this copy of the app is allowed to use Claude: an API key that belongs to the person using it.

The key is kept in the Mac's keychain, or encrypted for the signed-in user on Windows, and is only sent to Anthropic.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

from . import NAME
from .config import data_dir

KEYS_PAGE = "https://platform.claude.com/keys/api-keys"
KEY_NAMES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")

try:
    from . import personal_account as personal  # not part of the public app
except ImportError:
    personal = None

BUTTON = personal.BUTTON if personal else "Connect Claude"


def _windows_crypt(data: bytes, lock: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    source, out = Blob(len(data), ctypes.create_string_buffer(data, len(data))), Blob()
    call = crypt32.CryptProtectData if lock else crypt32.CryptUnprotectData
    if not call(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(out)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel32.LocalFree(out.data)


def saved_key() -> str:
    if sys.platform == "darwin":
        return subprocess.run(["/usr/bin/security", "find-generic-password", "-a", NAME, "-s", NAME, "-w"],
                              capture_output=True, text=True).stdout.strip()
    try:
        data = (data_dir() / "key").read_bytes()
        return (_windows_crypt(data, lock=False) if sys.platform == "win32" else data).decode()
    except (OSError, ValueError):
        return ""


def save_key(key: str) -> None:
    if not key.isascii() or not key.replace("-", "").replace("_", "").isalnum():
        raise ValueError("That does not look like an API key.")
    if sys.platform == "darwin":
        # Given on standard input, so that the key never shows in the list of running programs.
        subprocess.run(["/usr/bin/security", "-i"], input=f"add-generic-password -U -a {NAME} -s {NAME} -w {key}\n",
                       text=True, capture_output=True, check=True)
        if saved_key() != key:
            raise OSError("The keychain did not keep the key.")
        return
    path = data_dir() / "key"
    path.touch(mode=0o600)
    path.write_bytes(_windows_crypt(key.encode(), lock=True) if sys.platform == "win32" else key.encode())


def key_end() -> str:
    """The last letters of the key in use, enough to tell which one it is. The key itself is never shown."""
    key = "" if personal else next((os.environ[n] for n in KEY_NAMES if os.environ.get(n)), "")
    return key[-4:] if len(key) >= 20 else ""


def forget_key() -> None:
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/security", "delete-generic-password", "-a", NAME, "-s", NAME], capture_output=True)
        if saved_key():
            raise OSError("The keychain did not let go of the key.")
    else:
        (data_dir() / "key").unlink(missing_ok=True)
    for name in KEY_NAMES:
        os.environ.pop(name, None)


def problem_with(key: str) -> str:
    """Empty if Anthropic accepts the key. Listing the models costs nothing."""
    import ssl

    import certifi
    ask = urllib.request.Request("https://api.anthropic.com/v1/models",
                                 headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
    try:
        urllib.request.urlopen(ask, timeout=15, context=ssl.create_default_context(cafile=certifi.where())).close()
    except urllib.error.HTTPError as e:
        try:
            return json.load(e)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            return f"Anthropic answered with error {e.code}."
    except (OSError, ValueError) as e:
        return f"Could not reach Anthropic: {e}"
    return ""


def prepare(settings) -> None:
    """Sets up what Claude Code will use. Call before it starts."""
    if personal:
        personal.prepare(settings)
        return
    # Its own folder, so a Claude plan that Claude Code is signed in with on this computer is never used by this app.
    os.environ["CLAUDE_CONFIG_DIR"] = str(data_dir() / "claude")
    os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    if not settings.use_api_key:  # True means: use the key set on this computer for everything
        for name in KEY_NAMES:
            os.environ.pop(name, None)
        if key := saved_key():
            os.environ["ANTHROPIC_API_KEY"] = key


def signed_in() -> bool:
    if personal:
        return personal.signed_in()
    return any(os.environ.get(name) for name in KEY_NAMES)


def sign_in(parent, done) -> None:
    """Calls done() once connected, maybe much later and from another thread."""
    if personal:
        personal.sign_in(done)
        return
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QLineEdit, QVBoxLayout

    box = QDialog(parent, windowTitle="Connect Claude")
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    words = QLabel(f'{NAME} uses Claude through your own Anthropic API key. Anthropic bills you for what you use.<br><br>'
                   f'<a href="{KEYS_PAGE}">Get a key</a>, then paste it here. It stays on this computer.')
    words.setOpenExternalLinks(True)
    words.setWordWrap(True)
    entry = QLineEdit(placeholderText="sk-ant-...", echoMode=QLineEdit.EchoMode.Password)
    trouble = QLabel()
    trouble.setWordWrap(True)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Connect")
    layout = QVBoxLayout(box)
    for w in (words, entry, trouble, buttons):
        layout.addWidget(w)
    box.setMinimumWidth(380)

    def connect():
        key = entry.text().strip()
        try:
            wrong = problem_with(key) if key else "Paste your key first."
            if not wrong:
                save_key(key)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            wrong = f"Could not save the key: {e}"
        if wrong:
            trouble.setText(wrong)
            return
        os.environ["ANTHROPIC_API_KEY"] = key
        box.accept()
        done()

    buttons.accepted.connect(connect)
    buttons.rejected.connect(box.reject)
    box.open()
