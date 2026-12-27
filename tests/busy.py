"""How long an action takes to settle while something else on screen keeps moving. Run: python tests/busy.py

Also checks that settling does not end before a slow change (a panel sliding for 0.6 s) has finished.
"""
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from cky.eye import make_eye
from cky.hands import Hands

WINDOW = '''
import sys, time
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QWidget
hz = float(sys.argv[1])
class W(QWidget):
    n = k = 0; shown = 0; sliding = None
    def paintEvent(self, _):
        p = QPainter(self); p.fillRect(self.rect(), QColor("white")); p.setFont(QFont("DejaVu Sans", 14))
        p.drawText(100, 100, f"Count {self.shown}")
        p.setBrush(QColor("blue")); p.drawPie(600, 80, 40, 40, self.k * 640, 1440)
        p.drawText(600, 200, 280, 150, 0x1000, " ".join(f"word{i}" for i in range(self.k % 30)))
        if self.sliding: p.fillRect(0, 400, int(10 + 500 * min(1, (time.time() - self.sliding) / .6)), 200, QColor("grey"))
    def tick(self): self.k += 1; self.update()
    def mousePressEvent(self, e):
        self.n += 1
        if e.position().y() < 350: self.shown = self.n
        else: self.sliding = time.time(); t.start(15)
        self.update()
    def step(self):
        if time.time() - self.sliding >= .6: self.sliding = None; self.shown = self.n; t.stop()
        self.update()
a = QApplication([]); w = W(); w.setGeometry(200, 100, 900, 700); w.show()
t = QTimer(); t.timeout.connect(w.step)
if hz: s = QTimer(); s.timeout.connect(w.tick); s.start(int(1000 / hz))
a.exec()
'''


def main():
    eye, hands = make_eye(), Hands()
    eye.on.set()
    eye.start()
    for hz in (0, 4, 10, 25):
        w = subprocess.Popen([sys.executable, "-c", WINDOW, str(hz)])
        eye.wait_for("Count 0", 10, hands.stop)
        time.sleep(4)
        for name, y, rounds in (("instant", 150, 8), ("slides 0.6 s", 550, 4)):
            took, seen = [], 0
            for _ in range(rounds):
                main.n += 1
                began = time.perf_counter()
                eye.before_act()
                hands.click(400, y + 100)
                eye.settle(hands.stop)
                took.append((time.perf_counter() - began) * 1000)
                seen += bool(eye.scene.matches(f"Count {main.n}"))
                time.sleep(0.8)
            print(f"{hz:2} changes a second, {name:12}: settled in {st.median(took):4.0f} ms, result seen {seen}/{rounds}")
        w.kill()
        w.wait()
        main.n = 0
        time.sleep(0.5)
    eye.close()


main.n = 0
if __name__ == "__main__":
    main()
