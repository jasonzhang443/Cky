"""Looks inside finished installers before they are published: python packaging/verify.py dist/*

Needs 7z and curl. Reads Mac images that dmg.py made, and an installed Cky.app. It fails if the author's own sign-in is in there, if Claude Code is not the file Anthropic published,
or if the license notices are missing.
"""
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from hashlib import sha256
from pathlib import Path

import dmg

BAD_NAMES = re.compile(r"personal_account|RUNLOG|release\.sh|\.pem$|\.env$", re.I)
BAD_TEXT = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY|sk-ant-api\d\d-[A-Za-z0-9_-]{60,}")


def run(*command):
    subprocess.run([str(c) for c in command], check=True, stdout=subprocess.DEVNULL)


def published(version: str, tag: str, scratch: Path) -> str:
    """The SHA-256 of Claude Code in the package as it is on PyPI."""
    listing = json.loads(subprocess.run(["curl", "-sfL", f"https://pypi.org/pypi/claude-agent-sdk/{version}/json"],
                                        check=True, capture_output=True).stdout)
    wheel = next(u for u in listing["urls"] if tag in u["filename"])
    path = scratch / wheel["filename"]
    run("curl", "-sfL", "--retry", "3", "-o", path, wheel["url"])
    if sha256(path.read_bytes()).hexdigest() != wheel["digests"]["sha256"]:
        raise SystemExit("The package from PyPI did not arrive whole.")
    with zipfile.ZipFile(path) as z:
        return sha256(z.read(next(n for n in z.namelist() if re.search(r"_bundled/claude(\.exe)?$", n)))).hexdigest()


def check(installer: Path) -> list[str]:
    wrong = []
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        out = folder / "out"
        mac, inside = installer.suffix in (".dmg", ".app"), installer
        if installer.is_dir():
            out = installer
        else:
            if mac:
                inside = folder / "disk.raw"
                dmg.unpack(installer, inside)
            run("7z", "x", "-y", f"-o{out}", inside)
        files = [f for f in out.rglob("*") if f.is_file()]
        app = next(f.parent for f in files if f.name == "account.py" and f.parent.name == "cky")
        for f in files:
            name = f.relative_to(out).as_posix()
            if BAD_NAMES.search(name) and "certifi" not in name:
                wrong.append(f"should not be there: {name}")
            if app in f.parents and f.stat().st_size < 5_000_000 and BAD_TEXT.search(f.read_bytes()):
                wrong.append(f"holds a secret: {name}")
        claude = [f for f in files if f.name in ("claude", "claude.exe") and f.parent.name == "_bundled"]
        sdk = re.search(r'__version__ = "(.+)"', (app.parent / "claude_agent_sdk" / "_version.py").read_text())[1]
        theirs = published(sdk, "macosx_11_0_arm64" if mac else "win_amd64", folder)
        if len(claude) != 1 or sha256(claude[0].read_bytes()).hexdigest() != theirs:
            wrong.append("Claude Code is not the file that Anthropic published")
        for needed in ("LICENSE", "licenses/READ-ME.txt", "licenses/LGPL-3.txt"):
            if not (app / needed).exists():
                wrong.append(f"missing: cky/{needed}")
        version = re.search(r'__version__ = "(.*)"', (app / "__init__.py").read_text())[1]
        print(f"{installer.name}: Cky {version}, {len(files)} files, claude-agent-sdk {sdk}")
    return wrong


if __name__ == "__main__":
    bad = False
    for given in sys.argv[1:]:
        path = Path(given)
        found = check(path)
        print("\n".join(f"  WRONG  {w}" for w in found) or "  OK")
        if path.is_file():
            print("  SHA-256", sha256(path.read_bytes()).hexdigest())
        bad |= bool(found)
    sys.exit(bad)
