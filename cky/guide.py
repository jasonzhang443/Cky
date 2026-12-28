"""The setup guide: one step at a time through what the system has to allow, then connecting Claude and a short try-out.

It explains, opens the right page and notices by itself when something was allowed. It never presses anything in the
system's settings: what the app may do is for the person to decide there. The same goes for the questions that the
person's own Claude Code asks. There is no sign-in with a Claude plan here: that happens only inside Claude Code.
"""
import os
import re
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import NAME, account, addon, permissions, pointer_art
from .config import host_app, key_names
from .look import Skin
from .settings_window import more_style, window_skin
from .ui import hide_from_capture, pixels, style

NAMES = {"microphone": "Microphone", "screen": "Screen", "control": "Control", "claude": "Claude", "try": "Try it"}


def listed(lines: list[str]) -> str:
    return "<ol style='margin-left:-22px'>" + "".join(f"<li style='margin-bottom:5px'>{t.replace('&', '&amp;')}</li>" for t in lines) + "</ol>"


def beside_bar(area: QRect, bar: QRect, narrowest: int) -> QRect:
    """Where the guide goes: at the left, or at the right if the bar is in the way, and narrower if it still is."""
    wide, high = min(500, area.width()), min(700, area.height() - 40)
    place = QRect(area.left() + 12, max(area.top(), area.top() + (area.height() - high) // 2 - 14), wide, high)
    if place.adjusted(0, 0, 12, 40).intersects(bar):  # 40: the title bar
        left, right = bar.left() - area.left() - 24, area.right() - bar.right() - 24
        place.setWidth(min(wide, max(left, right, narrowest)))
        if right > left:
            place.moveRight(area.right() - 12)
    return place


def browse(page: str):
    QDesktopServices.openUrl(QUrl(page))


def connect_key(key: str) -> str:
    """Checks a key with Anthropic and keeps it. Returns "" or what is wrong, never with the key in it. Takes some seconds."""
    if key.startswith("sk-ant-oat"):
        return f"That is a sign-in for a Claude plan, not an API key. {NAME} can't use it."
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,}", key):
        return "That doesn't look like a whole API key. Copy it again and paste it here."
    if wrong := account.problem_with(key):
        return ("Anthropic doesn't know this key. Copy it again, or make a new one." if "x-api-key" in wrong else
                "Anthropic can't be reached. Check your internet connection and try again." if "Could not reach" in wrong else wrong)
    try:
        account.save_key(key)
    except (OSError, ValueError, subprocess.SubprocessError):  # the error itself could show the key
        return "The key works, but this computer did not keep it. Try again."
    os.environ["ANTHROPIC_API_KEY"] = key
    return ""


def explained_claude(way: str, installed: bool, system: str) -> tuple[str, list[str], str]:
    """As explained(), for the two ways to use Claude."""
    if way == "key":
        kept = {"darwin": "in your Mac's keychain", "win32": "encrypted in your Windows account"}.get(system, "in a file only you can read")
        return ("With a key, Claude works for you on an account of your own at Anthropic. It gets the text on your screen with each request.",
                ["Press the button below. In your browser, sign in to the Claude Console or make an account.",
                 "New there? Buy some credit under Billing. A Claude plan such as Pro or Max doesn't count here.",
                 "Press Create key. If you're asked where you want to use it, choose Somewhere else.",
                 f"Name it {NAME}, link it to yourself, and choose a workspace as its scope, not Organization.",
                 "Copy the key, which is shown only once. Paste it here and press Connect."],
                f"Anthropic bills you for what you use. The key stays on this computer, {kept}, and is only sent to Anthropic.")
    why = "For people with a Claude plan. Your own Claude Code does the thinking, and it counts toward your plan. You sign in there, never in " + NAME + "."
    limits = ("This is experimental, and Anthropic hasn't reviewed it. Claude gets the text on your screen, but no pictures. "
              "On a Team or Enterprise plan, an owner has to turn on channels first.")
    if not installed:
        return why, ["Press the button below and install Claude Code the way Anthropic's page says.",
                     f"Come back to this window. {NAME} looks for it again."], limits
    return (why, ["Press the button below. Claude Code opens in a second window. The next questions come there, and you answer them.",
                  "If you aren't signed in yet, it asks you to sign in.",
                  "The first time, it asks whether you trust the folder, which is empty. To go on, choose “Yes, I trust this folder”. "
                  "Pressing Return right away closes the window.",
                  f"Every time, it warns about a “development channel”. That is how {NAME} hands it your requests, and {NAME} is not on "
                  f"Anthropic's approved list. Only confirm if you trust {NAME}.",
                  f"Keep that window open while you use {NAME}. After each start, Connect Claude on the bar opens it again."], limits)


def explained(step: str, system: str) -> tuple[str, list[str], str]:
    """Why, what to do, and what to know before doing it."""
    app = host_app()
    where = "Applications" if app != "Terminal" else "the Utilities folder in Applications"
    if step == "microphone":
        why = f"{NAME} listens for what you ask. Your voice is turned into text on this computer."
        if system == "win32":
            return why, ["Press the button below. The microphone page opens.",
                         "Turn on “Microphone access”, “Let apps access your microphone” and “Let desktop apps access your microphone”."], ""
        return why, [f"Press the button below. If the Mac asks whether {app} may use the microphone, press Allow.",
                     f"If the settings open instead, find {app} under {permissions.page(step)} and turn on its switch."], ""
    if step == "screen":
        return (f"{NAME} reads the text on your screen to find buttons and fields.",
                ["Press the button below. If the Mac asks, press Open System Settings.",
                 f"If you see a list of pages, click {permissions.page(step)}.",
                 f"Turn on the switch next to {app}. If {app} isn't there, click + and pick it in {where}.",
                 f"If the Mac says that {app} has to quit first, choose Quit & Reopen. This guide comes back and goes on here."], "")
    terminal = (" You start it from Terminal, so everything else you run in Terminal gets this too. Remove it when you stop "
                f"using {NAME}." if app == "Terminal" else "")
    why = f"{NAME} clicks and types for you, and notices the keys that stop it."
    if not permissions.overrides():
        return (why, ["Press the button below. If the Mac asks, press Open System Settings.",
                      f"If you see a list of pages, click {permissions.page(step)}.",
                      f"Turn on the switch next to {app}, and enter your password."],
                f"This lets {app} read and control the apps on your Mac.{terminal}")
    return (why, [f"Press the button below. If the Mac asks, press Open System Settings. The page {permissions.page(step)} opens. "
                  "It is in Privacy & Security.",
                  f"Click + below the list and choose {app}. If it isn't shown, press Choose App and pick it in {where}.",
                  f"Press the gray button Override System Protections. {NAME} doesn't work yet with the limited option, Choose Apps.",
                  "Read the five warnings. If you agree, press OK next to each one. Scroll down for the last ones.",
                  "Press Allow System & App Protection Override, enter your password and press Modify Settings."],
            f"The red warnings are true: this lets {app} read and control everything on your Mac, including files, messages and "
            f"passwords on the screen. Only allow it if you trust {NAME} with that. It can't work without it.{terminal}")


class Step(QWidget):
    """One line at the top: a number, or a check mark once it is done."""

    def __init__(self, number: int, name: str):
        super().__init__()
        self.number, self.name, self.done, self.here, self.skin = number, name, False, False, None
        self.setFixedHeight(46)

    def show_state(self, done: bool, here: bool):
        self.done, self.here = done, here
        self.setAccessibleName(f"{self.name}: {'done' if done else 'now' if here else 'to do'}")
        self.update()

    def paintEvent(self, _):
        s, p, mid = self.skin, QPainter(self), self.width() / 2
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#30a46c" if self.done else s.accent if self.here else s.line)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(mid, 13), 12, 12)
        if self.done:
            p.setPen(QPen(QColor("#ffffff"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([QPointF(mid - 5, 13), QPointF(mid - 1.5, 17), QPointF(mid + 5.5, 9)])
        else:
            p.setPen(QColor(s.on_accent if self.here else s.ink))
            p.drawText(QRectF(mid - 12, 1, 24, 24), Qt.AlignmentFlag.AlignCenter, str(self.number))
        p.setPen(QColor(s.ink if self.here else s.quiet))
        p.drawText(QRectF(0, 28, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.name)


class Drawing(QWidget):
    """What to look for in the system's settings, drawn simply. A dot shows where to press."""

    def __init__(self):
        super().__init__()
        self.kind, self.app, self.page, self.skin, self.moving = "", "", "", None, True
        self.setFixedHeight(118)
        self.timer = QTimer(self, interval=40, timeout=self.update)

    def show_step(self, kind: str, page: str):
        self.kind, self.page, self.app = kind, page, host_app()
        self.setAccessibleName({"allow": "A question with an Allow button", "switch": f"The switch next to {self.app}, turned on",
                                "override": "The + button, the gray button at the left, and OK next to each warning"}.get(kind, ""))
        self.setVisible(bool(kind))

    def showEvent(self, _):
        self.timer.start() if self.moving else None

    def hideEvent(self, _):
        self.timer.stop()

    def _text(self, p, x, y, w, h, text, color, size=11, bold=False, align=Qt.AlignmentFlag.AlignLeft):
        font = QFont(self.font())
        font.setPixelSize(size)
        font.setBold(bold)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(QRectF(x, y, w, h), align | Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(w)))

    def _box(self, p, x, y, w, h, fill, round_by=7.0, line=None):
        p.setPen(QPen(QColor(line), 1) if line else Qt.PenStyle.NoPen)
        p.setBrush(QColor(fill))
        p.drawRoundedRect(QRectF(x, y, w, h), round_by, round_by)

    def _button(self, p, x, y, w, text, fill, ink):
        self._box(p, x, y, w, 20, fill, 6)
        self._text(p, x + 3, y, w - 6, 20, text, ink, 10, align=Qt.AlignmentFlag.AlignHCenter)

    def _press(self, p, x, y, scale=.5):
        """Our own pointer, clicking."""
        s, since = self.skin, time.monotonic() % 1.8 / .5 if self.moving else 1
        p.save()
        p.translate(x, y)
        p.scale(scale, scale)
        if since < 1:
            pointer_art.click(p, "rings", s.accent, s.glow, since)
        art = pointer_art.picture(s.accent, s.glow, 1, self.devicePixelRatioF()) if not hasattr(self, "_art") or self._of != (s.accent, s.glow) else self._art
        self._art, self._of = art, (s.accent, s.glow)
        p.drawPixmap(QPointF(-pointer_art.TIP, -pointer_art.TIP), art)
        p.restore()

    def paintEvent(self, _):
        s, p, w = self.skin, QPainter(self), self.width()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self._box(p, 0, 0, w, self.height(), s.raised, 12)
        if self.kind == "allow":
            x = w / 2 - 130
            self._box(p, x, 12, 260, 94, s.paper, 11, s.line)
            self._text(p, x + 14, 22, 232, 18, f"“{self.app}” would like to", s.ink, 12, True, Qt.AlignmentFlag.AlignHCenter)
            self._text(p, x + 14, 39, 232, 18, "access the microphone.", s.ink, 12, True, Qt.AlignmentFlag.AlignHCenter)
            self._button(p, x + 14, 72, 112, "Don't Allow", s.line, s.ink)
            self._button(p, x + 134, 72, 112, "Allow", "#2f7cf6", "#ffffff")
            self._press(p, x + 222, 84)
        elif self.kind == "switch":
            x, wide = w / 2 - 170, 340
            self._box(p, x, 10, wide, 98, s.paper, 11, s.line)
            self._text(p, x + 14, 14, wide - 28, 22, self.page, s.ink, 12, True)
            for i, (name, on) in enumerate((("Another app", False), (self.app, True))):
                y = 40 + i * 32
                p.setPen(QPen(QColor(s.line), 1))
                p.drawLine(QPointF(x + 14, y), QPointF(x + wide - 14, y))
                self._box(p, x + 16, y + 7, 18, 18, s.accent if on else s.line, 5)
                self._text(p, x + 44, y, 200, 32, name, s.ink if on else s.quiet, 12, on)
                self._box(p, x + wide - 46, y + 8, 30, 16, "#30a46c" if on else s.line, 8)
                self._box(p, x + wide - (30 if on else 44), y + 10, 12, 12, "#ffffff", 6)
            self._press(p, x + wide - 24, 88)
        elif self.kind == "override":
            wide = (w - 40) / 3
            for i in range(3):
                x = 10 + i * (wide + 10)
                self._box(p, x, 10, wide, 98, s.paper, 9, s.line)
                self._text(p, x + 8, 13, wide - 12, 18, ("1. Click +", "2. The gray button", "3. OK, five times")[i], s.ink, 11, True)
                if i == 0:
                    self._box(p, x + 8, 36, wide - 16, 42, s.raised, 6)
                    self._box(p, x + 8, 82, 34, 18, s.raised, 5)
                    self._text(p, x + 12, 80, 14, 20, "+", s.ink, 14, True)
                    self._text(p, x + 29, 80, 14, 20, "−", s.quiet, 14, True)
                    self._press(p, x + 16, 92, .42)
                elif i == 1:
                    self._text(p, x + 8, 34, wide - 14, 16, f"“{self.app}” to control", s.quiet, 10)
                    self._button(p, x + 8, 56, wide - 16, "Override System…", "#8b8d98", "#ffffff")
                    self._button(p, x + 8, 81, wide - 16, "Choose Apps", "#2f7cf6", "#ffffff")
                    self._press(p, x + wide - 16, 69, .42)
                else:
                    for n in range(3):
                        self._box(p, x + 8, 40 + n * 22, wide - 58, 6, s.line, 3)
                        self._box(p, x + 8, 49 + n * 22, wide - 76, 4, s.line, 2)
                        self._button(p, x + wide - 42, 36 + n * 22, 34, "OK", "#d93a3f", "#ffffff")
                    self._press(p, x + wide - 10, 56, .42)


class Guide(QWidget):
    start_again, finished = Signal(), Signal()
    connected = Signal()  # a new key was saved
    _seen, _found, _checked, _opened = Signal(dict), Signal(bool), Signal(str), Signal(str)
    LOOK_S = 1.0       # between looks at what is allowed
    MOVE_ON_MS = 1100  # long enough to see the check mark

    WAIT_MS = 4000     # for the app to open by itself (guard.py) before it is started again

    def __init__(self, settings, look=permissions.now, ask=permissions.ask, steps=None, system=None, claude=None):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint, objectName="window")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle(f"Set up {NAME}")
        self.settings, self._look, self._ask, self.system = settings, look, ask, system or sys.platform
        self.needs = [*(permissions.steps() if steps is None else steps)]
        with_claude = not account.personal if claude is None else claude  # the personal copy has its own way
        self.names = [*self.needs, *(["claude"] if with_claude else []), "try"]
        self.claude = ""     # "key" or "code" once connected
        self.way = settings.claude_way
        self.installed = None  # whether Claude Code is there. None: not known yet
        self.later = self.alone = self.checking = False  # alone: opened only to connect Claude
        self.state = {}
        self.blocked = "control" in self.needs  # until guard.py finds that everything works
        self.known = False  # whether it has looked yet
        self.over = False   # only a fresh start helps
        self.tired = False  # it was started again just now and that did not help, so don't go on doing that
        self.at, self.heard, self.stopped, self.skipped, self.ending = "", False, False, False, False
        self.box, self.typing = None, False  # as in Bar: read by other threads
        self.resize(500, 700)
        self.setMinimumSize(380, 320)

        self.steps = {n: Step(i, NAMES[n]) for i, n in enumerate(self.names, 1)}
        top = QHBoxLayout()
        for w in self.steps.values():
            top.addWidget(w)
        self.title, self.why = QLabel(objectName="title", wordWrap=True), QLabel(wordWrap=True)
        self.drawing, self.how = Drawing(), QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText)
        self.warning = QLabel(wordWrap=True)
        self.ways, both = QWidget(), QHBoxLayout()
        both.setContentsMargins(0, 0, 0, 0)
        self.ways.setLayout(both)
        group = QButtonGroup(self)
        self.way_buttons = {"key": QPushButton("Use an API key\nRecommended"), "code": QPushButton("Use my Claude Code\nExperimental")}
        for way, button in self.way_buttons.items():
            button.setObjectName("way")
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, w=way: self._choose(w))
            group.addButton(button)
            both.addWidget(button, 1)
        self.entry = QLineEdit(placeholderText="Paste your key here", echoMode=QLineEdit.EchoMode.Password, objectName="key")
        self.entry.setAccessibleName("API key")
        self.entry.textChanged.connect(lambda _: self._show_go())
        self.entry.returnPressed.connect(lambda: self.entry.text().strip() and self.go.isEnabled() and self._go())
        self.card = QFrame(objectName="card")
        QVBoxLayout(self.card).addWidget(self.warning)
        page = QWidget(objectName="page")
        rows = QVBoxLayout(page)
        rows.setContentsMargins(2, 0, 12, 0)
        rows.setSpacing(10)
        for w in (self.title, self.ways, self.why, self.card, self.drawing, self.how, self.entry):
            rows.addWidget(w)
        rows.addStretch()
        self.scroll = QScrollArea(widgetResizable=True, horizontalScrollBarPolicy=Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(page)
        self.news = QLabel(objectName="hint", wordWrap=True)
        self.go, self.skip = QPushButton(objectName="connect"), QPushButton()
        self.go.clicked.connect(self._go)
        self.skip.clicked.connect(self._skip)
        below = QHBoxLayout()
        below.addWidget(self.news, 1)
        below.addWidget(self.skip)
        below.addWidget(self.go)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(18, 16, 12, 14)
        whole.setSpacing(12)
        whole.addLayout(top)
        whole.addWidget(self.scroll, 1)
        whole.addLayout(below)

        self._on = threading.Event()
        self._seen.connect(self._show_state)
        self._found.connect(self._show_found)
        self._checked.connect(self._show_checked)
        self._opened.connect(self._show_opened)
        self.waiting = QTimer(self, interval=self.WAIT_MS, singleShot=True, timeout=self._again)
        self.moving_on = QTimer(self, interval=self.MOVE_ON_MS, singleShot=True, timeout=self._move_on)

    # Where it is
    def _next(self) -> str:
        for name in self.needs:
            if self.state.get(name, "missing") == "missing" and not (name == "microphone" and (self.skipped or self.alone)):
                return name
        if self.blocked:
            return "start"
        if "claude" in self.names and (self.alone or not (self.claude or self.later)):
            return "claude"
        return "try"

    def _done(self, name: str) -> bool:
        if name == "try":
            return self.heard and self.stopped
        return bool(self.claude) if name == "claude" else self.state.get(name, "missing") != "missing"

    def show_step(self, name: str):
        self.at = name
        self.ways.setVisible(name == "claude")
        self.entry.setVisible(False)
        self.go.setEnabled(True)
        if name == "start":
            self._show_start()
        elif name == "claude":
            self._show_claude()
        elif name == "try":
            self._show_try()
        else:
            why, how, warning = explained(name, self.system)
            self.title.setText({"microphone": f"Let {NAME} hear you", "screen": f"Let {NAME} see the screen",
                                "control": f"Let {NAME} click and type"}[name])
            self.why.setText(why)
            self.how.setText(listed(how))
            self.warning.setText(warning)
            self.card.setVisible(bool(warning))
            kind = "switch" if self.system == "win32" else "allow" if name == "microphone" else \
                "override" if name == "control" and permissions.overrides() else "switch"
            self.drawing.show_step(kind if self.system != "win32" else "", "" if self.system == "win32" else permissions.page(name))
            self.go.setText("Turn on the microphone" if name == "microphone" else "Open System Settings")
            self.skip.setText("Skip, I'll type")
            self.skip.setVisible(name == "microphone")
            self.news.setText("I notice by myself when it's done.")
        self._marks()
        self.scroll.verticalScrollBar().setValue(0)

    def _marks(self):
        for name, step in self.steps.items():
            step.show_state(self._done(name), name == self.at)

    def _show_start(self):
        """Everything is allowed, but the app does not work yet."""
        self.drawing.show_step("", "")
        self.card.hide()
        self.title.setText("Almost there" if self.tired else "That's everything")
        self.why.setText(f"Everything looks allowed, but the Mac still doesn't let {NAME} work. In the settings, select "
                         f"{host_app()} on the page {permissions.page('control')}, press −, and add it again with +. "
                         f"Do the same under {permissions.page('screen')}. Then start {NAME} again." if self.tired else
                         f"{NAME} is starting with what you allowed. If it has to close and open again for that, it does so by itself.")
        self.how.setText("")
        self.news.setText("")
        self.go.setText(f"Start {NAME} again")
        self.skip.hide()

    def _show_claude(self):
        why, how, warning = explained_claude(self.way, bool(self.installed), self.system)
        self.drawing.show_step("", "")
        self.title.setText("How should " + NAME + " use Claude?")
        for way, button in self.way_buttons.items():
            button.setChecked(way == self.way)
        self.why.setText(why)
        self.how.setText(listed(how))
        self.warning.setText(warning)
        self.card.show()
        self.entry.setVisible(self.way == "key")
        self.skip.setText("Later")
        self.skip.setVisible(not self.alone)
        end = account.key_end()
        self.news.setText("Your Claude Code is connected ✓" if self.claude == "code" else
                          (f"Connected ✓ Your key ends in {end}." if end else "Connected ✓") if self.claude else
                          "Simple commands such as “scroll down” work without Claude." if not self.alone else "")
        self._show_go()
        if self.way == "code" and not self.installed:
            self._find()

    def _show_go(self):
        if self.at != "claude":
            return
        if self.way == "key":
            text = "Connect" if self.entry.text().strip() else "Done" if self.claude == "key" else "Open the keys page"
        else:
            text = "Done" if self.claude == "code" else "Open Claude Code" if self.installed else \
                "Looking for Claude Code…" if self.installed is None else "Get Claude Code"
        self.go.setText(text)
        self.go.setEnabled(not self.checking and not (self.way == "code" and self.installed is None and self.claude != "code"))

    def _choose(self, way: str):
        self.way = self.settings.claude_way = way
        self.settings.save()
        self._show_claude()

    def _find(self):
        """Looks for Claude Code, which can take some seconds."""
        threading.Thread(target=lambda: self._found.emit(bool(addon.claude_code())), daemon=True).start()

    def _show_found(self, installed: bool):
        if installed != self.installed:
            self.installed = installed
            if self.at == "claude" and self.way == "code":
                self._show_claude_again()

    def _show_claude_again(self):
        """As _show_claude, without looking for Claude Code once more."""
        _, how, _ = explained_claude(self.way, bool(self.installed), self.system)
        self.how.setText(listed(how))
        self._show_go()

    def _connect(self):
        key = self.entry.text().strip()
        self.checking = True
        self.news.setText("Asking Anthropic about the key…")
        self._show_go()
        threading.Thread(target=lambda: self._checked.emit(connect_key(key)), daemon=True).start()

    def _show_checked(self, wrong: str):
        self.checking = False
        if wrong:
            if self.at == "claude":
                self.news.setText(wrong)
        else:
            self.entry.clear()
            self.connected.emit()
            self.set_claude("key")
            if self.at == "claude":
                self._show_claude()
        self._show_go()

    def _show_opened(self, wrong: str):
        self.checking = False
        if self.at == "claude" and self.way == "code" and not self.claude:
            self.news.setText(wrong or "Answer the questions in the other window. I notice when it's connected.")
        self._show_go()

    def set_claude(self, how: str):
        """How Claude is connected now: "key", "code", or "" for not at all."""
        if how == self.claude or "claude" not in self.names:
            return
        self.claude = how
        if self.isVisible():
            self._marks()
            if self.at == "claude":
                self._show_claude()
            if self.at != self._next() and not self.moving_on.isActive():
                self.moving_on.start(self.MOVE_ON_MS)

    def _show_try(self):
        self.drawing.show_step("", "")
        self.card.hide()
        voice = bool(self.state.get("microphone") != "missing")
        mark = lambda done: "✓ " if done else ""
        self.title.setText(f"{NAME} is ready" if self.heard and self.stopped else "Try it")
        self.why.setText("Open something long first, such as a page in your browser, and click on it.")
        start = f"Press {key_names(self.settings.hotkey)}, or the round button on the bar. Then say “scroll down”." if voice else \
            "Type “scroll down” in the bar and press Return."
        self.how.setText(f"<ol style='margin-left:-22px'><li style='margin-bottom:9px'>{mark(self.heard)}{start}</li>"
                         f"<li>{mark(self.stopped)}Press Esc twice. That stops {NAME} at any time, whatever it is doing.</li></ol>")
        self.news.setText("Great, both work." if self.heard and self.stopped else "")
        self.go.setText("Done")
        self.skip.hide()

    # What the person does
    def _go(self):
        if self.at in self.needs:
            self._ask(self.at)
            self.news.setText("Waiting for you to allow it…")
        elif self.at == "start":
            self._again()
        elif self.at == "claude" and self.go.text() != "Done":
            if self.way == "key":
                self._connect() if self.entry.text().strip() else browse(account.KEYS_PAGE)
            elif self.installed:
                self.checking = True
                self._show_go()
                threading.Thread(target=lambda: self._opened.emit(addon.open_window()), daemon=True).start()
            else:
                browse(addon.GET_IT)
        else:
            self.close()

    def _skip(self):
        if self.at == "claude":
            self.later = True
        else:
            self.skipped = True
        self._move_on()

    def _again(self):
        if not self.ending:
            self.ending = True
            self.start_again.emit()

    def _move_on(self):
        if (name := self._next()) != self.at:
            self.show_step(name)
        if name == "start" and not self.tired and not self.waiting.isActive():
            self.waiting.start()
        elif name != "start":
            self.waiting.stop()

    def set_open(self, on: bool):
        """Whether the app works now. Once it has stopped working, only a fresh start helps."""
        self.over |= not self.blocked and not on
        self.blocked = not on
        if on:
            self.waiting.stop()
        if self.at in ("start", "claude", "try") and self.isVisible():
            self._move_on()

    def tried(self, what: str):
        """For the try-out: "scroll" or "stop" has just happened."""
        if self.at != "try" or self.blocked or not self.isVisible():
            return
        if what == "scroll":
            self.heard = True
        else:
            self.stopped = True
        self._show_try()
        self._marks()

    # What the system says
    def _watch(self, on: threading.Event):
        while on.is_set():
            self._seen.emit(self._look())
            time.sleep(self.LOOK_S)

    def _show_state(self, state: dict):
        if self.ending or state == self.state and self.known:
            return
        if not self.known:  # what was done before the guide opened needs no waiting
            self.state, self.known = dict(state), True
            self.moving_on.stop()
            self._marks()
            self._move_on()
            if self.at == "try":
                self._show_try()  # it says how to talk, which depends on the microphone
            return
        self.state = dict(state)
        self._marks()
        if self.at != self._next() and not self.moving_on.isActive():
            if self.at in self.needs and state.get(self.at) != "missing":
                self.news.setText("Done ✓")
            self.moving_on.start(self.MOVE_ON_MS)

    # The window itself
    def set_look(self, look, to: Skin):
        to = window_skin(to)
        self.setStyleSheet(style(to, 1) + more_style(to))
        self.drawing.moving = look.motion
        for w in (self.drawing, *self.steps.values()):
            w.skin = to
            w.update()

    def open(self, beside=None, only_claude=False):
        """At the left edge, so that the system's settings, which open in the middle, stay in view."""
        self.alone = only_claude
        if self.isVisible():
            self.show_step(self._next())
        else:
            self.skipped = self.later = self.known = False
            if only_claude and not self.blocked:
                self.state = dict.fromkeys(self.needs, "allowed")  # it works, so no need to wait for the first look
            self.show_step(self._next())
            area = (beside.screen_now() if beside else self.screen()).availableGeometry()
            place = beside_bar(area, beside.geometry() if beside else QRect(), self.minimumWidth())
            self.resize(place.size())
            self.move(place.topLeft())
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
            if self.typing and self.at == "claude" and self.way == "code" and not self.installed:
                self._find()  # it may have been installed just now
        super().changeEvent(event)

    def moveEvent(self, _):
        self._remember_place()

    def resizeEvent(self, _):
        self._remember_place()

    def showEvent(self, event):
        super().showEvent(event)
        hide_from_capture(self)
        self._remember_place()
        self._on = threading.Event()
        self._on.set()
        threading.Thread(target=self._watch, args=(self._on,), daemon=True).start()

    def hideEvent(self, _):
        self.box, self.typing = None, False
        self.entry.clear()
        self._on.clear()
        self.moving_on.stop()
        self.waiting.stop()
        if not self.ending:
            self.finished.emit()
