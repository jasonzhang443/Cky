"""Under Wine: do windows go to halves and corners, and back? Run: bash tests/wine/wine.sh 'Z:\\...\\tests\\wine\\wine_place.py'"""
import subprocess
import time
import types

from cky import arrange, commands
from cky.apps import Apps
from cky.windows_place import Mover

programs = [subprocess.Popen([name]) for name in ("notepad.exe", "winver.exe")]
hands = types.SimpleNamespace(pointer=None, wait=time.sleep, check=lambda: None)
try:
    time.sleep(3)
    move, apps = Mover(), Apps({"notepad": "x", "winver": "x"})
    pad, about = move.find("notepad", apps, None), move.find("winver", apps, None)
    began, size = move.place(pad), move.place(about)[2:]
    room = move.room(pad)
    for said in ("put notepad on the left", "put notepad in the top right corner", "fill the screen with notepad", "put notepad in the right third"):
        [step] = commands.parse(said, apps.find)
        step["was"] = arrange.carry_out(step, hands, apps)
        assert move.place(pad) == arrange.where(step["place"], room, began), (said, move.place(pad), room)
        [back] = commands.backwards([step])
        arrange.carry_out(back, hands, apps)
        assert move.place(pad) == began, (said, move.place(pad), began)
    move.put(pad, (100, 100, 500, 400))
    time.sleep(0.5)
    move.put(pad, began, True)  # Wine's window manager undoes this a moment later, so look right away
    assert move.state(pad)
    [step] = commands.parse("put notepad on the left", apps.find)
    arrange.carry_out(step, hands, apps)
    step["was"] = pad, began, True
    assert not move.state(pad) and move.place(pad) == arrange.where("left half", room, began)
    arrange.carry_out(commands.backwards([step])[0], hands, apps)
    assert move.state(pad)
    arrange.carry_out({"place": "right half", "target": "winver"}, hands, apps)
    x, y, w, h = move.place(about)
    assert (w, h) == size and abs(x + w / 2 - (room[0] + room[2] * 3 / 4)) < 2, "a window of one size keeps it"
    print("PASS  windows go to halves, thirds and corners, and back")
finally:
    for p in programs:
        p.kill()
