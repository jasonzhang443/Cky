"""The bar, the approval question, our own pointer and the see-through layer for drawings.

Every color and size comes from a Skin (look.py), so the whole interface can change while it runs. Two things are
fixed on purpose: what Stop, Approve and Don't do it say, and that they are on screen whenever they are needed.
"""
import ctypes
import math
import sys
import time

from PySide6.QtCore import QEvent, QMimeData, QObject, QPoint, QPointF, QRect, QRectF, Qt, QThread, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QAbstractButton, QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
                               QWidget)

from . import NAME, pointer_art
from .look import Look, Skin, between, skin
from .motion import path

FLOATING = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint)


def style(s: Skin, k: float) -> str:
    """The style sheet for a skin, k times the standard size."""
    def px(size):
        return f"{max(1, round(size * k))}px"
    letters, quiet = k * s.text_size, s.ink if clearing(s) else s.quiet
    font = f'font-family: "{s.font.replace(chr(34), "")}";' if s.font else ""
    return f"""
* {{ font-size: {round(14 * letters)}px; {font} }}
QDialog {{ background: {s.paper}; }}
QLabel {{ color: {s.ink}; background: transparent; }}
#said {{ color: {quiet}; font-size: {round(12.5 * letters)}px; }}
#ask {{ font-size: {round(15 * letters)}px; font-weight: 600; }}
QLineEdit {{ background: transparent; color: {s.ink}; border: none; border-radius: {px(10 * s.corners)};
  padding: {px(7)} {px(8)}; placeholder-text-color: {quiet};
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


def pixels(box: QRect) -> tuple[int, int, int, int]:
    """A place in Qt's units as pointer units. Every screen has its own ratio, counted from its own corner."""
    screen = QApplication.screenAt(box.center()) or QApplication.primaryScreen()
    r, start = ratio(screen), screen.geometry().topLeft()
    return (round(start.x() + (box.x() - start.x()) * r), round(start.y() + (box.y() - start.y()) * r),
            round(box.width() * r), round(box.height() * r))


def from_pixels(x: float, y: float) -> QPointF:
    """The other way round."""
    for screen in (QApplication.primaryScreen(), *QApplication.screens()):
        g, r = screen.geometry(), ratio(screen)
        if 0 <= x - g.x() < g.width() * r and 0 <= y - g.y() < g.height() * r:
            break
    else:
        g, r = QApplication.primaryScreen().geometry(), ratio()
    return QPointF(g.x() + (x - g.x()) / r, g.y() + (y - g.y()) / r)


def screen_at(area: dict | None):
    """The Qt screen that starts where the watched display does. Qt scales sizes, not starting points."""
    return next((s for s in QApplication.screens() if area and (s.geometry().x(), s.geometry().y())
                 == (area["left"], area["top"])), QApplication.primaryScreen())


def draw_halo(widget: QWidget, draw) -> None:
    """Repeats a widget's text in the background's color just around itself, so that it stays clear over anything.

    draw(painter, offset) draws the text once. The result is kept, because the bar repaints often while it works.
    """
    strength = clearing(widget.skin)
    if widget.solid() or not strength:
        return
    key = (widget.text(), widget.size(), widget.skin, widget.k, widget.devicePixelRatioF(), draw(None, None))
    if getattr(widget, "halo", (None,))[0] != key:
        made = QPixmap(widget.size() * widget.devicePixelRatioF())
        made.setDevicePixelRatio(widget.devicePixelRatioF())
        made.fill(Qt.GlobalColor.transparent)
        p, color = QPainter(made), QColor(widget.skin.paper)
        p.setFont(widget.font())
        for reach, alpha in ((4.6, .22), (3, .5), (1.6, 1)):
            color.setAlphaF(alpha * strength)
            p.setPen(color)
            for i in range(12):
                draw(p, QPointF(math.cos(i * math.pi / 6), math.sin(i * math.pi / 6)) * reach * widget.k)
        p.end()
        widget.halo = key, made
    p = QPainter(widget)
    p.drawPixmap(0, 0, widget.halo[1])
    p.end()


def clearing(s: Skin) -> float:
    """How much help text needs because the background is see-through: 0 to 1."""
    return max(0.0, min(1.0, (0.96 - s.opacity) / 0.25))


class Words(QLabel):
    """A text that stays readable when the background is almost gone."""

    def __init__(self, **options):
        super().__init__(wordWrap=True, textFormat=Qt.TextFormat.PlainText, **options)
        self.skin, self.k, self.solid = None, 1.0, lambda: False

    def paintEvent(self, event):
        def draw(p, by):
            if p:
                p.drawText(QRectF(self.contentsRect()).translated(by),
                           int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignVCenter), self.text())
        if self.skin:
            draw_halo(self, draw)
        super().paintEvent(event)


class Entry(QLineEdit):
    """The typing field, with the same help."""
    skin, k, solid = None, 1.0, staticmethod(lambda: False)

    def paintEvent(self, event):
        text, caret = self.text() or self.placeholderText(), QRectF(self.cursorRect())
        start = caret.center().x() - self.fontMetrics().horizontalAdvance(self.text()[:self.cursorPosition()])

        def draw(p, by):
            if p:
                line = QRectF(start, 0, 100000, self.height()).translated(by)
                p.drawText(line, int(Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine), text)
            return round(start), text
        if self.skin:
            draw_halo(self, draw)
        super().paintEvent(event)


class Mark(QAbstractButton):
    """Our pointer in the bar, which is also the microphone button. Grey when off, sending out rings when listening."""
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
        size = (.62 if s.pointer_shape == "circle" else .56 if not pointer_art.middle(s.pointer_shape) else .46) * self.k
        if self.art is None:
            colors = (s.quiet, s.quiet) if self.mode == "off" else (s.accent, s.glow)
            self.art = pointer_art.picture(*colors, size, self.devicePixelRatioF(), s.pointer_shape, s.pointer_texture,
                                           s.pointer_relief, halo=False)
        if self.moving and self.mode == "loading":
            p.setOpacity(.55 + .45 * math.sin(now * 5))
        sway = math.sin(now * 6) * 1.4 * self.k if self.moving and self.mode == "working" else 0
        start = mid - (pointer_art.TIP + pointer_art.middle(s.pointer_shape)) * size + sway
        p.drawPixmap(QPointF(start, start), self.art)


class Glyph(QAbstractButton):
    """A small button with a drawn sign: a cross, a gear, an eye, or two arrows that open the bar out."""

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
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.translate(mid, mid)
        p.scale(k, k)
        behind = QColor(s.paper)
        behind.setAlphaF(clearing(s))
        plain = s.accent if self.sign == "eye" else s.ink if over or clearing(s) else s.quiet  # the eye tells something
        for color, thick in ((behind, 5.5), (QColor(plain), 1.8)):
            p.setPen(QPen(color, thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            if self.sign == "cross":
                p.drawLine(QPointF(-4.5, -4.5), QPointF(4.5, 4.5))
                p.drawLine(QPointF(-4.5, 4.5), QPointF(4.5, -4.5))
            elif self.sign == "eye":
                lids = QPainterPath(QPointF(-8, 0))
                lids.quadTo(QPointF(0, -9), QPointF(8, 0))
                lids.quadTo(QPointF(0, 9), QPointF(-8, 0))
                p.drawPath(lids)
                p.drawEllipse(QPointF(0, 0), 1.6, 1.6)
            elif self.sign == "gear":
                p.drawEllipse(QPointF(0, 0), 5, 5)
                p.drawPoint(QPointF(0, 0))
                for tooth in range(8):
                    x, y = math.cos(tooth * math.pi / 4), math.sin(tooth * math.pi / 4)
                    p.drawLine(QPointF(5.6 * x, 5.6 * y), QPointF(7.4 * x, 7.4 * y))
            else:
                for side in (-1, 1):
                    p.drawPolyline([QPointF(side * 2.5, -4), QPointF(side * 6.5, 0), QPointF(side * 2.5, 4)])


class Clipboard(QObject):
    """Puts text on the clipboard from any thread, and remembers what it replaced, for "undo that"."""
    _put = Signal(str)

    def __init__(self, clipboard):
        super().__init__()
        self._clipboard, self.before = clipboard, ""
        self._put.connect(self._set)

    def _set(self, text: str):
        self.before = self._clipboard.text()
        self._clipboard.setText(text)

    def put(self, text: str | None) -> bool:
        """With None, the text from before comes back. False if there was none."""
        text = self.before if text is None else text
        if text:
            self._put.emit(text)
        return bool(text)


def borrowed(app) -> "Borrowed":
    if sys.platform == "darwin":
        from .mac_clipboard import MacClipboard
        return MacClipboard()
    return Borrowed(app.clipboard())


class Borrowed(QObject):
    """The clipboard for a moment, from any thread. What was on it, pictures and all, comes back afterwards."""
    _ask = Signal(object)

    def __init__(self, clipboard):
        super().__init__()
        self._clipboard = clipboard
        self._ask.connect(lambda act: act(), Qt.ConnectionType.BlockingQueuedConnection)

    def _there(self, act):
        """Does it on the interface's own thread, and waits for that."""
        if QThread.currentThread() is self.thread():
            return act()
        got = []
        self._ask.emit(lambda: got.append(act()))
        return got[0]

    def take(self) -> dict:
        def act():
            now = self._clipboard.mimeData()
            kept = {f: bytes(now.data(f)) for f in now.formats()} if now else {}
            kept["image"] = self._clipboard.image() if now and now.hasImage() else None
            self._clipboard.clear()
            return kept
        return self._there(act)

    def text(self) -> str:
        return self._there(self._clipboard.text)

    def give(self, text: str):
        self._there(lambda: self._clipboard.setText(text))

    def back(self, kept: dict):
        def act():
            data, image = QMimeData(), kept.pop("image", None)
            for form, content in kept.items():
                data.setData(form, content)
            if image is not None:
                data.setImageData(image)
            self._clipboard.setMimeData(data)
        self._there(act)

    def state(self) -> str:
        """For the self-test: what kinds of content it holds."""
        return self._there(lambda: f"{len(self._clipboard.mimeData().formats())} kinds of content")


class Bridge(QObject):
    """Carries calls from worker threads to the interface thread."""
    status = Signal(str)
    said = Signal(str)
    reply = Signal(str)
    beep = Signal()
    appear = Signal()
    settled = Signal()  # a setting was changed by saying so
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
    watching = Signal(bool)
    dictate = Signal(bool)
    deaf = Signal()
    settings = Signal(bool)
    in_the_way = Signal()
    escaped = Signal()


class Bar(QWidget):
    EDGE = 14        # between the bar and the edge of the screen. The shadow is drawn in this space.
    SMALLEST = 0.6   # how far the bar may shrink by itself so that all of it stays on screen
    CHANGE_MS = 180  # how long a change of look takes
    ASIDE_MS = 4000  # after making room for the work, it goes back once nothing has needed the place for this long
    submitted, stopped, answered, moved = Signal(str), Signal(), Signal(bool), Signal(int, int)
    page_clicked = Signal(str)  # the text of a button that helps while it is shut
    mic_clicked, sign_in_clicked, quit_clicked, expand_clicked, settings_clicked, eye_clicked = (Signal() for _ in range(6))

    def __init__(self):
        super().__init__(None, FLOATING)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        # A Mac otherwise hides tool windows as soon as another app is in front.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setWindowTitle(NAME)
        self.working, self.mic, self.aside, self.box = False, "off", None, None  # aside: where it made room to
        self.typing = False  # whether the keyboard is with us; read by other threads
        self.look = Look()
        self.skin = self._from = self._to = skin(self.look, False)
        self.k, self._dressed, self._grip = 1.0, None, None  # _grip: where the person holds it while dragging
        self._word, self._word_end = None, ""  # which of the look's own words the message line shows

        self.mark = Mark()
        self.mark.clicked.connect(self.mic_clicked)
        self.entry = Entry()
        self.entry.returnPressed.connect(self._submit)
        self.stop = QPushButton("Stop", objectName="stop")
        self.stop.clicked.connect(self.stopped)
        self.expand = Glyph("expand", "Show the typing field")
        self.expand.clicked.connect(self.expand_clicked)
        self.eye = Glyph("eye", "Claude can see pictures of your screen while it works. Click to stop that.")
        self.eye.clicked.connect(self.eye_clicked)
        self.gear = Glyph("gear", "Settings")
        self.gear.clicked.connect(self.settings_clicked)
        self.close_button = Glyph("cross", f"Quit {NAME}")
        self.close_button.clicked.connect(self.quit_clicked)
        self.top = QHBoxLayout()
        for w in (self.mark, self.entry, self.stop, self.eye, self.expand, self.gear, self.close_button):
            self.top.addWidget(w, w is self.entry)
        self.top.insertStretch(2)
        self.rows = QVBoxLayout(self)
        self.rows.addLayout(self.top)

        self.said, self.message, self.question = Words(objectName="said"), Words(), Words(objectName="ask")
        for label in (self.said, self.message, self.question):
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
        for w in (self.stop, self.eye, self.approve, self.decline, self.sign_in):
            w.hide()
        self.pages, self.shut = [], False  # shut: only the way out of that is shown (guard.py)
        self.setCursor(Qt.CursorShape.OpenHandCursor)  # it can be dragged by every place that is not a button or the field
        for w in (self.stop, self.approve, self.decline, self.sign_in, self.eye, self.expand, self.gear, self.close_button):
            w.setCursor(Qt.CursorShape.ArrowCursor)
        for w in (self.entry, self.said, self.message, self.question):
            w.solid = lambda: bool(self.question.text())
        self.back = QTimer(self, interval=self.ASIDE_MS, singleShot=True, timeout=self._go_back)

        self.light = QTimer(self, interval=33, timeout=self.update)  # the light that runs around the bar
        self.change = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=self.CHANGE_MS)
        self.change.valueChanged.connect(self._part_way)
        self._waiting = QTimer(self, interval=0, singleShot=True, timeout=self._arrange)
        self.set_look(self.look, self.skin)
        self.entry.setFocus()

    # The look
    def set_look(self, look: Look, to: Skin):
        """Changes to another look at once, in one short movement."""
        if (look.place, look.spot) != (self.look.place, self.look.spot):
            self.aside = None
        self.look = look
        self.entry.setPlaceholderText(look.word("hint"))
        self.entry.setAccessibleName(look.word("hint"))
        if self._word:
            self.message.setText(look.word(self._word) + self._word_end)
        self.entry.setVisible(not look.compact)
        self.expand.setVisible(look.compact)
        self._from, self._to = self.skin, to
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
        for w in (self.entry, self.said, self.message, self.question):
            w.skin, w.k = s, k
        self.expand.wear(s, k)
        self.gear.wear(s, k)
        self.eye.wear(s, k)
        self.close_button.wear(s, k)
        self.update()

    def _arrange(self):
        """Fits the window to what it shows. If that is too much for the screen, a question comes before the other
        texts, and then everything gets smaller and the bar wider, so that no button is ever out of reach."""
        area, k, wide = self.screen_now().availableGeometry(), self.skin.scale, self.skin.width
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
            p.setBrush(QColor(12, 8, 24, round(1 + 6 * s.opacity)))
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
    def screen_now(self):
        """The screen it belongs on: where the person dragged it to, or the main one."""
        screens = QApplication.screens()
        if not (self.look.spot and screens):
            return QApplication.primaryScreen()
        x, y = map(int, self.look.spot.split(","))
        at = QPoint(x + self.width() // 2 - self.EDGE, y + 20)

        def far(screen):
            g = screen.geometry()
            return math.hypot(max(g.left() - at.x(), 0, at.x() - g.right()), max(g.top() - at.y(), 0, at.y() - g.bottom()))
        return min(screens, key=far)  # the nearest one, if that screen is gone

    def _spot(self) -> QPoint:
        area = self.screen_now().availableGeometry()
        free_x, free_y = area.width() - self.width(), area.height() - self.height()
        down, across = self.look.place.split()
        x = area.left() + {"left": 0, "center": free_x // 2, "right": free_x}[across]
        y = area.top() + {"top": 0, "middle": free_y // 2, "bottom": free_y}[down]
        if self.aside:
            x, y = area.left() + round(free_x * self.aside[0]), area.top() + round(free_y * self.aside[1])
        elif self.look.spot:
            x, y = (int(v) - self.EDGE for v in self.look.spot.split(","))
        # Always all of it on the screen, so that Stop can be reached. The dragged place itself is kept.
        return QPoint(max(area.left(), min(x, area.left() + free_x)), max(area.top(), min(y, area.top() + free_y)))

    def place(self):
        if self._grip is None:
            self.move(self._spot())

    def _go_back(self):
        if self.working:
            self.back.start()
        elif self.aside:
            self.aside = None
            self.place()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._grip = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self._grip is not None:
            self.move(event.globalPosition().toPoint() - self._grip)

    def mouseReleaseEvent(self, event):
        if self._grip is None:
            return
        self._grip, start = None, self._spot()
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if (self.pos() - start).manhattanLength() > 3:
            self.aside = None
            self.moved.emit(self.x() + self.EDGE, self.y() + self.EDGE)
        self.place()

    def _remember_place(self):
        # Other threads read this, and they must not ask Qt directly. The shadow does not count.
        g, e = self.frameGeometry(), self.EDGE
        self.box = pixels(QRect(g.x() + e, g.y() + e, g.width() - 2 * e, g.height() - 2 * e)) if self.isVisible() else None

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
        """Make room when the work needs to click where the bar sits, and go back a little later."""
        if not self.covers(x, y):
            return
        area = self.screen_now().availableGeometry()
        free_x, free_y = max(1, area.width() - self.width()), max(1, area.height() - self.height())
        now_x, now_y = (self.x() - area.left()) / free_x, (self.y() - area.top()) / free_y
        for spot in ((1 - now_x, now_y), (now_x, 1 - now_y), (0, 0), (1, 0), (0, 1), (1, 1)):
            self.aside = spot
            self.place()
            self._remember_place()
            if not self.covers(x, y):
                break
        self.back.start()

    # What it shows
    def _submit(self):
        if text := self.entry.text().strip():
            self.entry.clear()
            self.submitted.emit(text)

    def _text(self, label: QLabel, text: str):
        if self.shut:
            return  # what it says now is more important than any news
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

    def show_shut(self, text: str, pages=()):
        """Nothing works until the person has done this. pages: the buttons that help with it."""
        self.shut = False
        self._text(self.said, "")
        self._text(self.message, "⚠ " + text)
        self.shut = True
        self.show_question("")
        for button in self.pages:
            button.hide()
            self.rows.removeWidget(button)
            button.deleteLater()
        self.pages = [QPushButton(name, objectName="connect") for name in pages]
        for button, name in zip(self.pages, pages):
            button.setCursor(Qt.CursorShape.ArrowCursor)
            button.clicked.connect(lambda _=False, name=name: self.page_clicked.emit(name))
            self.rows.addWidget(button)
        self._usable(False)

    def show_open(self):
        self.shut = False
        for button in self.pages:
            button.hide()
            self.rows.removeWidget(button)
            button.deleteLater()
        self.pages = []
        self._text(self.message, "")
        self._usable(True)

    def _usable(self, on: bool):
        for w in (self.mark, self.entry, self.eye):
            w.setEnabled(on)
        self._fit()

    def set_watching(self, on: bool):
        """The eye is there for as long as Claude can be given pictures."""
        self.eye.setVisible(on)
        self._fit()

    def set_busy(self, on: bool):
        self.working = on
        self.stop.setVisible(on)
        self._refresh_mark()
        self._set_light()
        self._fit()

    def set_voice(self, state: str, detail: str):
        if state == "problem":
            self.show_failed(detail)
            return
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
        if self.shut:
            summary = ""
        self.question.setText("")
        self.question.hide()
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
    STAY_MS = 2500  # how long it stays after the last move once the work is done
    SHOW_MS = 4000  # and after its look was changed

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        for attribute in (Qt.WidgetAttribute.WA_TranslucentBackground, Qt.WidgetAttribute.WA_ShowWithoutActivating,
                          Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow):
            self.setAttribute(attribute)
        self.skin = self._from = self._to = skin(Look(), False)
        self.change = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=Bar.CHANGE_MS)
        self.change.valueChanged.connect(lambda part: self._put_on(between(self._from, self._to, part)))
        self._put_on(self.skin)
        self.points, self.began, self.tapped, self.kept, self.ready = [], 0.0, -9.0, False, False
        self.timer = QTimer(self, interval=8, timeout=self._tick, timerType=Qt.TimerType.PreciseTimer)
        self.rest = QTimer(self, interval=self.STAY_MS, singleShot=True, timeout=self.hide)

    def wear(self, s: Skin, motion: bool = True):
        """Changes to another skin, even in the middle of a move, with the spot it clicks staying where it is."""
        self._from, self._to = self.skin, s
        self.change.stop()
        if motion and self.isVisible() and self._from != s:
            self.change.start()
        else:
            self._put_on(s)

    def present(self, x: float, y: float, click: bool, motion: bool = True):
        """Shows itself near x,y for a moment, so that a change can be seen while it has nothing to do."""
        if self.kept or self.points:
            return  # at work, and seen anyway
        if not self.isVisible():
            self.glide(path((x - 90, y + 40), (x, y)) if motion else [(x, y)])
        self.rest.start(self.SHOW_MS)
        if click:
            QTimer.singleShot(450, self.tap)

    def _put_on(self, s: Skin):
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
        self.rest.stop() if self.kept else self.rest.start(self.STAY_MS)

    def _put(self, point):
        at = from_pixels(*point)
        self.move(round(at.x()) - self.tip, round(at.y()) - self.tip)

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
            self.art = pointer_art.picture(s.pointer, s.pointer_glow, s.pointer_scale, screen, s.pointer_shape,
                                           s.pointer_texture, s.pointer_relief, s.pointer_edge)
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(self.tip, self.tip)
        since = (time.perf_counter() - self.tapped) / 0.4
        if since < 1:
            p.save()
            p.scale(s.pointer_scale, s.pointer_scale)
            pointer_art.click(p, s.pointer_click, s.pointer, s.pointer_glow, since)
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
        self._tags = ([], (0, 0, 0))  # read by the watcher's thread
        self._tags_before, self._tags_until = [], 0.0

    def wear(self, s: Skin):
        self.skin = s
        self.update()

    def tags(self) -> tuple:
        """Where number tags are, or were a moment ago, and their color. For the watcher (Eye.tags)."""
        boxes, color = self._tags
        return (boxes + self._tags_before if time.monotonic() < self._tags_until else boxes), color

    def set_shapes(self, shapes: list):
        self.shapes = shapes
        self._tags_before, self._tags_until = self._tags[0], time.monotonic() + 1
        if shapes:
            self.screen_now = screen_at(self.area())
        color = QColor(self.skin.accent)
        boxes = [box for _, box in self._boxes([s for s in shapes if s["kind"] == "number"])] if shapes else []
        self._tags = [(math.floor(b.x()) - 2, math.floor(b.y()) - 2, math.ceil(b.width()) + 5, math.ceil(b.height()) + 5)
                      for b in boxes], (color.blue(), color.green(), color.red())
        if shapes:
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
        self._numbers(p, [s for s in self.shapes if s["kind"] == "number"])
        for s in self.shapes:
            if s["kind"] == "number":
                continue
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

    def _tag_font(self) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(round(12 * ratio(self.screen_now)))
        font.setWeight(QFont.Weight.Bold)
        return font

    def _boxes(self, shapes) -> list:
        """Each number with the place of its tag."""
        scale, start = ratio(self.screen_now), self.screen_now.geometry()
        measure, high, out = QFontMetricsF(self._tag_font(), self), 17 * scale, []
        for s in shapes:
            wide = max(high, measure.horizontalAdvance(s["text"]) + 9 * scale)
            left = s["x"] - s["w"] / 2 - wide + 5 * scale
            out.append((s, QRectF(max(start.x() + 1, left), max(start.y() + 1, s["y"] - high / 2), wide, high)))
        return out

    def _numbers(self, p, shapes):
        """Small tags at the left edge of what they stand for, so that its words can still be read."""
        if not shapes:
            return
        p.setFont(self._tag_font())
        for s, box in self._boxes(shapes):
            p.setPen(QPen(QColor(self.skin.paper), 1.5 * ratio(self.screen_now)))
            p.setBrush(QColor(self.skin.accent))
            p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            p.setPen(QColor(self.skin.on_accent))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, s["text"])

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
