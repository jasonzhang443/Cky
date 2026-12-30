"""Writes the text of a release: python packaging/notes.py FOLDER MAC_REPORT > notes.md

FOLDER holds the finished installers, MAC_REPORT is what the self-test wrote on the test Mac.
"""
import re
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/jasonzhang443/Cky"
FILES = {"Cky-Mac.dmg": "**Mac** (Apple silicon, macOS 14 or later)", "Cky-Windows-Setup.exe": "**Windows** (64-bit, 10 or 11)"}


def changes(version: str, text: str) -> str:
    """What the changelog says about this version."""
    found = re.search(rf"^## {re.escape(version)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not found:
        raise SystemExit(f"CHANGELOG.md says nothing about {version}.")
    return found[1].strip()


def open_points(report: str) -> list[str]:
    """What the test Mac tried without success. These steps don't stop a release, so the notes name them."""
    out = []
    tries = re.findall(r"selected text to uppercase: (.*)", report)  # in the practice window, and in TextEdit
    if not any("Done." in t for t in tries):
        out.append('- **On a Mac, changing selected text ("Make this uppercase") did not work in our test of this version.**')
    return out


def notes(version: str, folder: Path, report: str, changelog: str, signed: bool) -> str:
    rows = []
    for name, system in FILES.items():
        data = (folder / name).read_bytes()
        rows.append(f"| {system} | `{name}` | {len(data) / 1e6:.0f} MB | `{sha256(data).hexdigest()}` |")
    known = open_points(report)
    if not signed:
        known.append("- **After an update on a Mac, macOS will probably ask for the permissions again.** If Cky doesn't react, remove it from the lists in Privacy & Security and add it once more.")
    return "\n".join([
        "**Beta.** Cky for Mac and Windows, ready to install. No Python needed.", "",
        "| | Download | Size | SHA-256 |", "|---|---|---|---|", *rows, "",
        "## New in this version", "", changes(version, changelog), "",
        f"Everything before that is in the [list of changes]({REPO}/blob/main/CHANGELOG.md).", "",
        "## Good to know first", "", *known,
        "- **These files are not signed with a paid Apple or Microsoft certificate, so your computer warns you.**",
        "  - **Mac:** open the file and drag Cky to Applications. The first time you open it, macOS says it can't check it for malware. Click Done, open System Settings > Privacy & Security, scroll down and click **Open Anyway**.",
        '  - **Windows:** SmartScreen may say "Windows protected your PC". Click **More info**, then **Run anyway**.',
        f"- **It was installed and tried automatically on test machines at GitHub.** [What was tested, and what was not]({REPO}/blob/main/docs/testing.md). Please [report what goes wrong]({REPO}/issues).",
        "- **You connect it to Claude yourself,** with your own Anthropic API key, which Anthropic bills to you. A setup guide opens at the first start and takes you through it.",
        "- Cky controls your computer, and what is on your screen goes to Claude while it works.",
        f"- On a Mac, Cky needs the microphone, screen recording and permission to control other apps. That lets it read and control a lot, so allow it only if you trust Cky. [The steps]({REPO}/blob/main/docs/mac-permissions.md)", "",
        "The installers include [Claude Code](https://code.claude.com/docs/en/overview), unmodified, © Anthropic PBC, under [Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance). Cky is an independent project, not made or endorsed by Anthropic. Other notices are inside the app, in `cky/licenses`.", ""])


if __name__ == "__main__":
    folder, report = Path(sys.argv[1]), Path(sys.argv[2])
    version = re.search(r'__version__ = "(.*)"', (ROOT / "cky" / "__init__.py").read_text())[1]
    print(notes(version, folder, report.read_text(errors="replace"), (ROOT / "CHANGELOG.md").read_text(), "signed" in sys.argv[3:]))
