"""The picture of our own pointer: a rounded arrowhead with two faces, feather-like ridges and a fine grain.

It is painted once for each size and pair of colors, so moving it costs nothing extra.
"""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap,
                           QPolygonF, QRadialGradient, QTransform)

TIP, SIZE = 32, 92  # where the tip is inside the picture, and the picture's size
_K = 1.5            # the outline below is in smaller units
_POINTS = ((0, 0), (6.6, 19.5), (10.2, 10.2), (19.5, 6.6))
_ROUND = Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin


def shape(round_by: float = 3) -> QPainterPath:
    """The arrowhead with rounded corners. Its outer edge touches 0,0."""
    big = 32  # worked out large, because Qt draws small round corners as a few straight lines
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(x + 2.2, y + 2.2) * big for x, y in _POINTS]))
    path.closeSubpath()
    stroker = QPainterPathStroker(QPen(QColor("black"), round_by * big, *_ROUND))
    return QTransform.fromScale(1 / big, 1 / big).map(path.united(stroker.createStroke(path)))


def _tint(color, alpha: float) -> QColor:
    color = QColor(color)
    color.setAlphaF(alpha)
    return color


def _surface(p: QPainter, main: str, glow: str) -> None:
    fill = QLinearGradient(1, 1, 18, 16)
    fill.setColorAt(0, QColor(main).lighter(114))
    fill.setColorAt(.42, QColor(main))
    fill.setColorAt(1, QColor(glow))
    p.fillRect(QRectF(-2, -2, 28, 28), fill)
    # The face below the ridge lies in shade and takes on the second color.
    face = QPainterPath()
    face.addPolygon(QPolygonF([QPointF(-2, -2), QPointF(14, 14), QPointF(14, 28), QPointF(-2, 28)]))
    shade = QLinearGradient(2, 4, 9, 22)
    shade.setColorAt(0, _tint(glow, .30))
    shade.setColorAt(1, _tint(QColor(glow).darker(135), .92))
    p.fillPath(face, shade)
    # Ridges, bent back from the tip like a feather. Each has a lit and a shaded side.
    p.setBrush(Qt.BrushStyle.NoBrush)
    for i, r in enumerate((6.2, 9.2, 12.2, 15.2, 18.2, 21.2)):
        for off, color, alpha in ((0, "#ffffff", .42 - i * .03), (.75, "#2a0f3d", .26)):
            p.setPen(QPen(_tint(color, alpha), .62, *_ROUND))
            for flip in (False, True):
                ridge = QPainterPath(QPointF(*((r + off) * .72,) * 2))
                a, b = QPointF((r + off) * .93, (r + off) * .60), QPointF((r + off) * 1.22, (r + off) * .20)
                if flip:
                    a, b = QPointF(a.y(), a.x()), QPointF(b.y(), b.x())
                ridge.quadTo(a, b)
                p.drawPath(ridge)
    grain = random.Random(7)
    p.setPen(Qt.PenStyle.NoPen)
    for _ in range(900):
        x, y, light = grain.uniform(0, 24), grain.uniform(0, 24), grain.random() < .55
        p.setBrush(_tint("#ffffff" if light else "#240a35", grain.uniform(.05, .24)))
        p.drawEllipse(QPointF(x, y), .17, .17)
    # The ridge line, and light falling on the upper edge.
    p.setPen(QPen(_tint("#ffffff", .55), .7, *_ROUND))
    p.drawLine(QPointF(2.6, 2.6), QPointF(12.4, 12.4))
    shine = QRadialGradient(QPointF(9, 3), 10)
    shine.setColorAt(0, _tint("#fff3e6", .50))
    shine.setColorAt(1, _tint("#fff3e6", 0))
    p.fillRect(QRectF(-2, -2, 28, 28), shine)


def picture(main: str, glow: str, scale: float, dpr: float, edge: bool = True) -> QPixmap:
    """The pointer at this size, with its tip TIP * scale from the top left. edge adds the white outline and shadow."""
    side = math.ceil(SIZE * scale * dpr)

    def layer(draw) -> QPixmap:
        made = QPixmap(side, side)
        made.fill(Qt.GlobalColor.transparent)
        p = QPainter(made)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(dpr * scale, dpr * scale)
        p.translate(TIP, TIP)
        p.scale(_K, _K)
        draw(p)
        p.end()
        return made

    def outline(p):
        for step in range(8):  # a soft shadow, a little lower
            p.fillPath(shape(5 + step).translated(.6, 1.7), _tint("#1c1024", .035))
        p.fillPath(shape(6), QColor("white"))

    whole = layer(outline if edge else lambda p: None)
    body, cut = layer(lambda p: _surface(p, main, glow)), layer(lambda p: p.fillPath(shape(), QColor("white")))
    p = QPainter(body)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    p.drawPixmap(0, 0, cut)
    p.end()
    p = QPainter(whole)
    p.drawPixmap(0, 0, body)
    p.end()
    whole.setDevicePixelRatio(dpr)
    return whole


def ripple(p: QPainter, main: str, glow: str, since: float) -> None:
    """Two rings that leave the tip one after the other. since runs from 0 to 1."""
    p.setBrush(Qt.BrushStyle.NoBrush)
    for color, late, reach in ((glow, 0, 27), (main, .16, 20)):
        t = (since - late) / (1 - late)
        if 0 < t < 1:
            out = 1 - (1 - t) ** 3
            p.setPen(QPen(_tint(color, .9 * (1 - t)), 1 + 4 * (1 - t)))
            p.drawEllipse(QPointF(0, 0), 3 + reach * out - 2, 3 + reach * out - 2)
