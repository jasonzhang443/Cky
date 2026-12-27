"""The bar, the approval question, our own pointer and the see-through layer for drawings.

Every color and size comes from a Skin (look.py), so the whole interface can change while it runs. Two things are
fixed on purpose: what Stop, Approve and Don't do it say, and that they are on screen whenever they are needed.
"""
import ctypes
import math
import sys
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QAbstractButton, QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
                               QWidget)

from . import NAME, pointer_art
from .look import Look, Skin, between, skin

FLOATING = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint)


def style(s: Skin, k: float) -> str:
    """The style sheet for a skin, k times the standard size."""
    def px(size):
        return f"{max(1, round(size * k))}px"
    letters = k * s.text_size
    font = f'font-family: "{s.font.replace(chr(34), "")}";' if s.font else ""
    return f"""
* {{ font-size: {round(14 * letters)}px; {font} }}
QDialog {{ background: {s.paper}; }}
QLabel {{ color: {s.ink}; background: transparent; }}
#said {{ color: {s.quiet}; font-size: {round(12.5 * letters)}px; }}
#ask {{ font-size: {round(15 * letters)}px; font-weight: 600; }}
QLineEdit {{ background: transparent; color: {s.ink}; border: none; border-radius: {px(10 * s.corners)};
  padding: {px(7)} {px(8)}; placeholder-text-color: {s.quiet};
  selection-background-color: {s.accent}; selection-color: {s.on_accent}; }}
QLineEdit:focus, QDialog QLineEdit {{ background: {s.raised}; }}
QPushButton {{ color: {s.ink}; background: {s.raised}; border: {px(2)} solid transparent;
  border-radius: {px(11 * s.corners)}; padding: {px(6)} {px(13)}; font-weight: 500; }}
QPushButton:hover {{ background: {s.line}; }}
QPushButton:focus {{ outline: none; border-color: {s.accent}; }}
#stop {{ background: {s.ink}; color: {s.paper}; font-weight: 600; }}
#stop:hover {{ background: {s.quiet}; }}
#approve, #connect {{ background: {s.accent}; color: {s.on_accent}; font-weight: 600; }}
#approve:focus, #connect:focus {{ border-color: {s.ink}; }}
"""


def hide_from_capture(widget: QWidget) -> None:
    """Keep our own windows out of what the live watcher sees (Windows 10 2004 and later)."""
    if sys.platform == "win32":
        ctypes.windll.user32.SetWindowDisplayAffinity(int(widget.winId()), 0x11)
    elif sys.platform == "darwin":
        import objc
        objc.objc_object(c_void_p=int(widget.winId())).window().setSharingType_(0)


def ratio(screen=None) -> float:
    """Pointer units per Qt unit. Windows moves the pointer in pixels, macOS in points like Qt."""
    return 1.0 if sys.platform == "darwin" else (screen or QApplication.primaryScreen()).devicePixelRatio()


def screen_at(area: dict | None):
    """The Qt screen that starts where the watched display does. Qt scales sizes, not starting points."""
    return next((s for s in QApplication.screens() if area and (s.geometry().x(), s.geometry().y())
                 == (area["left"], area["top"])), QApplication.primaryScreen())


class Mark(QAbstractButton):
    """The arrowhead in the bar, which is also the microphone button. Grey when off, sending out rings when listening."""
    SIDE = 36
    MODES = {"off": "Turn the microphone on"}

    def __init__(self):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.mode, self.skin, self.art, self.moving = "off", None, None, True
        self.timer = QTimer(self, interval=33, timeout=self.update)

    def wear(self, s: Skin, k: float, moving: bool):
        self.skin, self.k, self.moving, self.art = s, k, moving, None
        self.setFixedSize(round(self.SIDE * k), round(self.SIDE * k))
        self.set_mode(self.mode)

    def set_mode(self, mode: str):
        if mode != self.mode:
            self.art = None
        self.mode = mode
        self.setAccessibleName(f"Microphone: {mode}")
        self.setToolTip(self.MODES.get(mode, "Turn the microphone off"))
        self.timer.start() if self.moving and mode != "off" else self.timer.stop()
        self.update()

    def paintEvent(self, _):
        s, now, mid = self.skin, time.monotonic(), self.width() / 2
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(s.accent), 2 * self.k) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor(s.line if self.underMouse() else s.raised))
        inset = 1.5 * self.k
        round_by = mid * s.corners
        p.drawRoundedRect(QRectF(self.rect()).adjusted(inset, inset, -inset, -inset), round_by, round_by)
        if self.mode == "listening":
            p.setBrush(Qt.BrushStyle.NoBrush)
            for color, offset in ((s.glow, 0), (s.accent, .5)):
                t = (now / 1.5 + offset) % 1 if self.moving else .45 + offset * .8
                ring = QColor(color)
                ring.setAlphaF((1 - t) * .95)
                p.setPen(QPen(ring, 2.2 * self.k))
                p.drawEllipse(QPointF(mid, mid), mid * (.6 + .34 * t), mid * (.6 + .34 * t))
        size = .46 * self.k
        if self.art is None:
            colors = (s.quiet, s.quiet) if self.mode == "off" else (s.accent, s.glow)
            self.art = pointer_art.picture(*colors, size, self.devicePixelRatioF(), edge=False)
        if self.moving and self.mode == "loading":
            p.setOpacity(.55 + .45 * math.sin(now * 5))
        sway = math.sin(now * 6) * 1.4 * self.k if self.moving and self.mode == "working" else 0
        start = mid - (pointer_art.TIP + 14.5) * size + sway  # 14.5: from the tip to the middle of the arrowhead
        p.drawPixmap(QPointF(start, start), self.art)


class Glyph(QAbstractButton):
    """A small button with a drawn sign: a cross, or two arrows that open the bar out."""

    def __init__(self, sign: str, name: str):
        super().__init__()
        self.sign, self.skin = sign, None
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(name)
        self.setAccessibleName(name)

    def wear(self, s: Skin, k: float):
        self.skin, self.k = s, k
        self.setFixedSize(round(28 * k), round(28 * k))
        self.update()

    def paintEvent(self, _):
        s, k, mid = self.skin, self.k, self.width() / 2
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        over = self.underMouse() or self.hasFocus()
        if over:
            p.setPen(QPen(QColor(s.accent), 2 * k) if self.hasFocus() else Qt.PenStyle.NoPen)
            p.setBrush(QColor(s.raised))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(k, k, -k, -k), 9 * k * s.corners, 9 * k * s.corners)
        p.setPen(QPen(QColor(s.ink if over else s.quiet), 1.8 * k, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.translate(mid, mid)
        p.scale(k, k)
        if self.sign == "cross":
            p.drawLine(QPointF(-4.5, -4.5), QPointF(4.5, 4.5))
            p.drawLine(QPointF(-4.5, 4.5), QPointF(4.5, -4.5))
        else:
            for side in (-1, 1):
                p.drawPolyline([QPointF(side * 2.5, -4), QPointF(side * 6.5, 0), QPointF(side * 2.5, 4)])


class Bridge(QObject):
    """Carries calls from worker threads to the interface thread."""
    status = Signal(str)
    said = Signal(str)
    reply = Signal(str)
    failed = Signal(str)
    busy = Signal(bool)
    draw = Signal(list)
    ask = Signal(str)
    voice = Signal(str, str)
    toggle = Signal()
    aside = Signal(int, int)
    account = Signal(bool)
    glide = Signal(list)
    tap = Signal()
    look = Signal(object)


class Bar(QWidget):
    EDGE = 14        # between the bar and the edge of the screen. The shadow is drawn in this space.
    SMALLEST = 0.6   # how far the bar may shrink by itself so that all of it stays on screen
    CHANGE_MS = 180  # how long a change of look takes
    submitted, stopped, answered = Signal(str), Signal(), Signal(bool)
    mic_clicked, sign_in_clicked, quit_clicked, expand_clicked = Signal(), Signal(), Signal(), Signal()

    def __init__(self):
        super().__init__(None, FLOATING)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        # A Mac otherwise hides tool windows as soon as another app is in front.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setWindowTitle(NAME)
        self.working, self.mic, self.aside, self.box = False, "off", False, None
        self.typing = False  # whether the keyboard is with us; read by other threads
        self.look, self.dark = Look(), False
        self.skin = self._from = self._to = skin(self.look, self.dark)
        self.k, self._dressed = 1.0, None
        self._word, self._word_end = None, ""  # which of the look's own words the message line shows

        self.mark = Mark()
        self.mark.clicked.connect(self.mic_clicked)
        self.entry = QLineEdit()
        self.entry.returnPressed.connect(self._submit)
        self.stop = QPushButton("Stop", objectName="stop")
        self.stop.clicked.connect(self.stopped)
        self.expand = Glyph("expand", "Show the typing field")
        self.expand.clicked.connect(self.expand_clicked)
        self.close_button = Glyph("cross", f"Quit {NAME}")
        self.close_button.clicked.connect(self.quit_clicked)
        self.top = QHBoxLayout()
        for w in (self.mark, self.entry, self.stop, self.expand, self.close_button):
            self.top.addWidget(w, w is self.entry)
        self.top.insertStretch(2)
        self.rows = QVBoxLayout(self)
        self.rows.addLayout(self.top)

        self.said = QLabel(objectName="said", wordWrap=True)
        self.message = QLabel(wordWrap=True)
        self.question = QLabel(objectName="ask", wordWrap=True)
        for label in (self.said, self.message, self.question):
            label.setTextFormat(Qt.TextFormat.PlainText)
            self.rows.addWidget(label)
            label.hide()
        self.approve = QPushButton("Approve", objectName="approve")
        self.decline = QPushButton("Don't do it")
        self.approve.clicked.connect(lambda: self.answered.emit(True))
        self.decline.clicked.connect(lambda: self.answered.emit(False))
        self.choice = QHBoxLayout()
        self.choice.addWidget(self.approve)
        self.choice.addWidget(self.decline)
        self.choice.addStretch()
        self.rows.addLayout(self.choice)
        self.sign_in = QPushButton("Connect Claude", objectName="connect")
        self.sign_in.clicked.connect(self.sign_in_clicked)
        self.rows.addWidget(self.sign_in)
        for w in (self.stop, self.approve, self.decline, self.sign_in):
            w.hide()

        self.light = QTimer(self, interval=33, timeout=self.update)  # the light that runs around the bar
        self.change = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=self.CHANGE_MS)
        self.change.valueChanged.connect(self._part_way)
        self._waiting = QTimer(self, interval=0, singleShot=True, timeout=self._arrange)
        self.set_look(self.look, self.dark)
        self.entry.setFocus()

    # The look
    def set_look(self, look: Look, dark: bool):
        """Changes to another look at once, in one short movement."""
        if look.place != self.look.place:
            self.aside = False
        self.look, self.dark = look, dark
        self.entry.setPlaceholderText(look.word("hint"))
        self.entry.setAccessibleName(look.word("hint"))
        if self._word:
            self.message.setText(look.word(self._word) + self._word_end)
        self.entry.setVisible(not look.compact)
        self.expand.setVisible(look.compact)
        self._from, self._to = self.skin, skin(look, dark)
        self.change.stop()
        if look.motion and self.isVisible() and self._from != self._to:
            self.change.start()
        else:
            self._part_way(1.0)
        self._set_light()

    def _part_way(self, part: float):
        self.skin = between(self._from, self._to, part)
        self._arrange()

    def _dress(self, k: float):
        s = self.skin
        if self._dressed == (s, k, self.look.compact, self.look.motion):
            return
        self._dressed, self.k = (s, k, self.look.compact, self.look.motion), k
        self.setStyleSheet(style(s, k))
        inside = self.EDGE + round(9 * k)
        self.rows.setContentsMargins(inside, inside, inside, inside)
        self.rows.setSpacing(round(7 * k))
        for row in (self.top, self.choice):
            row.setSpacing(round(8 * k))
        for label in (self.said, self.message, self.question):
            label.setContentsMargins(round(6 * k), 0, round(6 * k), round(3 * k))
        self.mark.wear(s, k, self.look.motion)
        self.expand.wear(s, k)
        self.close_button.wear(s, k)
        self.update()

    def _arrange(self):
        """Fits the window to what it shows. If that is too much for the screen, a question comes before the other
        texts, and then everything gets smaller and the bar wider, so that no button is ever out of reach."""
        area, k, wide = QApplication.primaryScreen().availableGeometry(), self.skin.scale, self.skin.width
        asking = bool(self.question.text())
        if self.look.compact:
            wide = min(wide, 340 if asking else 270)
        crowded = False
        while True:
            self._dress(k)
            for label in (self.said, self.message):
                label.setVisible(bool(label.text()) and not (crowded and asking))
            self.rows.invalidate()
            self.rows.activate()
            width = min(max(round(wide * k) + 2 * self.EDGE, self.rows.totalMinimumSize().width()), area.width())
            height = self.rows.totalHeightForWidth(width) if self.rows.hasHeightForWidth() else self.rows.totalSizeHint().height()
            fits = height <= area.height() and self.rows.totalMinimumSize().width() <= width
            if fits or k <= self.SMALLEST and wide * k >= area.width():
                break
            if crowded or not asking:
                k, wide = max(min(k, self.SMALLEST), k * .9), wide * 1.25
            crowded = True
        self.setFixedSize(width, height)
        self.place()

    def _fit(self):
        self._waiting.start()

    def paintEvent(self, _):
        s, k = self.skin, self.k
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(self.rect()).adjusted(self.EDGE, self.EDGE, -self.EDGE, -self.EDGE)
        corner = 3 + 24 * k * s.corners
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(1, 11):  # a soft shadow, a little lower
            p.setBrush(QColor(12, 8, 24, 7))
            p.drawRoundedRect(card.adjusted(-i, 2 - i, i, 3 + i).intersected(QRectF(self.rect())), corner + i, corner + i)
        # Solid while a question is open, so that nothing behind it makes it harder to read.
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        paper = QColor(s.paper)
        paper.setAlphaF(1.0 if self.question.text() else s.opacity)
        p.setBrush(paper)
        p.setPen(QPen(QColor(s.line), 1))
        p.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), corner, corner)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        lively = self.working or bool(self.question.text())
        thick = (2.2 if lively else 1.4) * k
        inset = thick / 2
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.look.motion and self.working:
            around = QConicalGradient(card.center(), -time.monotonic() * 150 % 360)
            clear = QColor(s.accent)
            clear.setAlphaF(0)
            for at, color in ((0, clear), (.12, s.glow), (.26, s.accent), (.30, clear), (.5, clear), (.62, s.glow), (.76, s.accent), (.8, clear), (1, clear)):
                around.setColorAt(at, QColor(color))
        else:
            around = QLinearGradient(card.topLeft(), card.bottomRight())
            for at, color in ((0, s.accent), (1, s.glow)):
                color = QColor(color)
                color.setAlphaF(1 if lively else .6)
                around.setColorAt(at, color)
        p.setPen(QPen(around, thick))
        p.drawRoundedRect(card.adjusted(inset, inset, -inset, -inset), corner - inset, corner - inset)

    def _set_light(self):
        self.light.start() if self.working and self.look.motion else self.light.stop()
        self.update()

    # Where it is
    def place(self):
        area = QApplication.primaryScreen().availableGeometry()
        down, across = self.look.place.split()
        if self.aside:  # out of the way of the work: the other side, or up or down from the center
            if across == "center":
                down = "bottom" if down == "top" else "top"
            else:
                across = "left" if across == "right" else "right"
        free_x, free_y = area.width() - self.width(), area.height() - self.height()
        self.move(area.left() + max(0, {"left": 0, "center": free_x // 2, "right": free_x}[across]),
                  area.top() + max(0, {"top": 0, "middle": free_y // 2, "bottom": free_y}[down]))

    def _remember_place(self):
        # Other threads read this, and they must not ask Qt directly. The shadow does not count.
        g, r, e = self.frameGeometry(), ratio(), self.EDGE
        self.box = tuple(round(v * r) for v in (g.x() + e, g.y() + e, g.width() - 2 * e, g.height() - 2 * e)) \
            if self.isVisible() else None

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ActivationChange:
            self.typing = self.isActiveWindow()
        super().changeEvent(event)

    def moveEvent(self, event):
        self._remember_place()

    def resizeEvent(self, event):
        self._remember_place()

    def hideEvent(self, event):
        self.box = None

    def covers(self, x: int, y: int) -> bool:
        if not (box := self.box):
            return False
        return box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]

    def move_aside(self, x: int, y: int):
        """Switch sides when the work needs to click where the bar sits."""
        if self.covers(x, y):
            self.aside = not self.aside
            self.place()

    # What it shows
    def _submit(self):
        if text := self.entry.text().strip():
            self.entry.clear()
            self.submitted.emit(text)

    def _text(self, label: QLabel, text: str):
        if label is self.message:
            self._word = None
        text = text if len(text) <= 700 else text[:700] + "…"
        label.setText(text)
        label.setVisible(bool(text))
        self._fit()

    def show_word(self, key: str, end: str = ""):
        """One of the short texts that the person can reword (look.WORDS). It follows when they do."""
        self._text(self.message, self.look.word(key) + end)
        self._word, self._word_end = key, end

    def show_status(self, text):
        self._text(self.message, text)

    def show_said(self, text):
        self._text(self.said, f"“{text}”")
        self._text(self.message, "")

    def show_failed(self, text):
        self._text(self.message, "⚠ " + text)

    def set_busy(self, on: bool):
        self.working = on
        self.stop.setVisible(on)
        self._refresh_mark()
        self._set_light()
        self._fit()

    def set_voice(self, state: str, detail: str):
        if state == "error":
            self.mic = "off"
            self.show_failed(detail)
        else:
            self.mic = state
            if state == "loading":
                self.show_status(detail or "Getting speech ready. The first time takes a minute.")
            elif state in ("listening", "off"):
                self.show_word(state)
        self._refresh_mark()

    def _refresh_mark(self):
        self.mark.set_mode("working" if self.working else self.mic)

    def show_question(self, summary: str):
        self._text(self.question, f"OK to do this? {summary}" if summary else "")
        self.approve.setVisible(bool(summary))
        self.decline.setVisible(bool(summary))
        self.update()
        self._fit()

    def set_account(self, signed_in: bool):
        self.sign_in.setVisible(not signed_in)
        self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        hide_from_capture(self)
        self._arrange()
        self._remember_place()


class Cursor(QWidget):
    """Our own pointer. It is only a picture: clicks pass through it, and the watcher does not see it."""
    STAY_MS = 2500      # how long it stays after the last move once the work is done

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        for attribute in (Qt.WidgetAttribute.WA_TranslucentBackground, Qt.WidgetAttribute.WA_ShowWithoutActivating,
                          Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow):
            self.setAttribute(attribute)
        self.wear(skin(Look(), False))
        self.points, self.began, self.tapped, self.kept, self.ready = [], 0.0, -9.0, False, False
        self.timer = QTimer(self, interval=8, timeout=self._tick, timerType=Qt.TimerType.PreciseTimer)
        self.rest = QTimer(self, interval=self.STAY_MS, singleShot=True, timeout=self.hide)

    def wear(self, s: Skin):
        """Takes on a skin, even in the middle of a move, with the tip staying where it is."""
        at = (self.x() + self.tip, self.y() + self.tip) if self.isVisible() else None
        self.skin, self.art = s, None
        self.tip = round(pointer_art.TIP * s.pointer_scale)
        self.resize(math.ceil(pointer_art.SIZE * s.pointer_scale), math.ceil(pointer_art.SIZE * s.pointer_scale))
        if at:
            self.move(at[0] - self.tip, at[1] - self.tip)
        self.update()

    def glide(self, points: list):
        self.points, self.began = points, time.perf_counter()
        self._put(points[0])
        if not self.isVisible():
            self.show()
        if not self.ready:
            self.ready = True
            hide_from_capture(self)
            if sys.platform == "darwin":
                import objc
                # On every desktop, and beside full-screen apps.
                objc.objc_object(c_void_p=int(self.winId())).window().setCollectionBehavior_(1 | 1 << 4 | 1 << 8)
        self.raise_()
        self.timer.start()
        self._rest()

    def tap(self):
        self.tapped = time.perf_counter()
        self.timer.start()

    def keep(self, on: bool):
        """Stay in view for as long as the model works."""
        self.kept = on
        self._rest()

    def _rest(self):
        self.rest.stop() if self.kept else self.rest.start()

    def _put(self, point):
        r = ratio()
        self.move(round(point[0] / r) - self.tip, round(point[1] / r) - self.tip)

    def _tick(self):
        now = time.perf_counter()
        n = int((now - self.began) * 120)
        if self.points:
            self._put(self.points[min(n, len(self.points) - 1)])
            if n >= len(self.points):
                self.points = []
        if now - self.tapped < 0.4:
            self.update()
        elif not self.points:
            self.update()
            self.timer.stop()

    def paintEvent(self, _):
        s, screen = self.skin, self.devicePixelRatioF()
        if self.art is None or self.art.devicePixelRatio() != screen:
            self.art = pointer_art.picture(s.pointer, s.pointer_glow, s.pointer_scale, screen)
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(self.tip, self.tip)
        since = (time.perf_counter() - self.tapped) / 0.4
        if since < 1:
            p.save()
            p.scale(s.pointer_scale, s.pointer_scale)
            pointer_art.ripple(p, s.pointer, s.pointer_glow, since)
            p.restore()
            press = 1 - 0.14 * math.sin(math.pi * min(1, since / 0.6))  # dips and springs back
            p.scale(press, press)
        p.drawPixmap(QPointF(-pointer_art.TIP * s.pointer_scale, -pointer_art.TIP * s.pointer_scale), self.art)


class Overlay(QWidget):
    """Lets the assistant point at things. Clicks pass straight through it."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        # A Mac otherwise hides tool windows as soon as another app is in front.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.area = lambda: None  # gives the display that is being watched
        self.screen_now = QApplication.primaryScreen()
        self.setGeometry(self.screen_now.geometry())
        self.shapes, self.skin = [], skin(Look(), False)

    def wear(self, s: Skin):
        self.skin = s
        self.update()

    def set_shapes(self, shapes: list):
        self.shapes = shapes
        if shapes:
            self.screen_now = screen_at(self.area())
            self.setGeometry(self.screen_now.geometry())
            self.show()
            hide_from_capture(self)
            self.raise_()
            self.update()
        else:
            self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale, start = ratio(self.screen_now), self.screen_now.geometry()
        p.scale(1 / scale, 1 / scale)
        p.translate(-start.x(), -start.y())
        for s in self.shapes:
            color = QColor(s.get("color", self.skin.accent))
            color = color if color.isValid() else QColor(self.skin.accent)
            p.setPen(QPen(color, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            x, y = float(s.get("x", 0)), float(s.get("y", 0))
            w, h = float(s.get("w", 60)), float(s.get("h", 40))
            kind, below = s["kind"], y + h / 2 + 12
            if kind == "circle":
                r = float(s.get("radius", 0))
                rx, ry = (r, r) if r else (w / 2 + 14, h / 2 + 12)
                p.drawEllipse(QPointF(x, y), rx, ry)
                below = y + ry + 8
            elif kind == "box":
                if "to_x" in s and "to_y" in s:
                    rect = QRectF(QPointF(x, y), QPointF(float(s["to_x"]), float(s["to_y"]))).normalized()
                else:
                    rect = QRectF(x - w / 2 - 6, y - h / 2 - 6, w + 12, h + 12)
                p.drawRoundedRect(rect, 6, 6)
                below = rect.bottom() + 8
            elif kind == "arrow":
                # Points at to_x,to_y when given, otherwise at x,y from the lower left.
                tip = QPointF(float(s.get("to_x", x)), float(s.get("to_y", y)))
                tail = QPointF(x, y) if "to_x" in s else tip + QPointF(-90, 90)
                angle = math.atan2(tip.y() - tail.y(), tip.x() - tail.x())
                p.drawLine(tail, tip)
                p.setBrush(color)
                p.drawPolygon(QPolygonF([tip, *(tip - QPointF(math.cos(angle + a) * 20, math.sin(angle + a) * 20)
                                                for a in (0.45, -0.45))]))
                below = tail.y() + 8
            if text := str(s.get("text", "")):
                self._label(p, x, below if kind != "label" else y, text, color)

    def _label(self, p, x, y, text, color):
        font = QFont(self.font())
        if self.skin.font:
            font.setFamily(self.skin.font)
        font.setPixelSize(round(16 * self.skin.text_size * ratio(self.screen_now)))
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        size = QFontMetricsF(p.font(), self).boundingRect(QRectF(0, 0, 420, 1000), Qt.TextFlag.TextWordWrap, text)
        box = QRectF(0, 0, size.width() + 22, size.height() + 14)
        start, scale = self.screen_now.geometry(), ratio(self.screen_now)
        left, top = start.x() + 4, start.y() + 4
        right, bottom = start.x() + self.width() * scale, start.y() + self.height() * scale
        box.moveTo(max(left, min(x - box.width() / 2, right - box.width() - 4)),
                   max(top, min(y, bottom - box.height() - 4)))
        p.setPen(QPen(color, 2 * scale))
        p.setBrush(QColor(self.skin.paper))
        p.drawRoundedRect(box, 10 * scale * self.skin.corners, 10 * scale * self.skin.corners)
        p.setPen(QColor(self.skin.ink))
        p.drawText(box.adjusted(11, 7, -11, -7), Qt.TextFlag.TextWordWrap, text)
