"""A small window to operate during tests. Prints an event line for everything that happens to it.

With --view it also prints a picture of itself whenever it looks different. The window draws that picture, so nothing
else on the screen can be in it.
"""
import base64
import os
import sys
import time
from PySide6.QtCore import QBuffer, QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QListWidget, QPushButton, QVBoxLayout, QWidget

app = QApplication([])
w = QWidget(windowTitle="Practice window")
if sys.platform != "darwin":  # on a Mac a window that stays on top is not an ordinary one, and is tested as such
    w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
free = app.primaryScreen().availableGeometry()  # a button below the edge of a small screen could never be found
w.setGeometry(free.x() + min(200, free.width() // 12), free.y() + min(200, free.height() // 12),
              min(900, free.width() * 3 // 4), min(600, free.height() * 3 // 4))
box = QVBoxLayout(w)


def say(*event):
    print(*event, time.perf_counter(), sep="|", flush=True)


name = QLineEdit(placeholderText="Full name")
name.textChanged.connect(lambda t: say("text", t))
name.selectionChanged.connect(lambda: say("selected", len(name.selectedText())))


class Keys(QObject):
    """Tells which keys arrive, for shortcuts that seem to do nothing."""

    def eventFilter(self, to, event):
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride) and to is name:
            say("key", f"{event.type().name} {event.key():x} with {event.modifiers().value:x}")
        return False


keys = Keys()
if "--keys" in sys.argv:
    app.installEventFilter(keys)
status = QLabel("Nothing yet")
box.addWidget(QLabel("Travel booking form"))
box.addWidget(name)


def button(text, then):
    b = QPushButton(text)
    b.pressed.connect(lambda: say("pressed", text))  # a press through accessibility is a click only 100 ms later, in Qt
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
app.processEvents()
shown = None


def view():
    global shown
    image, at, ratio = w.grab().toImage(), w.geometry(), w.devicePixelRatio()
    x, y = at.x(), at.y()
    if sys.platform == "darwin":  # places are in points there, and in real pixels elsewhere
        image = image.scaled(at.width(), at.height(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    else:
        corner = w.screen().geometry()
        x, y = (round(c + (v - c) * ratio) for v, c in ((x, corner.x()), (y, corner.y())))
    if shown != (image, x, y):
        shown = image, x, y
        data = QBuffer()
        data.open(QBuffer.OpenModeFlag.WriteOnly)
        image.save(data, "PNG")
        say("view", x, y, base64.b64encode(data.data().data()).decode())


if "--view" in sys.argv:
    view()
    drawing = QTimer(interval=40, timeout=view)
    drawing.start()
at = w.frameGeometry()
say("ready", f"{at.width()}x{at.height()} at {at.x()},{at.y()}", os.getpid())
app.exec()
