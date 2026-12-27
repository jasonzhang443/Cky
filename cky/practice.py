"""A small window to operate during tests. Prints an event line for everything that happens to it."""
import sys
import time
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QListWidget, QPushButton, QVBoxLayout, QWidget

app = QApplication([])
w = QWidget(windowTitle="Practice window")
if sys.platform != "darwin":  # on a Mac a window that stays on top is not an ordinary one, and is tested as such
    w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
w.setGeometry(200, 200, 900, 600)
box = QVBoxLayout(w)


def say(*event):
    print(*event, time.perf_counter(), sep="|", flush=True)


name = QLineEdit(placeholderText="Full name")
name.textChanged.connect(lambda t: say("text", t))
status = QLabel("Nothing yet")
box.addWidget(QLabel("Travel booking form"))
box.addWidget(name)


def button(text, then):
    b = QPushButton(text)
    b.clicked.connect(lambda: (say("clicked", text), then()))
    box.addWidget(b)


button("Continue", lambda: QTimer.singleShot(700, lambda: button("Confirm seats", lambda: status.setText("Seats confirmed"))))
count = 0


def flash():
    global count
    count += 1
    status.setText(f"Changed {count} times")
    say("shown", "")


button("Flash", flash)
box.addWidget(status)
listing = QListWidget()
listing.addItems([f"Row number {i} in the list" for i in range(60)])
listing.verticalScrollBar().valueChanged.connect(lambda v: say("scrolled", v))
box.addWidget(listing)
w.show()
if sys.platform == "darwin":
    from AppKit import NSApp
    NSApp.activateIgnoringOtherApps_(True)
    w.raise_()
    w.activateWindow()
say("ready", "")
app.exec()
