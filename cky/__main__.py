import sys
import threading
import time
from dataclasses import fields

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from . import NAME, account, permissions
from . import brain as brains
from .addon import AddonBrain
from .apps import Apps, keep_consoles_hidden
from .config import Settings, Timings, data_dir, key_names
from .copying import Copying
from .dictation import HOW
from .eye import make_eye
from .focus import Focus
from .guard import KEYS, Guard
from .guide import Guide
from .hands import Hands, Watcher
from .lists import Lists
from .look import Looks, skin
from .lookout import Lookout
from .notes import Notes
from .numbers import Numbers
from .quick import Quick
from .reading import Reading
from .runner import Runner
from .selection import Selection
from .session import Session
from .settings_window import SettingsWindow
from .snippets import Snippets
from .speaker import Speaker
from .taught import Taught
from .timers import Timers
from .ui import Bar, Bridge, Clipboard, Cursor, Overlay, borrowed, pixels
from .voice import Voice


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(NAME)
    app.setQuitOnLastWindowClosed(False)
    settings, timings, ui = Settings.load(), Timings(), Bridge()
    settings.save()  # leaves a file with every setting in it, ready to edit
    account.prepare(settings)
    keep_consoles_hidden()

    bar, overlay = Bar(), Overlay()
    eye, hands, apps = make_eye(), Hands(settings.own_pointer), Apps()
    eye.fps = settings.watch_fps
    overlay.area = lambda: eye.area
    eye.tags = overlay.tags
    eye.drawn = lambda: bool(overlay.shapes) or cursor is not None and cursor.isVisible()
    eye.on_error = ui.failed.emit
    eye.ignore = lambda: [box for box in (bar.box, window.box, guide.box) if box]

    def before_click(x, y):
        if bar.covers(x, y):
            ui.aside.emit(x, y)
            time.sleep(0.08)
        if window.covers(x, y) or guide.covers(x, y):
            ui.in_the_way.emit()
            time.sleep(0.15)

    runner = Runner(eye, hands, apps, before_click)

    # Session talks to the interface only through these thread-safe signals.
    class Screenside:
        status, said, reply, failed = ui.status.emit, ui.said.emit, ui.reply.emit, ui.failed.emit
        busy, draw, ask, settings = ui.busy.emit, ui.draw.emit, ui.ask.emit, ui.settings.emit
        beep, appear = ui.beep.emit, ui.appear.emit

    looks = Looks(data_dir() / "look.json", ui.look.emit, QFontDatabase.families())
    taught = Taught(data_dir() / "taught.json")
    window = SettingsWindow(settings, looks, taught)
    guide = Guide(settings)
    session, cursor = Session(runner, Screenside, timings, looks, taught), None
    session.numbers = Numbers(eye.scene, ui.draw.emit)
    session.quick, session.lists = Quick(), Lists(data_dir() / "lists.json")
    session.copying = Copying(eye.scene, Clipboard(app.clipboard()).put)
    runner.selection = Selection(borrowed(app), hands)
    runner.selection.quick = session.quick
    runner.selection.lists = session.lists
    session.notes = runner.selection.notes = Notes(data_dir() / "notes.json")
    session.snippets = runner.selection.snippets = Snippets(data_dir() / "snippets.json")
    app.aboutToQuit.connect(runner.selection.settle)
    session.lookout = Lookout(eye.scene, session.spotted)
    ui.beep.connect(app.beep)
    ui.appear.connect(lambda: bar.isVisible() or bar.show())
    if hands.pointer:
        cursor = Cursor()
        ui.glide.connect(cursor.glide)
        ui.tap.connect(cursor.tap)
        ui.busy.connect(cursor.keep)
        hands.on_glide, hands.on_tap = ui.glide.emit, ui.tap.emit
        if sys.platform != "linux":  # there every click does
            hands.on_borrow = lambda: ui.status.emit("Borrowing your pointer for a moment. This only answers to the real one.")
        hands.scrolled = eye.scrolled
        # macOS often cannot name the front app when that is Chrome or built like it, so it is never asked.
        if eye._tree:
            eye._tree.target = lambda: hands.pointer.app() if session.working else hands.pointer.front()
        else:  # Linux, where a window manager's frame around the picture would catch the clicks
            cursor.setWindowFlag(Qt.WindowType.X11BypassWindowManagerHint)
    usual = brains.ClaudeCodeBrain(settings, runner, session, timings)

    if not (settings.pictures_agreed or account.personal):
        def agree() -> bool:
            yes = session.approval("Let Claude see parts of your screen as pictures while it works for you: photos, charts and "
                                   "things that move. Fields for passwords and card numbers are blanked out, "
                                   "but one without a clear label can be missed. An eye on my bar shows when I can. You can change this in the settings.")
            if session.answered:  # no answer means that it is asked again another time
                settings.pictures_agreed = yes
                if yes:
                    settings.save()
                else:
                    pictures(False)
            return yes
        usual.sight.agree = agree
    usual.sight.watching = ui.watching.emit
    ui.watching.connect(bar.set_watching)

    def pictures(on: bool):
        settings.pictures = on
        settings.save()
        changed("pictures")
        ui.settled.emit()

    session.pictures = pictures

    def close_eye():  # also while a question is open, which stays on the bar
        pictures(False)
        session.learn("stop looking at my screen")

    bar.eye_clicked.connect(close_eye)

    def addon_changed(on):
        ui.status.emit("Your own Claude Code is connected. Ready." if on else "Your Claude Code has disconnected.")
        threading.Thread(target=check_account, daemon=True).start()

    session.brain = AddonBrain(usual, usual.prompt(sight=False), addon_changed)

    worn = None

    def dress(*_):
        nonlocal worn
        look, before = looks.now, worn
        worn = new = skin(look, app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        bar.set_look(look, new)
        window.set_look(look, new)
        guide.set_look(look, new)
        overlay.wear(new)
        if cursor:
            cursor.wear(new, look.motion)
            if before and any(getattr(before, f.name) != getattr(new, f.name) for f in fields(new) if f.name.startswith("pointer")):
                area = bar.screen_now().availableGeometry()
                x, y, w, h = bar.box or pixels(area)
                top, bottom = pixels(area)[1], pixels(area)[1] + pixels(area)[3]
                spot = y + h / 2 if not bar.box else y + h + 60 if y + h + 100 < bottom else max(top + 40, y - 70)
                cursor.present(x + w / 2, spot, before.pointer_click != new.pointer_click, look.motion)

    dress()
    ui.look.connect(dress)
    app.styleHints().colorSchemeChanged.connect(dress)
    bar.expand_clicked.connect(lambda: looks.restyle({"compact": False}))
    voice = Voice(settings, session.heard, ui.voice.emit, timings)
    voice.on_speech = eye.needed

    def aloud(on=None) -> bool:
        if on is not None and on != settings.speak:
            settings.speak = on
            settings.save()
            ui.settled.emit()
        return settings.speak

    session.speaker, session.aloud = Speaker(), aloud
    session.speaker.hearing = lambda: voice.hearing

    def voiceless(text):
        aloud(False)  # or it would fail with every answer
        ui.failed.emit(f"{text}. I answer on the bar only.")

    session.speaker.on_trouble = voiceless
    session.reading = Reading(eye.scene, session.speaker, lambda: tuple(hands.mouse.position), session.numbers)
    runner.selection.read = session.reading.text
    voice.deafened = lambda: session.speaker.speaking and not session.working  # during work it has to hear “stop”
    eye.working = lambda: session.working or bar.typing

    ui.status.connect(bar.show_status)
    ui.said.connect(bar.show_said)
    ui.reply.connect(bar.show_status)
    ui.failed.connect(bar.show_failed)
    ui.busy.connect(bar.set_busy)
    ui.draw.connect(overlay.set_shapes)
    ui.ask.connect(bar.show_question)
    ui.aside.connect(bar.move_aside)
    ui.account.connect(bar.set_account)
    ui.account.connect(lambda ok: window.set_account(ok, session.brain.connected))
    ui.account.connect(lambda ok: guide.set_claude(how_connected()))

    def how_connected() -> str:
        return "code" if session.brain.connected else "key" if account.signed_in() else ""

    def connect(parent):
        if account.personal:
            account.sign_in(parent, connected)
        else:
            guide.open(bar, only_claude=True)

    def toggle_mic():
        if not guard.open:
            return
        voice.set_on(not voice.on.is_set())

    def dictate(on):
        dictation = session.dictation
        voice.dictate((lambda: dictation.before) if on and dictation else None)
        if on:
            voice.set_on(True)

    session.on_dictation = ui.dictate.emit
    ui.dictate.connect(dictate)
    session.on_deaf = ui.deaf.emit
    ui.deaf.connect(lambda: voice.set_on(False))

    def voice_state(state, detail):
        if state == "lost":
            voice.lost()
            return
        if state == "idle":
            if not session.working:
                voice.set_on(False)
            return
        bar.set_voice(state, detail)
        if session.dictation and state == "listening":
            bar.show_status(HOW)
        elif session.dictation and state in ("off", "error"):
            session.end_dictation()

    def hotkey():
        # The same keys start a session and stop it.
        if not guard.open:
            return
        if session.working:
            session.stop("Stopped.")
        elif window.keys.catching:
            return  # they are pressed to choose new ones
        elif bar.isVisible() and voice.on.is_set():
            voice.set_on(False)
            bar.hide()
            session.hush()
            session.numbers.hide()
            eye.on.clear()
            session.lookout.clear()  # nothing is read while the bar is closed
        else:
            bar.show()
            eye.on.set()
            voice.set_on(True)

    def check_account():
        ok = session.brain.connected or account.signed_in()
        ui.account.emit(ok)
        return ok

    def reconnect():
        if guard.open:  # otherwise nothing is connected yet, or any more
            session.brain.reconnect()

    def connected():
        check_account()
        reconnect()
        ui.status.emit("Connected to Claude. Ready.")

    # A sign-in can run out while the app is open, so any failure is a reason to look again.
    ui.failed.connect(lambda _: threading.Thread(target=check_account, daemon=True).start())

    def screen_changed(*_):
        overlay.set_shapes([])  # old drawings would point at the wrong places
        QTimer.singleShot(300, lambda: (bar.place(), bar._remember_place()))

    def follow_screen(*_):
        app.primaryScreen().availableGeometryChanged.connect(screen_changed)
        screen_changed()

    app.primaryScreenChanged.connect(follow_screen)
    app.screenAdded.connect(screen_changed)
    app.screenRemoved.connect(screen_changed)
    follow_screen()

    # The settings window
    waiting = False  # whether Claude has to be started afresh once the present task is done

    def changed(name):
        nonlocal waiting
        if name == "pictures":
            usual.sight.on = settings.pictures
            if not settings.pictures:
                usual.sight.end()
        if name in ("model", "effort", "pictures"):  # Claude is told at the start of a conversation what it can see
            waiting = True
            start_afresh()
        elif name == "hotkey":
            watcher.set_hotkey(settings.hotkey)
            window.refresh()
        elif name == "speak":
            session.hush()
        elif name == "watch_fps":
            eye.fps = settings.watch_fps
        else:
            voice.refresh(name)

    def start_afresh(*_):
        nonlocal waiting
        if waiting and not session.is_busy:
            waiting = False
            reconnect()

    def signed_out():
        try:
            account.forget_key()
        except OSError as e:
            ui.failed.emit(str(e))
        check_account()
        reconnect()

    def show_settings(on=True):
        if on:
            window.open(bar)
            bar.raise_()
        else:
            window.close()

    window.changed.connect(changed)
    window.sign_in.connect(lambda: connect(window))
    guide.connected.connect(connected)
    window.sign_out.connect(signed_out)
    bar.settings_clicked.connect(show_settings)
    ui.settings.connect(show_settings)
    ui.settled.connect(window.refresh)
    ui.in_the_way.connect(window.hide)
    ui.in_the_way.connect(guide.hide)
    ui.busy.connect(lambda _: QTimer.singleShot(0, start_afresh))
    ui.ask.connect(lambda _: bar.raise_())  # a question must not be hidden behind the settings

    focus = Focus()
    focus_timer = QTimer(interval=250, timeout=focus.remember)
    focus_timer.start()
    window.gone.connect(focus.give_back)

    def typed(text):
        if not guard.open:
            return
        if session.change_look(text) or session.learn(text):
            return  # the keyboard stays here, for the next change
        focus.give_back()
        # Long enough for the watcher to list the window that is now in front.
        QTimer.singleShot(200, lambda: session.submit(text))

    def dragged(x, y):
        looks.moved(x, y)
        if not bar.entry.text():
            focus.give_back()

    ui.voice.connect(voice_state)
    bar.moved.connect(dragged)
    ui.toggle.connect(hotkey)
    bar.mic_clicked.connect(toggle_mic)
    bar.submitted.connect(typed)
    bar.stopped.connect(lambda: session.stop("Stopped."))
    bar.answered.connect(session.answer)
    bar.sign_in.setText(account.BUTTON)
    bar.sign_in_clicked.connect(lambda: connect(bar))
    bar.quit_clicked.connect(app.quit)

    def escaped():
        session.stop("Stopped.")
        ui.escaped.emit()

    watcher = Watcher(hands, session.takeover, escaped,
                      lambda x, y: bar.covers(x, y) or window.covers(x, y) or guide.covers(x, y),
                      settings.hotkey, ui.toggle.emit)
    watcher.ignore_keys = lambda: bar.typing or window.typing or guide.typing
    hands.can_be_stopped = lambda: session.can_be_stopped(watcher.hears)
    threading.Thread(target=check_account, daemon=True).start()
    bar.show()
    opening, opened, started = f"Opening {NAME}…", 0.0, False

    def first_look():
        """Ready means that the text on the screen has been read, which takes some seconds after a start."""
        if not eye.read_up_to and time.monotonic() - opened < 30:
            return
        first.stop()
        if bar.message.text() != opening:
            return  # there is something more important on the bar by now
        bar.show_word("ready", f" (press {key_names(settings.hotkey)} to talk)")
        if sys.platform == "darwin":
            QTimer.singleShot(8000, getting_ready)

    def getting_ready():
        if not (getattr(eye._reader, "ready", True) or session.working):
            ui.status.emit("Ready. Reading the screen can be slower for the first minutes, while macOS prepares its text reader.")

    first = QTimer(interval=100, timeout=first_look)

    def begin():
        nonlocal opened, started
        started = True
        session.shut = False
        session.brain.start()
        eye.start()
        eye.on.set()
        bar.show_open()
        guide.set_open(True)
        unfinished = not permissions.microphone() or not (account.personal or account.signed_in())
        if not guide.isVisible() and (settings.guide == "try" or settings.guide != "done" and unfinished):
            guide.open(bar)
        bar.show_status(opening)
        opened = time.monotonic()
        first.start()
        session.timers = runner.selection.timers = session.timers or Timers(data_dir() / "timers.json", session.due)
        if settings.listen_at_start:
            voice.set_on(True)

    def end(gone):
        first.stop()
        session.shut_down()
        voice.set_on(False)
        eye.on.clear()
        guide.set_open(False)
        if gone == [KEYS]:
            bar.show_shut(f"{NAME} can't notice the keys that stop it, so it does nothing until it is opened again.", [reopen])
        else:
            bar.show_shut(f"{NAME} does nothing until your Mac allows it. The setup guide shows you how.", [steps])
            guide.open(bar)
        if started:  # its calls and its connection to Claude end too
            threading.Thread(target=session.brain.close, daemon=True).start()

    again = False

    def start_again():
        nonlocal again
        again, settings.guide = True, "try"
        settings.save()
        app.quit()

    def guided():
        """The guide was closed. Once the app works, it doesn't come back by itself."""
        if guard.open:
            settings.guide = "done"
            settings.save()
            focus.give_back()

    reopen, steps = f"Reopen {NAME}", "Show the steps"
    guide.set_claude(how_connected())
    guide.tired = settings.guide == "try"
    guide.start_again.connect(start_again)
    guide.finished.connect(guided)
    window.show_guide.connect(lambda: guide.open(bar))
    bar.page_clicked.connect(lambda name: start_again() if name == reopen else guide.open(bar))
    ui.said.connect(lambda text: "scroll" in text.lower() and guide.tried("scroll"))
    ui.escaped.connect(lambda: guide.tried("stop"))
    lacking = lambda **_: []  # noqa: E731
    if sys.platform == "darwin":
        from .mac_tree import missing_permissions

        def lacking(ask, screen):
            return missing_permissions(ask=False, screen=screen)  # the guide lets macOS ask, one step at a time
    session.shut = True
    guard = Guard(hands, watcher, lacking, begin, end)
    guard.check()
    looking = QTimer(interval=1000, timeout=guard.check)
    looking.start()

    code = app.exec()
    looking.stop()
    hands.halt()
    voice.set_on(False)
    watcher.close()
    eye.close()
    session.brain.close()
    if again:
        permissions.start_again()
    return code


if __name__ == "__main__":
    sys.exit(main())
