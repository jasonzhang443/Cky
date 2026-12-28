"""The self-test's Claude part must get its own practice window and nothing else of the screen."""
import subprocess
import sys
import threading
import time

import numpy as np

from cky.check import Practice
from cky.eye import make_eye
from cky.hands import Hands
from cky.runner import Runner

OTHER = """
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel
app = QApplication([])
w = QLabel("Private letter to a friend")
w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
w.setStyleSheet("font-size: 40px; background: #fff; color: #000")
w.setGeometry(%d, %d, 700, 120)
w.show()
print("up", flush=True)
app.exec()
"""


def test_only_the_practice_window_is_seen_even_with_another_window_over_it():
    window = Practice(view=True)
    x, y, image = window.view
    # Over the lower part of the practice window and past its edge, below the buttons.
    other = subprocess.Popen([sys.executable, "-c", OTHER % (x + image.shape[1] - 300, y + image.shape[0] - 200)],
                             stdout=subprocess.PIPE, text=True)
    real, eye = make_eye(), make_eye(window.picture)
    try:
        assert other.stdout.readline() == "up\n"
        for e in (real, eye):
            e.on.set()
            e.start()
        stop = threading.Event()
        assert real.wait_for("Private letter to a friend", 20, stop)  # it is on the screen
        assert eye.wait_for("Flash", 20, stop)
        said = eye.scene.describe()
        assert "Travel booking form" in said and "Private" not in said and "letter" not in said
        frame, area = eye._frame, eye.area
        left, top = x - area["left"], y - area["top"]
        outside = np.ones(frame.shape[:2], bool)
        outside[top:top + image.shape[0], left:left + image.shape[1]] = False
        assert (frame[outside] == 128).all()
        # A click lands where the picture says, and its effect shows in the picture.
        Runner(eye, Hands(), None).run([{"do": "click", "target": "Flash"}])
        window.expect("clicked", "Flash")
        assert eye.wait_for("Changed 1 times", 5, stop)
    finally:
        real.close()
        eye.close()
        other.kill()
        other.wait()
        window.close()
        time.sleep(0.2)
