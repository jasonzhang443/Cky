"""The picture of our own pointer: a flat dot in two colors, or another shape or texture if the person asks for one.

It is painted once for each size and look, so moving it costs nothing extra. It has no dark outline. A soft glow in
its own second color keeps it apart from what is behind it.
"""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap,
                           QPolygonF, QRadialGradient, QTransform)

TIP, SIZE = 34, 96  # where the spot that clicks is inside the picture, and the picture's size
_K = 1.5            # the shapes below are in smaller units
_ROUND = Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
# These click with their tip, at 0,0. The others click with their middle.
_TIPPED = {
    "arrow": ((0, 0), (6.6, 19.5), (10.2, 10.2), (19.5, 6.6)),
    "classic": ((0, 0), (0, 19), (4.6, 14.9), (8, 22), (11.2, 20.5), (8, 13.6), (14, 13.4)),
    "triangle": ((0, 0), (5, 18.5), (18.5, 5)),
}


def middle(kind: str) -> float:
    """How far the shape's middle is from the spot that clicks, to the right and down, in pixels at standard size."""
    return {"arrow": 14.5, "classic": 14, "triangle": 14.5, "drop": 16}.get(kind, 0)


def shape(kind: str, grow: float = 0) -> QPainterPath:
    """The outline of a shape, made larger by grow on every side."""
    path = QPainterPath()
    if kind in ("circle", "ring"):
        r = 7.6 if kind == "circle" else 9
        path.addEllipse(QPointF(0, 0), r + grow, r + grow)
        if kind == "ring" and 5 - grow > 0:
            path.addEllipse(QPointF(0, 0), 5 - grow, 5 - grow)
        return path
    big, soft = 32, 1.5  # worked out large, because Qt draws small round corners as a few straight lines
    if kind in _TIPPED:
        path.addPolygon(QPolygonF([QPointF(x + 2.2, y + 2.2) * big for x, y in _TIPPED[kind]]))
    elif kind == "drop":
        points = [QPointF(x, y) * big for x, y in ((1.8, 1.8), (10, 1.8), (18.4, 4), (18.4, 11), (18.4, 15.6), (15.6, 18.4),
                                                    (11, 18.4), (4, 18.4), (1.8, 10), (1.8, 1.8))]
        path.moveTo(points[0])
        for i in (1, 4, 7):
            path.cubicTo(*points[i:i + 3])
    elif kind == "heart":
        points = [QPointF(x, y) * big for x, y in ((0, 9.4), (-4, 6), (-10.4, 2), (-9.8, -3.6), (-9.2, -8.6), (-2.6, -9.6), (0, -4.6),
                                                    (2.6, -9.6), (9.2, -8.6), (9.8, -3.6), (10.4, 2), (4, 6), (0, 9.4))]
        path.moveTo(points[0])
        for i in (1, 4, 7, 10):
            path.cubicTo(*points[i:i + 3])
    elif kind == "star":
        path.addPolygon(QPolygonF([QPointF(math.sin(math.pi * i / 5), -math.cos(math.pi * i / 5)) * (10.5 if i % 2 == 0 else 5) * big
                                   for i in range(10)]))
    else:  # diamond
        path.addPolygon(QPolygonF([QPointF(x, y) * big for x, y in ((0, -10), (9, 0), (0, 10), (-9, 0))]))
    path.closeSubpath()
    if (edge := soft + grow) > 0:
        stroker = QPainterPathStroker(QPen(QColor("black"), 2 * edge * big, *_ROUND))
        path = path.united(stroker.createStroke(path))
    elif edge < 0:
        stroker = QPainterPathStroker(QPen(QColor("black"), -2 * edge * big, *_ROUND))
        path = path.subtracted(stroker.createStroke(path))
    return QTransform.fromScale(1 / big, 1 / big).map(path)


def _tint(color, alpha: float) -> QColor:
    color = QColor(color)
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


def _surface(p: QPainter, main: str, glow: str, texture: str, relief: float, kind: str) -> None:
    """Fills an area of about 24 by 24 units. The shape is cut out of it later."""
    area = QRectF(-3, -3, 30, 30)
    if texture == "smooth":  # flat: the first color, with the second around it
        p.translate(*((0, 0) if middle(kind) else (11, 11)))
        p.fillRect(QRectF(-30, -30, 70, 70), QColor(glow))
        p.fillPath(shape(kind, -2.3 if kind == "circle" else -1.5), QColor(main))
        return
    fill = QLinearGradient(1, 1, 18, 16)
    fill.setColorAt(0, QColor(main).lighter(114))
    fill.setColorAt(.42, QColor(main))
    fill.setColorAt(1, QColor(glow))
    p.fillRect(area, fill)
    light, dark = "#ffffff", "#2a0f3d"
    p.setBrush(Qt.BrushStyle.NoBrush)
    if texture == "feather":
        # The face below the middle line lies in shade. Ridges bend back from the tip, each with a lit and a shaded side.
        face = QPainterPath()
        face.addPolygon(QPolygonF([QPointF(-2, -2), QPointF(26, 26), QPointF(14, 28), QPointF(-2, 28)]))
        shade = QLinearGradient(2, 4, 9, 22)
        shade.setColorAt(0, _tint(glow, .30))
        shade.setColorAt(1, _tint(QColor(glow).darker(135), .92))
        p.fillPath(face, shade)
        for i, r in enumerate((3.2, 6.2, 9.2, 12.2, 15.2, 18.2, 21.2, 24.2)):
            for off, color, alpha in ((0, light, .42 - i * .03), (.75, dark, .26)):
                p.setPen(QPen(_tint(color, alpha * relief), .62, *_ROUND))
                for flip in (False, True):
                    ridge = QPainterPath(QPointF(*((r + off) * .72,) * 2))
                    a, b = QPointF((r + off) * .93, (r + off) * .60), QPointF((r + off) * 1.22, (r + off) * .20)
                    if flip:
                        a, b = QPointF(a.y(), a.x()), QPointF(b.y(), b.x())
                    ridge.quadTo(a, b)
                    p.drawPath(ridge)
        p.setPen(QPen(_tint(light, .5 * relief), .7, *_ROUND))
        p.drawLine(QPointF(2.6, 2.6), QPointF(24, 24))
    elif texture == "stripes":
        p.setPen(QPen(_tint(light, .55 * relief), 1.7))
        for i in range(-24, 28, 5):
            p.drawLine(QPointF(i, 26), QPointF(i + 28, -2))
    elif texture == "waves":
        p.setPen(QPen(_tint(light, .55 * relief), 1.1, *_ROUND))
        for y in range(-2, 28, 4):
            p.drawPolyline(QPolygonF([QPointF(x / 2, y + 1.2 * math.sin(x / 2 * .9)) for x in range(-6, 56)]))
    elif texture == "dots":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_tint(light, .62 * relief))
        for row in range(-1, 9):
            for column in range(-1, 9):
                p.drawEllipse(QPointF(column * 4 + row % 2 * 2 - 1, row * 3.4 - 1), .95, .95)
    elif texture == "checks":
        for row in range(-1, 9):
            for column in range(-1, 9):
                if (row + column) % 2:
                    p.fillRect(QRectF(column * 3.6 - 1, row * 3.6 - 1, 3.6, 3.6), _tint(light, .42 * relief))
    chance = random.Random(7)
    p.setPen(Qt.PenStyle.NoPen)
    if texture in ("feather", "grain"):
        strong = 1.0 if texture == "feather" else 2.6
        for _ in range(900):
            x, y, lit = chance.uniform(-2, 26), chance.uniform(-2, 26), chance.random() < .55
            p.setBrush(_tint(light if lit else dark, chance.uniform(.05, .24) * strong * relief))
            size = .17 if texture == "feather" else .26
            p.drawEllipse(QPointF(x, y), size, size)
    elif texture == "sparkle":
        for _ in range(34):
            x, y, r = chance.uniform(-1, 24), chance.uniform(-1, 24), chance.uniform(.7, 2.2)
            p.setBrush(_tint(light, chance.uniform(.45, 1) * relief))
            star = QPainterPath(QPointF(x, y - r))
            for cx, cy in ((x + r, y), (x, y + r), (x - r, y), (x, y - r)):
                star.quadTo(QPointF(x, y), QPointF(cx, cy))
            p.drawPath(star)
    shine = QRadialGradient(QPointF(9, 3), 10)
    shine.setColorAt(0, _tint("#fff3e6", .42))
    shine.setColorAt(1, _tint("#fff3e6", 0))
    p.fillRect(area, shine)


def picture(main: str, glow: str, scale: float, dpr: float, kind: str = "circle", texture: str = "smooth",
            relief: float = 1.0, edge: str = "", halo: bool = True) -> QPixmap:
    """The pointer at this size. The spot that clicks is TIP * scale from the top left."""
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

    def around(p):
        if halo:
            for step in range(8):
                p.fillPath(shape(kind, .5 + step * .62 + (1.6 if edge else 0)), _tint(glow, .055))
        if edge:
            p.fillPath(shape(kind, 1.6), QColor(edge))

    def surface(p):
        if not middle(kind):
            p.translate(-11, -11)
        _surface(p, main, glow, texture, relief, kind)

    whole, body = layer(around), layer(surface)
    cut = layer(lambda p: p.fillPath(shape(kind), QColor("white")))
    p = QPainter(body)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    p.drawPixmap(0, 0, cut)
    p.end()
    p = QPainter(whole)
    p.drawPixmap(0, 0, body)
    p.end()
    whole.setDevicePixelRatio(dpr)
    return whole


def click(p: QPainter, kind: str, main: str, glow: str, since: float) -> None:
    """What a click looks like, around 0,0. since runs from 0 to 1."""
    p.setBrush(Qt.BrushStyle.NoBrush)
    out = 1 - (1 - since) ** 3
    if kind == "rings":  # one after the other
        for color, late, reach in ((glow, 0, 29), (main, .16, 23)):
            t = (since - late) / (1 - late)
            if 0 < t < 1:
                r = 1 + reach * (1 - (1 - t) ** 3)
                p.setPen(QPen(_tint(color, .9 * (1 - t)), 1 + 4 * (1 - t)))
                p.drawEllipse(QPointF(0, 0), r, r)
    elif kind == "burst":
        for i in range(12):
            angle, far = math.pi * i / 6, (1 if i % 2 else .74)
            along = QPointF(math.cos(angle), math.sin(angle))
            p.setPen(QPen(_tint(main if i % 2 else glow, 1 - since), 3.2, *_ROUND))
            p.drawLine(along * ((9 + 20 * out) * far), along * ((13 + 20 * out - 5 * since) * far))
    elif kind == "pulse":
        spread = QRadialGradient(QPointF(0, 0), 8 + 24 * out)
        spread.setColorAt(0, _tint(main, .75 * (1 - since)))
        spread.setColorAt(.6, _tint(glow, .5 * (1 - since)))
        spread.setColorAt(1, _tint(glow, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(spread)
        p.drawEllipse(QPointF(0, 0), 8 + 24 * out, 8 + 24 * out)
