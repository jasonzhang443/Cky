"""Draws docs/media/setup.png with the app's own setup guide, as the Cky app shows it on macOS 27.3. Run: python demo/guide.py OUT.png"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = tempfile.mkdtemp()  # not the settings of whoever runs this
sys.path.insert(0, str(Path(__file__).parents[1]))
from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cky import guide, permissions  # noqa: E402
from cky.config import Settings  # noqa: E402
from cky.look import Look, skin  # noqa: E402

WIDE, TALL, GAP, SCALE = 500, 660, 22, 1.4
STEPS = ("microphone", "screen", "control")


def main(out: str):
    app = QApplication(sys.argv)
    app.setFont(QFont("Inter"))
    permissions.mac_version = lambda: (27, 3)
    guide.host_app = lambda: guide.NAME
    sheet = QPixmap(round((3 * WIDE + 2 * GAP) * SCALE), round(TALL * SCALE))
    sheet.fill(Qt.GlobalColor.transparent)
    p = QPainter(sheet)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(SCALE, SCALE)
    for n, step in enumerate(("screen", "control", "claude")):
        state = {s: "missing" if step in STEPS[:i + 1] else "allowed" for i, s in enumerate(STEPS)}
        window = guide.Guide(Settings(), look=lambda now=state: dict(now), ask=lambda _: None, steps=STEPS, system="darwin", claude=True)
        look = Look(motion=False)
        window.set_look(look, skin(look, False))
        window.state, window.blocked = state, step != "claude"
        window.resize(WIDE, TALL)
        window.show_step(step)
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        window.show()
        for _ in range(5):
            app.processEvents()
        picture = QPixmap(round(WIDE * SCALE), round(TALL * SCALE))
        picture.setDevicePixelRatio(SCALE)
        window.render(picture)
        x = n * (WIDE + GAP)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(x, 0, WIDE, TALL), 16, 16)
        p.setClipPath(shape)
        p.drawPixmap(x, 0, picture)
        p.setClipping(False)
        p.setPen(QPen(QColor("#8b86a0"), 1))
        p.drawRoundedRect(QRectF(x + .5, .5, WIDE - 1, TALL - 1), 16, 16)
        window.hide()
    p.end()
    sheet.save(out)


if __name__ == "__main__":
    main(sys.argv[1])
