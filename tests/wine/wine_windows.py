"""Under Wine: do the calls that find and switch windows work? Run: bash tests/wine/wine.sh 'Z:\\...\\tests\\wine\\wine_windows.py'"""
import subprocess
import time

from cky.apps import Apps
from cky.windows_apps import open_windows
from cky.windows_tree import WindowsTree

programs = [subprocess.Popen([name]) for name in ("notepad.exe", "winver.exe")]
try:
    time.sleep(3)
    assert {program for _, program, _ in open_windows()} >= {"notepad", "winver"}, open_windows()
    for said, title in (("notepad", "Notepad"), ("winver", "About"), ("notepad", "Notepad")):
        Apps({}).switch(said)
        assert title in WindowsTree().title(), (said, WindowsTree().title())
        assert WindowsTree().middle()
        time.sleep(0.3)
    print("PASS  finds open windows and switches between them")
finally:
    for p in programs:
        p.kill()
