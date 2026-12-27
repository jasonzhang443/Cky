"""Runs before the installed app starts."""
import os
import site
import sys

sys.packaged = True
if sys.platform == "win32":
    # Some packages list folders of their own in .pth files, which are only read when asked for here.
    site.addsitedir(os.path.dirname(os.path.abspath(__file__)))
for name in ("PYTHONHOME", "PYTHONNOUSERSITE", "PYTHONSAFEPATH", "PYTHONDONTWRITEBYTECODE"):
    os.environ.pop(name, None)

if sys.stderr is None or not os.isatty(2):
    # There is no console, so problems go to a file that can be sent in with a bug report.
    if sys.argv[:1] and os.path.basename(sys.executable).lower().startswith("cky"):
        try:
            if sys.platform == "darwin":
                folder = os.path.expanduser("~/Library/Logs")
            else:
                folder = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Cky")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "Cky.log")
            if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
                os.replace(path, path + ".old")
            log = open(path, "a", encoding="utf-8", buffering=1)
            if sys.stderr is None:
                sys.stderr = log
            if sys.stdout is None:
                sys.stdout = log
        except OSError:
            pass
