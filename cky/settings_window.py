"""The window behind the gear button: everything a person can change, in one place.

Changes count at once. What belongs to the look goes through Looks, the same way as when it is asked for by voice, so
the window and the voice stay in step. Not here on purpose: turning off the questions before sending, buying or deleting,
or leaving no keys to stop with.
"""
import sys
import threading
import time
from dataclasses import fields, replace

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QColorDialog, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget,
                               QStyle, QVBoxLayout, QWidget)

from . import NAME, account, ear, login, pointer_art
from .config import Settings, key_names, key_problem
from .look import LIMITS, LONGEST, SHAPES, TEXTURES, WORDS, Look, Skin
from .ui import hide_from_capture, pixels, style
from .voice import LANGUAGES

SWATCHES = {"Orange": "#f0713c", "Red": "#e5484d", "Pink": "#ec6cb0", "Purple": "#8b3df0", "Blue": "#3b82f6",
            "Teal": "#12a594", "Green": "#30a46c", "Yellow": "#f5c542", "White": "#ffffff", "Black": "#0b0b0d"}
PLACES = [f"{down} {across}" for down in ("top", "middle", "bottom") for across in ("left", "center", "right")]
MODELS = {"claude-sonnet-5-6": "Sonnet 5.6 (standard)", "claude-opus-5-6": "Opus 5.6 (for harder tasks, costs more)",
          "claude-haiku-5-5": "Haiku 5.5 (fastest, costs least)", "claude-fable-5-2": "Fable 5.2 (for the hardest tasks, costs most)"}
EFFORTS = {"low": "Low (quickest)", "medium": "Medium", "high": "High (slower, more careful)"}
SPEECH = {"tiny.en": "Quick", "base.en": "Balanced (standard)", "small.en": "Accurate (slower)"}
LOOK_PAGE = ("scale", "width", "text_size", "opacity", "corners", "theme", "accent", "highlight", "background", "text", "font",
             "place", "spot", "compact", "motion", "words")
POINTER_PAGE = tuple(f.name for f in fields(Look) if f.name.startswith("pointer"))


def window_skin(s: Skin) -> Skin:
    """As readable as can be, whatever the bar looks like."""
    return replace(s, scale=1, opacity=1, text_size=min(1.15, max(.95, s.text_size)), corners=.8)


def more_style(s: Skin) -> str:
    return f"""
#window, QScrollArea, #page {{ background: {s.paper}; border: none; }}
#title {{ font-size: 20px; font-weight: 700; }}
#hint {{ color: {s.quiet}; font-size: 12px; }}
#card {{ background: {s.raised}; border-radius: 12px; }}
#way {{ padding: 9px; border: 2px solid {s.line}; }}
#way:checked {{ border-color: {s.accent}; }}
#key {{ background: {s.raised}; border: 1px solid {s.line}; border-radius: 9px; padding: 9px; }}
#key:focus {{ border-color: {s.accent}; }}
#nav {{ text-align: left; background: transparent; padding: 8px 12px; border-radius: 9px; font-weight: 500; }}
#nav:hover {{ background: {s.raised}; }}
#nav:checked {{ background: {s.accent}; color: {s.on_accent}; }}
#card QPushButton, #card QLineEdit, #card QComboBox {{ background: {s.paper}; border: 1px solid {s.line}; border-radius: 8px; }}
#card QPushButton:focus, #card QLineEdit:focus, #card QComboBox:focus {{ border-color: {s.accent}; }}
#card QPushButton:hover {{ background: {s.line}; }}
#card QPushButton:disabled {{ color: {s.quiet}; }}
QComboBox {{ color: {s.ink}; padding: 6px 10px; min-width: 150px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {s.paper}; color: {s.ink}; border: 1px solid {s.line};
  selection-background-color: {s.accent}; selection-color: {s.on_accent}; outline: none; }}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {s.line}; }}
QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {s.accent}; }}
QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: {s.accent}; }}
QSlider::handle:horizontal:focus {{ background: {s.ink}; }}
QScrollBar:vertical {{ width: 9px; background: transparent; }}
QScrollBar::handle:vertical {{ background: {s.line}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: {s.paper}; color: {s.ink}; border: 1px solid {s.line}; }}
"""


class Drawn(QAbstractButton):
    """A button that paints itself, in the colors of the skin."""
    skin: Skin = None

    def __init__(self, name: str, wide: int, high: int):
        super().__init__()
        self.setFixedSize(wide, high)
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def painter(self) -> QPainter:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        return p


class Switch(Drawn):
    def __init__(self, name: str):
        super().__init__(name, 42, 24)
        self.setCheckable(True)
        self.setToolTip("")

    def paintEvent(self, _):
        p, s, on = self.painter(), self.skin, self.isChecked()
        p.setPen(QPen(QColor(s.ink), 2) if self.hasFocus() else QPen(QColor(s.accent if on else s.quiet), 1.5))
        p.setBrush(QColor(s.accent if on else s.paper))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 11, 11)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(s.on_accent if on else s.quiet))
        p.drawEllipse(QPointF(30 if on else 12, 12), 7, 7)


class Dot(Drawn):
    """One color to pick. Without a color: the automatic one, or the plus that opens all colors."""

    def __init__(self, name: str, color: str = "", plus=False):
        super().__init__(name, 26, 26)
        self.color, self.plus = color, plus
        self.setCheckable(True)

    def paintEvent(self, _):
        p, s, mid = self.painter(), self.skin, QPointF(13, 13)
        p.setPen(QPen(QColor(s.quiet), 1))
        p.setBrush(QColor(self.color or s.paper))
        p.drawEllipse(mid, 8.5, 8.5)
        if not self.color:
            p.setPen(QPen(QColor(s.ink), 1.6))
            if self.plus:
                p.drawLine(QPointF(9, 13), QPointF(17, 13))
                p.drawLine(QPointF(13, 9), QPointF(13, 17))
            else:
                p.drawLine(QPointF(8, 18), QPointF(18, 8))
        if self.isChecked() or self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(s.accent if self.isChecked() else s.quiet), 2))
            p.drawEllipse(mid, 11.5, 11.5)


class Colors(QWidget):
    """A row of colors. picked("") means automatic."""
    picked = Signal(str)

    def __init__(self, name: str, auto: str):
        super().__init__()
        self.name, self.color = name, ""
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(1)
        self.dots = [*([Dot(auto)] if auto else []), *(Dot(n, c) for n, c in SWATCHES.items()), Dot("Any other color", plus=True)]
        for dot in self.dots:
            row.addWidget(dot)
            dot.clicked.connect(lambda _=False, d=dot: self._any() if d is self.dots[-1] else self._pick(d.color))

    def _pick(self, color: str):
        self.show_value(color)
        self.picked.emit(color)

    def _any(self):
        self.show_value(self.color)
        box = QColorDialog(QColor(self.color or "#f0713c"), self.window())
        box.setWindowTitle(self.name)
        box.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, sys.platform not in ("darwin", "win32"))
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        before = self.color
        box.currentColorChanged.connect(lambda c: self._pick(c.name()))
        box.rejected.connect(lambda: self._pick(before))
        box.open()

    def show_value(self, color: str):
        self.color = color.lower()
        self.dots[-1].color = "" if self.color in ("", *SWATCHES.values()) else self.color
        for dot in self.dots:
            dot.setChecked(dot.color == self.color and not (dot is self.dots[-1] and not self.color))
            dot.update()


class Picture(Drawn):
    """One of the pointer's shapes or textures, drawn in its present colors."""

    def __init__(self, name: str, part: str):
        super().__init__(name.capitalize(), 48, 48)
        self.name, self.part, self.art, self.of = name, part, None, None
        self.setCheckable(True)

    def paintEvent(self, _):
        p, s = self.painter(), self.skin
        kind, texture = (self.name, s.pointer_texture) if self.part == "pointer_shape" else (s.pointer_shape, self.name)
        of = (s.pointer, s.pointer_glow, .85, self.devicePixelRatioF(), kind, texture, s.pointer_relief, s.pointer_edge)
        if self.of != of:
            self.art, self.of = pointer_art.picture(*of, halo=False), of
        p.setBrush(QColor(s.paper))
        p.setPen(QPen(QColor(s.accent if self.isChecked() else s.ink if self.hasFocus() else s.line), 2 if self.isChecked() or self.hasFocus() else 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
        at = (pointer_art.TIP + pointer_art.middle(kind)) * .85
        p.drawPixmap(QPointF(self.width() / 2 - at, self.height() / 2 - at), self.art)


class Preview(QWidget):
    """The pointer as it is now, clicking every now and then."""
    skin: Skin = None

    def __init__(self):
        super().__init__()
        self.setFixedHeight(130)
        self.moving, self.art, self.of = True, None, None
        self.timer = QTimer(self, interval=33, timeout=self.update)

    def showEvent(self, _):
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def paintEvent(self, _):
        s, p = self.skin, QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(Qt.PenStyle.NoPen)
        half = self.width() / 2
        for x, color in ((0, "#ffffff"), (half, "#17181d")):  # it has to be seen on both
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x + (4 if x else 0), 0, half - 4, self.height()), 12, 12)
        of = (s.pointer, s.pointer_glow, s.pointer_scale, self.devicePixelRatioF(), s.pointer_shape, s.pointer_texture,
              s.pointer_relief, s.pointer_edge)
        if self.of != of:
            self.art, self.of = pointer_art.picture(*of), of
        since = time.monotonic() % 2 / .4 if self.moving else 1
        off = pointer_art.middle(s.pointer_shape) * s.pointer_scale
        for x in (half / 2, half * 1.5):
            p.save()
            p.translate(x - off, self.height() / 2 - off)
            if since < 1:
                p.save()
                p.scale(s.pointer_scale, s.pointer_scale)
                pointer_art.click(p, s.pointer_click, s.pointer, s.pointer_glow, since)
                p.restore()
            tip = pointer_art.TIP * s.pointer_scale
            p.drawPixmap(QPointF(-tip, -tip), self.art)
            p.restore()


class Keys(QPushButton):
    """Shows the keys and, once clicked, takes the next ones that are pressed."""
    picked, trouble = Signal(str), Signal(str)

    def __init__(self):
        super().__init__()
        self.hotkey, self.catching = "", False
        self.clicked.connect(self._start)

    def show_value(self, hotkey: str):
        self.hotkey, self.catching = hotkey, False
        self.setText(key_names(hotkey))

    def _start(self):
        self.catching = True
        self.setText("Press the new keys…")
        self.setFocus()

    def focusOutEvent(self, event):
        self.show_value(self.hotkey)
        super().focusOutEvent(event)

    def event(self, event):
        if self.catching and event.type() == event.Type.ShortcutOverride:
            event.accept()
            return True
        if self.catching and event.type() == event.Type.KeyPress:  # here, because Tab never gets to keyPressEvent
            self._caught(event)
            return True
        return super().event(event)

    def _caught(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.show_value(self.hotkey)
            return
        if event.key() in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_AltGr, Qt.Key.Key_Shift, Qt.Key.Key_Meta):
            return  # more will follow
        held, mods = [], Qt.KeyboardModifier
        # On a Mac, Qt calls the Command key Control, and the Control key Meta.
        control, meta = ("cmd", "ctrl") if sys.platform == "darwin" else ("ctrl", "cmd")
        for mod, name in ((mods.ControlModifier, control), (mods.MetaModifier, meta), (mods.AltModifier, "alt"), (mods.ShiftModifier, "shift")):
            if event.modifiers() & mod:
                held.append(f"<{name}>")
        held.sort(key=["<ctrl>", "<alt>", "<shift>", "<cmd>"].index)
        hotkey = "+".join([*held, self._key(event)])
        if why := key_problem(hotkey):
            self.show_value(self.hotkey)
            self.trouble.emit(why)
            return
        self.show_value(hotkey)
        self.picked.emit(hotkey)

    @staticmethod
    def _key(event) -> str:
        """The key itself, also when a held key makes it write something else, such as å for Option + A."""
        code, key = event.nativeVirtualKey(), event.key()
        if sys.platform == "darwin":
            from .mac_input import CODES, LETTERS
            named = {v: k for k, v in LETTERS.items()} | {v: f"<{k.name}>" for k, v in CODES.items()}
            return named.get(code, "?")
        if sys.platform == "win32" and (0x30 <= code <= 0x39 or 0x41 <= code <= 0x5A):
            return chr(code).lower()
        if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
            return f"<f{key - Qt.Key.Key_F1 + 1}>"
        return "<space>" if key == Qt.Key.Key_Space else chr(key).lower() if 32 < key < 127 else "?"


class Wheelless(QComboBox):
    """Scrolling the page must not change a choice that happens to be under the pointer."""

    def paintEvent(self, event):
        super().paintEvent(event)
        p, x, y = QPainter(self), self.width() - 15, self.height() / 2
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(self.palette().color(self.palette().ColorRole.Text), 1.6))
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])

    def wheelEvent(self, event):
        event.ignore()


class Slider(QSlider):
    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setMinimumWidth(170)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def mousePressEvent(self, event):
        """The handle jumps to where the person clicks and can be dragged on from there."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self._follow(event)

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self._follow(event)

    def mouseReleaseEvent(self, event):
        self.setSliderDown(False)

    def _follow(self, event):
        handle = 16
        self.setValue(QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), round(event.position().x()) - handle // 2,
                                                     self.width() - handle))

    def wheelEvent(self, event):
        event.ignore()


class SettingsWindow(QWidget):
    changed = Signal(str)      # the name of a setting that is not about the look
    sign_in, sign_out, gone, show_guide = Signal(), Signal(), Signal(), Signal()
    _found, _taught = Signal(list), Signal()

    def __init__(self, settings, looks, taught):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint, objectName="window")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle(f"{NAME} settings")
        self.settings, self.looks, self.taught = settings, looks, taught
        self.box, self.typing = None, False  # as in Bar: read by other threads
        self.resize(760, 620)
        self.setMinimumSize(620, 420)
        self._flags = {}  # the switches that stand for one setting each
        self._drawn, self._show = [], {}  # what needs the skin, and how to show each part of the look
        self._dragging = None

        self.pages, self.nav = QStackedWidget(), QButtonGroup(self)
        side = QVBoxLayout()
        side.setSpacing(3)
        for i, (name, build) in enumerate((("Look", self._look), ("Pointer", self._pointer), ("Voice", self._voice),
                                           ("Claude", self._claude), ("Keys and start", self._keys), ("Taught", self._teach))):
            button = QPushButton(name, objectName="nav", checkable=True, checked=not i)
            self.nav.addButton(button, i)
            side.addWidget(button)
            page = QWidget(objectName="page")
            self._rows = QVBoxLayout(page)
            self._rows.setContentsMargins(4, 0, 14, 0)
            self._rows.setSpacing(8)
            self._rows.addWidget(QLabel(name, objectName="title"))
            build()
            self._rows.addStretch()
            scroll = QScrollArea(widgetResizable=True, horizontalScrollBarPolicy=Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
        side.addStretch()
        always = QLabel(f"Always on: Stop, Esc twice, and asking you before {NAME} sends, buys or deletes something.",
                        objectName="hint", wordWrap=True)
        side.addWidget(always)
        self.nav.idClicked.connect(self.pages.setCurrentIndex)
        left = QWidget()
        left.setLayout(side)
        left.setFixedWidth(160)
        side.setContentsMargins(0, 0, 0, 0)
        self.said = QLabel(objectName="hint", wordWrap=True)
        right = QVBoxLayout()
        right.addWidget(self.pages)
        right.addWidget(self.said)
        whole = QHBoxLayout(self)
        whole.setContentsMargins(16, 16, 8, 12)
        whole.setSpacing(16)
        whole.addWidget(left)
        whole.addLayout(right, 1)

        self._found.connect(self._show_microphones)
        self._taught.connect(self._show_taught)
        taught.on_change = self._taught.emit
        self._show_taught()
        self.set_account(True)
        self.set_look(looks.now, None)

    # Building blocks
    def _card(self, title: str = "") -> QGridLayout:
        if title:
            head = QLabel(title)
            head.setContentsMargins(2, 6, 0, 0)
            self._rows.addWidget(head)
        card = QFrame(objectName="card")
        grid = QGridLayout(card)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)
        self._rows.addWidget(card)
        self._grid = grid
        return grid

    def _row(self, name: str, widget: QWidget, hint: str = "") -> QWidget:
        label, at = QLabel(name), self._grid.rowCount()
        label.setBuddy(widget)
        if not widget.accessibleName():
            widget.setAccessibleName(name)
        self._grid.addWidget(label, at, 0)
        self._grid.addWidget(widget, at, 1, Qt.AlignmentFlag.AlignRight)
        if hint:
            self._hint(hint)
        return widget

    def _hint(self, text: str) -> QLabel:
        label = QLabel(text, objectName="hint", wordWrap=True)
        self._grid.addWidget(label, self._grid.rowCount(), 0, 1, 2)
        return label

    def _tell(self, text: str):
        self.said.setText(text)

    # Parts of the look. Each has a way to change it, and one to show it when it was changed elsewhere.
    def _set(self, changes: dict, step=True):
        try:
            self.looks.set(changes, step)
            self._tell("")
        except ValueError as e:
            self._tell(str(e))
            self.set_look(self.looks.now, None)

    def _slide(self, name: str, part: str, out=lambda v: v, back=lambda v: v, unit="%", hint=""):
        """out turns the part's value into what the person reads, and back undoes that."""
        low, high = sorted(round(out(v) * 100) for v in LIMITS[part])
        slider, number = Slider(), QLabel()
        slider.setRange(low, high)
        number.setFixedWidth(44)
        number.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(slider)
        row.addWidget(number)

        def moved(value):
            number.setText(f"{value}{unit}")
            step = self._dragging is not slider
            self._dragging = slider if slider.isSliderDown() else None
            self._set({part: back(value / 100)}, step)

        def let_go():
            self._dragging = None

        def show(value):
            if not slider.isSliderDown():
                slider.setValue(round(out(value) * 100))
                number.setText(f"{slider.value()}{unit}")
        slider.valueChanged.connect(moved)
        slider.sliderReleased.connect(let_go)
        slider.setAccessibleName(name)
        self._show[part] = (show, slider)
        self._row(name, box, hint)

    def _choose(self, name: str, part: str, options: dict, hint=""):
        box = Wheelless()
        for value, text in options.items():
            box.addItem(text, value)
        box.activated.connect(lambda i: self._set({part: box.itemData(i)}))
        self._show[part] = (lambda value: box.setCurrentIndex(box.findData(value)), box)
        self._row(name, box, hint)
        return box

    def _color(self, name: str, part: str, auto="Automatic", hint=""):
        colors = Colors(name, auto)
        self._drawn += colors.dots
        colors.picked.connect(lambda color: self._set({part: color}))
        self._show[part] = (colors.show_value, colors)
        self._row(name, colors, hint)

    def _switch(self, name: str, flip, hint="") -> Switch:
        switch = Switch(name)
        self._drawn.append(switch)
        switch.clicked.connect(flip)
        self._row(name, switch, hint)
        return switch

    def _pictures(self, part: str, kinds: dict):
        box, group = QWidget(), QButtonGroup(self)
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(5)
        buttons = {}
        for i, name in enumerate(kinds):
            buttons[name] = picture = Picture(name, part)
            group.addButton(picture)
            grid.addWidget(picture, i // 9, i % 9)
            picture.clicked.connect(lambda _=False, n=name: self._set({part: n}))
        grid.setColumnStretch(9, 1)
        self._drawn += buttons.values()
        self._show[part] = (lambda value: buttons[value].setChecked(True), group)
        self._grid.addWidget(box, self._grid.rowCount(), 0, 1, 2)

    def _reset_row(self, names: tuple, what: str):
        row = QHBoxLayout()
        undo, reset = QPushButton("Undo"), QPushButton(f"Reset {what}")
        undo.clicked.connect(lambda: self._tell(self.looks.undo()))
        usual = Look()
        reset.clicked.connect(lambda: self._set({n: getattr(usual, n) if n != "words" else {k: "" for k in WORDS} for n in names}))
        row.addStretch()
        row.addWidget(undo)
        row.addWidget(reset)
        self._rows.addLayout(row)

    # The pages
    def _look(self):
        self._card()
        self._slide("Size", "scale")
        self._slide("Text size", "text_size")
        self._slide("Width", "width", lambda v: v / 430, lambda v: v * 430)
        self._slide("See-through", "opacity", lambda v: 1 - v, lambda v: 1 - v,
                    hint="Only the background. Text and buttons stay, and a question that needs your OK is always solid.")
        self._slide("Round corners", "corners")
        self._card("Colors")
        self._choose("Light or dark", "theme", {"auto": "Like the computer", "light": "Light", "dark": "Dark"})
        self._color("Main color", "accent", "")
        self._color("Second color", "highlight", "One that goes with the main color")
        self._color("Background", "background", "From light or dark")
        self._color("Text", "text", "Whatever reads best")
        self._card("Text and place")
        self._choose("Font", "font", {"": "The computer's own"} | {f: f for f in self.looks.fonts if not f.startswith((".", "@"))})
        self.places = self._choose("Place", "place", {p: p.capitalize() for p in PLACES}, "Or drag the bar anywhere.")
        self.words = {}
        for key, name in (("hint", "In the typing field"), ("ready", "When ready"), ("listening", "While listening"), ("off", "Microphone off")):
            self.words[key] = entry = QLineEdit(maxLength=LONGEST, placeholderText=WORDS[key])
            entry.setMinimumWidth(230)
            entry.editingFinished.connect(lambda k=key, e=entry: self.looks.now.words.get(k, "") != e.text().strip() and self._set({"words": {k: e.text()}}))
            self._row(name, entry)
        self._card()
        self.compact = self._switch("Small bar, without the typing field", lambda on: self._set({"compact": on}))
        self.motion = self._switch("Movement and animations", lambda on: self._set({"motion": on}))
        self._show |= {"compact": (self.compact.setChecked, self.compact), "motion": (self.motion.setChecked, self.motion)}
        self._reset_row(LOOK_PAGE, "the look")

    def _pointer(self):
        self.preview = Preview()
        self._drawn.append(self.preview)
        self._rows.addWidget(self.preview)
        self._card("Shape")
        self._pictures("pointer_shape", SHAPES)
        self._card("Texture")
        self._pictures("pointer_texture", TEXTURES)
        self._slide("Texture strength", "pointer_relief")
        self._card("Size, colors and clicks")
        self._slide("Size", "pointer_scale")
        self._color("Color", "pointer", "Same as the bar")
        self._color("Highlights", "pointer_highlight", "One that goes with the color")
        self._color("Outline", "pointer_edge", "No outline")
        self._choose("When it clicks", "pointer_click", {"rings": "Rings", "burst": "Sparks", "pulse": "Glow", "none": "Nothing"})
        self._reset_row(POINTER_PAGE, "the pointer")

    def _keep(self, name: str, value):
        """Saves one of the other settings and lets the rest of the app know."""
        if getattr(self.settings, name) == value:
            return
        setattr(self.settings, name, value)
        try:
            self.settings.save()
            self._tell("")
        except OSError as e:
            self._tell(f"This works now, but could not be saved for next time: {e}")
        self.changed.emit(name)

    def _option(self, name: str, part: str, options: dict, hint="") -> QComboBox:
        box, now = Wheelless(), getattr(self.settings, part)
        for value, text in (options if now in options else options | {now: str(now)}).items():
            box.addItem(text, value)
        box.setCurrentIndex(box.findData(now))
        box.activated.connect(lambda i: self._keep(part, box.itemData(i)))
        self._row(name, box, hint)
        return box

    def _flag(self, name: str, part: str, hint="") -> Switch:
        switch = self._switch(name, lambda on: self._keep(part, on), hint)
        switch.setChecked(getattr(self.settings, part))
        self._flags[part] = switch
        return switch

    def _voice(self):
        self._card()
        self.microphones = self._option("Microphone", "microphone", {"": "The computer's own choice"})
        self._option("I speak", "language", LANGUAGES,
                     "“Stop” works in each of these. The other short commands are understood at once in English only. In "
                     "another language they go to Claude, which takes longer.")
        self._option("Speech recognition", "speech_model", SPEECH, "It runs on this computer. A new choice is downloaded once.")
        self._option("A phrase ends after", "pause_ms", {250: "A very short pause", 350: "A short pause (standard)", 600: "A longer pause", 1000: "A second of silence"})
        self._card("Listening")
        self._flag(f"Listen as soon as {NAME} opens", "listen_at_start")
        self._option("Turn the microphone off after", "mic_off_minutes", {1: "1 quiet minute", 5: "5 quiet minutes (standard)", 15: "15 quiet minutes", 60: "1 quiet hour"})
        self.how = self._hint("")
        self._card("Speaking")
        self._flag("Say the answers out loud", "speak", "With this computer's own voice. The microphone is deaf meanwhile, so to cut an answer "
                   "short, press Esc twice.")

    def _claude(self):
        self._card()
        self._option("Model", "model", MODELS)
        self._option("Thinking", "effort", EFFORTS, "A change starts a new conversation with Claude. It waits until the present task is done.")
        self._flag("Let Claude see the screen", "pictures", "Photos, charts and things that move, only while it works for you. "
                   "An eye on the bar shows when it can. Off, it gets words only.")
        self._card("Account")
        self.account = self._hint("")
        self.connect_button, self.disconnect_button = QPushButton(account.BUTTON), QPushButton("Remove the key")
        self.connect_button.clicked.connect(self.sign_in)
        self.disconnect_button.clicked.connect(self.sign_out)
        row = QHBoxLayout()
        row.addWidget(self.connect_button)
        row.addWidget(self.disconnect_button)
        row.addStretch()
        self._grid.addLayout(row, self._grid.rowCount(), 0, 1, 2)
        self._flag("Use the API key set up on this computer", "use_api_key",
                   f"For an ANTHROPIC_API_KEY that you set up outside {NAME}. Anthropic bills it per use. Counts from the next start.")

    def _keys(self):
        self._card()
        self.keys = Keys()
        self.keys.setMinimumWidth(190)
        self.keys.picked.connect(lambda hotkey: self._keep("hotkey", hotkey))
        self.keys.trouble.connect(self._tell)
        self.keys.show_value(self.settings.hotkey)
        self._row("Talk, and stop", self.keys, "The same keys start listening and stop the work. Click, then press the new ones.")
        usual = QPushButton("Standard keys")
        usual.clicked.connect(lambda: (self.keys.show_value(Settings.hotkey), self._keep("hotkey", Settings.hotkey)))
        self._row("", usual)
        self._hint("Esc twice always stops too.")
        self._card()

        def at_login(on):
            try:
                login.set_starts(on)
            except OSError as e:
                self._tell(f"The computer did not allow that: {e}")
            self.at_login.setChecked(login.starts())
        app_only = sys.platform == "darwin" and not getattr(sys, "packaged", False)
        self.at_login = self._switch(f"Open {NAME} when I sign in to the computer", at_login,
                                     f"This needs the {NAME} app. macOS would block the start script." if app_only else "")
        self.at_login.setEnabled(not app_only)
        guide = QPushButton("Show the setup guide")
        guide.clicked.connect(self.show_guide)
        self._row("Permissions, Claude and first steps", guide)
        self._card("Working")
        self._flag("Work with its own pointer", "own_pointer", "Off, it moves yours. Counts from the next start.")
        self._option("Look at the screen", "watch_fps", {10: "10 times a second", 20: "20 times a second", 30: "30 times a second (standard)", 60: "60 times a second"},
                     "Less often spares the battery.")

    def _teach(self):
        self._card("New phrase")
        self.when, self.then, self.note = QLineEdit(placeholderText="good morning"), QLineEdit(placeholderText="open Slack and open Chrome"), \
            QLineEdit(placeholderText="my sister is called Mia")

        def add(call, *entries):
            try:
                if all(e.text().strip() for e in entries):
                    self._tell(call(*(e.text() for e in entries)))
                    for e in entries:
                        e.clear()
            except (ValueError, OSError) as e:
                self._tell(str(e))
        for name, entry in (("When I say", self.when), ("do this", self.then)):
            entry.setMinimumWidth(300)
            self._row(name, entry)
        teach, remember = QPushButton("Add"), QPushButton("Add")
        teach.clicked.connect(lambda: add(self.taught.teach, self.when, self.then))
        self.then.returnPressed.connect(teach.click)
        self._row("", teach).setAccessibleName("Add the phrase")
        self._card("Something to remember")
        self.note.setMinimumWidth(300)
        self._row("Remember that", self.note)
        remember.clicked.connect(lambda: add(self.taught.remember, self.note))
        self.note.returnPressed.connect(remember.click)
        self._row("", remember).setAccessibleName("Add what to remember")
        self._card("What I taught")
        self._list, self._lines = self._grid, []
        self.forget = QPushButton("Forget everything")
        self.forget.clicked.connect(self._forget_all)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.forget)
        self._rows.addLayout(row)

    def _forget_all(self):
        if self.forget.text() == "Forget everything":
            self.forget.setText("Really forget all of it?")
            QTimer.singleShot(5000, lambda: self.forget.setText("Forget everything"))
            return
        self.forget.setText("Forget everything")
        self._remove()

    def _remove(self, **what):
        try:
            self.taught.remove(**what) if what else self.taught.clear()
        except OSError as e:
            self._tell(str(e))

    # Showing what changed elsewhere
    def _show_taught(self):
        for w in self._lines:
            w.hide()
            w.deleteLater()
        self._lines = []
        known = [(f"“{said}” means “{means.rstrip('.')}”", {"phrase": said}) for said, means in self.taught.phrases.values()]
        known += [(note, {"note": note}) for note in self.taught.notes]
        self.forget.setVisible(bool(known))
        for text, what in known or [("Nothing yet.", None)]:
            label, at = QLabel(text, wordWrap=True, textFormat=Qt.TextFormat.PlainText), self._list.rowCount()
            label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            self._list.addWidget(label, at, 0, 1, 2)
            self._lines.append(label)
            if what:
                button = QPushButton("Forget", accessibleName=f"Forget: {text}")
                button.clicked.connect(lambda _=False, w=what: self._remove(**w))
                self._list.addWidget(button, at, 2)
                self._lines.append(button)

    def set_look(self, look: Look, to: Skin | None):
        for part, (show, widget) in self._show.items():
            widget.blockSignals(True)
            show(getattr(look, part))
            widget.blockSignals(False)
        if look.spot:
            self.places.setCurrentIndex(-1)
        self.places.setPlaceholderText("Where you dragged it")
        for key, entry in self.words.items():
            if not entry.hasFocus():
                entry.setText(look.words.get(key, ""))
        if to:
            to = window_skin(to)
            self.setStyleSheet(style(to, 1) + more_style(to))
            self.preview.moving = look.motion
            for w in self._drawn:
                w.skin = to
                w.update()

    def set_account(self, ok: bool, addon=False):
        end = account.key_end()
        self.account.setText("Your own Claude Code is connected and does the thinking." if addon else
                             "Not connected to Claude yet." if not ok else
                             f"Connected with your API key ending in {end}. It is kept safe on this computer." if end else "Connected to Claude.")
        self.connect_button.setText("Use another key" if end else account.BUTTON)
        self.disconnect_button.setVisible(bool(end) and not self.settings.use_api_key)

    def _show_microphones(self, names: list):
        now, box = self.settings.microphone, self.microphones
        box.clear()
        box.addItem("The computer's own choice", "")
        for name in names:
            box.addItem(name, name)
        if now and now not in names:
            box.addItem(f"{now} (not plugged in)", now)
        box.setCurrentIndex(box.findData(now))

    def refresh(self):
        """What may have changed outside this window."""
        for part, switch in self._flags.items():
            switch.setChecked(getattr(self.settings, part))
        self.at_login.setChecked(login.starts())
        self.how.setText(f"To start, press {key_names(self.settings.hotkey)}, or click the round button at the left of the bar.")
        threading.Thread(target=lambda: self._found.emit(ear.microphones()), daemon=True).start()

    # The window itself
    def open(self, beside=None):
        """beside: the bar, which it should not cover."""
        if not self.isVisible():
            self.refresh()
            area = self.screen().availableGeometry() if beside is None else beside.screen_now().availableGeometry()
            self.resize(min(self.width(), area.width()), min(self.height(), area.height() - 40))
            x, y = area.center().x() - self.width() // 2, area.center().y() - self.height() // 2
            if beside is not None and self.geometry().translated(x - self.x(), y - self.y()).intersects(beside.geometry()):
                bar = beside.geometry()
                room = {bar.left() - self.width(): bar.left() - area.left(), bar.right(): area.right() - bar.right()}
                x = max(room, key=room.get)
                x = max(area.left(), min(x, area.right() - self.width()))
            self.move(x, y)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _remember_place(self):
        self.box = pixels(self.frameGeometry()) if self.isVisible() else None

    def covers(self, x: int, y: int) -> bool:
        return bool(box := self.box) and box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]

    def changeEvent(self, event):
        if event.type() == event.Type.ActivationChange:
            self.typing = self.isActiveWindow()
        super().changeEvent(event)

    def moveEvent(self, event):
        self._remember_place()

    def resizeEvent(self, event):
        self._remember_place()

    def showEvent(self, event):
        super().showEvent(event)
        hide_from_capture(self)
        self._remember_place()

    def hideEvent(self, event):
        self.box, self.typing = None, False
        self.gone.emit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)
