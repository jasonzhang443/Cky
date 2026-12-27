"""Shows which part of the screen Claude was just given as a picture: a thin frame around it that fades."""
from PySide6.QtCore import QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .look import Look, Skin, skin
from .ui import hide_from_capture, ratio, screen_at


class Seen(QWidget):
    STAY_MS = 1600
    WORDS = "Claude sees this"

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        for attribute in (Qt.WidgetAttribute.WA_TranslucentBackground, Qt.WidgetAttribute.WA_ShowWithoutActivating,
                          Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow):
            self.setAttribute(attribute)
        self.area = lambda: None  # gives the display that is being watched
        self.skin, self.parts = skin(Look(), False), []
        self.fade = QVariantAnimation(self, startValue=1.0, endValue=0.0, duration=self.STAY_MS)
        self.fade.valueChanged.connect(lambda _: self.update())
        self.fade.finished.connect(self._over)

    def wear(self, s: Skin):
        self.skin = s

    def _over(self):
        self.parts = []
        self.hide()

    def show_part(self, x: int, y: int, w: int, h: int):
        """A place in pointer units. Several at about the same time are shown together."""
        self.screen_now = screen_at(self.area())
        self.setGeometry(self.screen_now.geometry())
        if self.fade.currentTime() > 400:
            self.parts = []
        self.parts = [*self.parts[-5:], (x, y, w, h)]
        self.show()
        hide_from_capture(self)
        self.raise_()
        self.fade.stop()
        self.fade.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k, start = ratio(self.screen_now), self.screen_now.geometry()
        strength = min(1.0, 2.5 * (self.fade.currentValue() or 0.0))
        for x, y, w, h in self.parts:
            # The frame stays on the screen, also when Claude was given all of it.
            box = QRectF((x - start.x()) / k, (y - start.y()) / k, w / k, h / k)
            box = box.intersected(QRectF(self.rect())).adjusted(2, 2, -2, -2)
            color = QLinearGradient(box.topLeft(), box.bottomRight())
            for at, name in ((0, self.skin.accent), (1, self.skin.glow)):
                c = QColor(name)
                c.setAlphaF(strength)
                color.setColorAt(at, c)
            p.setPen(QPen(color, 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box, 10, 10)
        if self.parts:
            font = QFont(self.font())
            font.setPixelSize(12)
            p.setFont(font)
            tag = QRectF(box.x() + 10, box.y() + 10, p.fontMetrics().horizontalAdvance(self.WORDS) + 18, 22)
            back = QColor(20, 18, 24)
            back.setAlphaF(0.85 * strength)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(back)
            p.drawRoundedRect(tag, 11, 11)
            p.setPen(QColor(255, 255, 255, round(255 * strength)))
            p.drawText(tag, Qt.AlignmentFlag.AlignCenter, self.WORDS)
