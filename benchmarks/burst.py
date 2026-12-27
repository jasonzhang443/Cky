"""Time until text is read: one changed line, and a whole new window of text. Run: python benchmarks/burst.py"""
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from cky.check import Practice
from cky.eye import make_eye
from cky.hands import Hands
from cky.runner import Runner

eye, hands = make_eye(), Hands()
eye.on.set()
eye.start()
time.sleep(4)
firsts, alls = [], []
for turn in range(4):
    began = time.perf_counter()
    w = Practice()
    shown = eye.last_change if eye.last_change > began else time.perf_counter()
    eye.wait_for("Continue", 9, hands.stop)
    firsts.append((time.perf_counter() - shown) * 1000)
    eye.wait_for("Row number 20 in the list", 9, hands.stop)
    alls.append((time.perf_counter() - shown) * 1000)
    if turn < 3:
        w.close()
        time.sleep(.6)
print("new window, button read ms", [round(x) for x in firsts], " row 20 read ms", [round(x) for x in alls])
r, reads = Runner(eye, hands, None), []
time.sleep(1)
for n in range(1, 21):
    r.run([{"do": "click", "target": "Flash"}])
    changed = w.expect("shown")
    eye.wait_for(f"Changed {n} times", 5, hands.stop)
    reads.append(round((time.perf_counter() - changed) * 1000))
    time.sleep(.15)
print("changed line ms", reads, "median", st.median(reads))
w.close()
eye.close()
