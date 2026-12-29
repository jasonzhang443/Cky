"""Under Wine: do apps close and get out of the way? Run: bash tests/wine/wine.sh 'Z:\\...\\tests\\wine\\wine_close.py'"""
import subprocess
import time

from cky.apps import Apps
from cky.windows_apps import _api, open_windows

programs = [subprocess.Popen([name]) for name in ("notepad.exe", "winver.exe")]
try:
    time.sleep(3)
    apps = Apps({})
    window = next(w for _, program, w in open_windows() if program == "notepad")
    assert apps.hide("notepad") == "notepad is out of the way."
    time.sleep(0.5)
    assert _api().IsIconic(window)
    assert apps.close("winver") == "winver is closed." and apps.close("notepad") == "notepad is closed."
    time.sleep(0.5)
    assert all(p.poll() is not None for p in programs)
    assert apps.close("notepad") == "notepad isn't open."
    print("PASS  hides and closes apps")
finally:
    for p in programs:
        p.kill()
