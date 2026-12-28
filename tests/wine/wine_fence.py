"""Under Wine: the self-test acts in its own window only, and stops when another one is in the way.
Run: bash tests/wine/wine.sh 'Z:\\...\\tests\\wine\\wine_fence.py'"""
import subprocess
import time

from cky.check import Fence, Practice, whose
from cky.hands import Hands
from cky.windows_apps import bring_to_front, open_windows

window, other = Practice(), None
try:
    time.sleep(1.5)
    size, place = window.place.split(" at ")
    (w, h), (x, y) = (map(int, size.split("x")), map(int, place.split(",")))
    hands = Hands(own_pointer=True)
    at, front = whose()
    fence = Fence(hands, lambda: window.pid, at, front)
    hands.begin()
    spot = x + w // 2, y + h - 150
    began = time.perf_counter()
    for _ in range(100):
        fence.look(spot)
    print(f"PASS  finds its own window, in {(time.perf_counter() - began) * 10:.2f} ms", flush=True)
    hands.scroll("down", 3, spot)
    window.expect("scrolled")
    print("PASS  scrolls in its own window", flush=True)
    outside = x + w + 60, y + h + 60
    try:
        hands.click(*outside)
        print("FAIL  clicked outside", flush=True)
    except ValueError as e:
        print("PASS  no click outside:", e, flush=True)
    other = subprocess.Popen(["notepad.exe"])
    time.sleep(2.5)
    note = next(n for _, program, n in open_windows() if program == "notepad")
    bring_to_front(note)
    hands.pointer.window = note
    try:
        hands.type("private")
        print("FAIL  typed elsewhere", flush=True)
    except ValueError as e:
        print("PASS  no typing elsewhere:", e, flush=True)
finally:
    window.close()
    if other:
        other.kill()
