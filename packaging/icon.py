"""Draws the app icon: three rising lines of air and a pointer. Run: python packaging/icon.py"""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF

app = QGuiApplication([])
size = 1024
image = QImage(size, size, QImage.Format.Format_ARGB32)
image.fill(Qt.GlobalColor.transparent)
p = QPainter(image)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
sky = QLinearGradient(0, 100, 0, 924)
sky.setColorAt(0, QColor("#1f4568"))
sky.setColorAt(1, QColor("#122a41"))
p.setBrush(sky)
p.setPen(Qt.PenStyle.NoPen)
p.drawRoundedRect(QRectF(100, 100, 824, 824), 185, 185)
for x, bottom, top, color in ((300, 770, 420, "#1c8c7c"), (450, 810, 300, "#35b8a3"), (600, 770, 520, "#1c8c7c")):
    air = QPainterPath(QPointF(x, bottom))
    air.cubicTo(x - 90, bottom - (bottom - top) * 0.35, x + 90, bottom - (bottom - top) * 0.65, x, top)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(color), 52, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(air)
p.translate(560, 235)
p.setBrush(QColor("#d9572b"))
p.setPen(QPen(QColor("#f7f3ea"), 26, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
p.drawPolygon(QPolygonF([QPointF(*xy) for xy in ((0, 0), (0, 300), (72, 236), (122, 346), (176, 322), (127, 214), (222, 206))]))
p.end()
image.save(str(Path(__file__).parent / "icon.png"))
