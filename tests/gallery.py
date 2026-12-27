"""A window with things that words can't describe: a photo, a line chart, a drawing, a moving ball and a password field."""
import sys
import time

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

PHOTO, CHART, DRAWING, TRACK = (40, 90, 420, 280), (520, 90, 420, 280), (40, 470, 300, 220), (420, 470, 520, 220)
SECRET = (40, 760, 300, 34)


def photo(w, h):
    y, x = np.mgrid[0:h, 0:w] / h
    rng = np.random.default_rng(3)
    sky, hills = np.stack([120 + 90 * y, 160 + 60 * y, 235 - 40 * y], 2), 0.55 + 0.12 * np.sin(5 * x) + 0.05 * np.sin(17 * x)
    ground = np.stack([60 + 50 * y, 110 + 40 * np.sin(9 * x + 20 * y), 50 + 20 * y], 2)
    picture = np.where((y > hills)[..., None], ground, sky) + rng.normal(0, 7, (h, w, 1))
    return picture.clip(0, 255).astype(np.uint8).copy()


class Gallery(QWidget):
    def __init__(self, moving):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setGeometry(100, 40, 980, 840)
        self.data = photo(*PHOTO[2:])
        self.image = QImage(self.data.data, *PHOTO[2:], PHOTO[2] * 3, QImage.Format.Format_RGB888)
        self.moving, self.began, self.color = moving, time.monotonic(), "#d0342c"
        self.timer = QTimer(self, interval=33, timeout=self.update)
        if moving:
            self.timer.start()

    def mousePressEvent(self, e):
        self.color = "#2c62d0"  # the drawing changes
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("white"))
        font = p.font()
        font.setPixelSize(20)
        p.setFont(font)
        p.setPen(QColor("black"))
        for text, (x, y, _w, _h) in (("Holiday photo", PHOTO), ("Visitors per month", CHART), ("Drawing", DRAWING),
                                     ("Ball", TRACK), ("Password", SECRET)):
            p.drawText(x, y - 14, text)
        p.drawImage(PHOTO[0], PHOTO[1], self.image)
        x, y, w, h = CHART
        p.setPen(QPen(QColor("#888"), 1))
        p.drawLine(x, y, x, y + h)
        p.drawLine(x, y + h, x + w, y + h)
        p.setPen(QPen(QColor("#1f77b4"), 3))
        p.drawPolyline(QPolygonF([QPointF(x + i * w / 6, y + h - v * h / 100) for i, v in enumerate((20, 35, 30, 90, 60, 25, 40))]))
        x, y, w, h = DRAWING
        p.setPen(QPen(QColor("black"), 3))
        p.setBrush(QColor(self.color))
        p.drawPolygon(QPolygonF([QPointF(x + 30, y + 110), QPointF(x + 150, y + 10), QPointF(x + 270, y + 110)]))
        p.setBrush(QColor("#f2d16b"))
        p.drawRect(QRectF(x + 60, y + 110, 180, 100))
        x, y, w, h = TRACK
        t = (time.monotonic() - self.began) % 4 / 4 if self.moving else 0.1
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1b9e4b"))
        p.drawEllipse(QPointF(x + 30 + t * (w - 60), y + 110), 30, 30)
        p.setPen(QPen(QColor("#666"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(*SECRET)
        p.setPen(QColor("black"))
        p.drawText(SECRET[0] + 8, SECRET[1] + 24, "hunter2 shown")


class Video(QWidget):
    """A film that plays without end: a slow pan over hills with a boat. A click cuts to another scene."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setGeometry(100, 40, 980, 640)
        day = photo(1800, 540)
        night = np.ascontiguousarray(day[::-1, :, ::-1] // 2)
        self.data = [day, night]
        self.scenes = [QImage(d.data, 1800, 540, 5400, QImage.Format.Format_RGB888) for d in self.data]
        self.scene, self.began = 0, time.monotonic()
        self.timer = QTimer(self, interval=33, timeout=self.update)
        self.timer.start()

    def mousePressEvent(self, e):
        self.scene = 1 - self.scene
        print(time.perf_counter(), flush=True)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("white"))
        font = p.font()
        font.setPixelSize(20)
        p.setFont(font)
        p.drawText(20, 30, "Visitors per month, the film")
        t = time.monotonic() - self.began
        p.drawImage(QPointF(10, 50), self.scenes[self.scene], QRectF(400 - abs((40 * t) % 800 - 400), 0, 960, 540))
        p.setBrush(QColor("#d0342c"))
        p.drawEllipse(QPointF(200 + 60 * t % 500, 400), 40, 20)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Video() if "video" in sys.argv else Gallery("moving" in sys.argv)
    window.show()
    print("ready", flush=True)
    app.exec()
