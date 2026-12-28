"""macOS pointer, keyboard and input watching, written on Quartz events.

pynput looks up the keyboard layout from background threads, which recent macOS versions do not
allow, so on a Mac this file replaces it. Every event we send carries MARK, so the watcher can tell
our input from the person's with certainty.
"""
import threading

import Quartz as Q
from pynput.keyboard import Key
from pynput.mouse import Button

MARK = 0x55504454
CODES = {
    Key.enter: 36, Key.tab: 48, Key.space: 49, Key.backspace: 51, Key.esc: 53, Key.delete: 117,
    Key.left: 123, Key.right: 124, Key.down: 125, Key.up: 126, Key.home: 115, Key.end: 119,
    Key.page_up: 116, Key.page_down: 121, Key.cmd: 55, Key.shift: 56, Key.alt: 58, Key.ctrl: 59,
    Key.caps_lock: 57, Key.f1: 122, Key.f2: 120, Key.f3: 99, Key.f4: 118, Key.f5: 96, Key.f6: 97,
    Key.f7: 98, Key.f8: 100, Key.f9: 101, Key.f10: 109, Key.f11: 103, Key.f12: 111,
}
LETTERS = dict(zip("asdfhgzxcv", range(10))) | {
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21,
    "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32,
    "[": 33, "i": 34, "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44,
    "n": 45, "m": 46, ".": 47, "`": 50, "+": 24}
FLAGS = {Key.cmd: Q.kCGEventFlagMaskCommand, Key.shift: Q.kCGEventFlagMaskShift,
         Key.alt: Q.kCGEventFlagMaskAlternate, Key.ctrl: Q.kCGEventFlagMaskControl}
MEDIA = {Key.media_volume_up: 0, Key.media_volume_down: 1, Key.media_volume_mute: 7,
         Key.media_play_pause: 16, Key.media_next: 17, Key.media_previous: 18}


def _send(event):
    Q.CGEventSetIntegerValueField(event, Q.kCGEventSourceUserData, MARK)
    Q.CGEventPost(Q.kCGHIDEventTap, event)


class Keyboard:
    def __init__(self):
        self.flags = 0

    def _media(self, code, down):
        from AppKit import NSEvent, NSEventTypeSystemDefined
        state = 0xA if down else 0xB
        event = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            NSEventTypeSystemDefined, (0, 0), state << 8, 0, 0, None, 8, (code << 16) | (state << 8), -1)
        _send(event.CGEvent())

    def _key(self, key, down):
        if key in MEDIA:
            return self._media(MEDIA[key], down)
        if key in FLAGS:
            self.flags = self.flags | FLAGS[key] if down else self.flags & ~FLAGS[key]
        char = getattr(key, "char", None)
        code = CODES.get(key) if char is None else LETTERS.get(char)
        if code is None:
            if char is None:
                raise ValueError(f"{key} has no key on a Mac")
            return self._unicode(char, down)
        event = Q.CGEventCreateKeyboardEvent(None, code, down)
        Q.CGEventSetFlags(event, self.flags)
        _send(event)

    def _unicode(self, char, down):
        event = Q.CGEventCreateKeyboardEvent(None, 0, down)
        Q.CGEventSetFlags(event, 0)
        Q.CGEventKeyboardSetUnicodeString(event, len(char.encode("utf-16-le")) // 2, char)
        _send(event)

    def press(self, key):
        self._key(key, True)

    def release(self, key):
        self._key(key, False)

    def type(self, char):
        self._unicode(char, True)
        self._unicode(char, False)


class Mouse:
    TYPES = {Button.left: (Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp, Q.kCGMouseButtonLeft),
             Button.right: (Q.kCGEventRightMouseDown, Q.kCGEventRightMouseUp, Q.kCGMouseButtonRight),
             Button.middle: (Q.kCGEventOtherMouseDown, Q.kCGEventOtherMouseUp, Q.kCGMouseButtonCenter)}

    def __init__(self, keyboard):
        self.keyboard, self.held, self.aim = keyboard, None, None

    @property
    def position(self):
        at = Q.CGEventGetLocation(Q.CGEventCreate(None))
        return at.x, at.y

    @position.setter
    def position(self, at):
        self.aim = at
        kind = Q.kCGEventLeftMouseDragged if self.held else Q.kCGEventMouseMoved
        _send(Q.CGEventCreateMouseEvent(None, kind, at, Q.kCGMouseButtonLeft))

    def _button(self, button, down, count=1):
        press, release, number = self.TYPES[button]
        # At the place it was sent to, even if the person's hand has moved it a little since.
        event = Q.CGEventCreateMouseEvent(None, press if down else release, self.aim or self.position, number)
        Q.CGEventSetIntegerValueField(event, Q.kCGMouseEventClickState, count)
        Q.CGEventSetFlags(event, self.keyboard.flags)
        _send(event)

    def press(self, button):
        self.held = button
        self._button(button, True)

    def release(self, button):
        self.held = None
        self._button(button, False)

    def click(self, button, count=1):
        for n in range(1, count + 1):
            self._button(button, True, n)
            self._button(button, False, n)

    def scroll(self, dx, dy):
        _send(Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitLine, 2, int(dy) * 3, int(-dx) * 3))


class Listener:
    """One event tap for pointer, clicks and keys. Listen-only: it never blocks the person's input."""

    def __init__(self, on_move, on_click, on_press, hotkey, on_hotkey):
        self.on_move, self.on_click, self.on_press, self.on_hotkey = on_move, on_click, on_press, on_hotkey
        self.set_hotkey(hotkey)
        self.ok = None
        self._started = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def set_hotkey(self, hotkey: str):
        names = [n.strip("<>") for n in hotkey.split("+")]
        tokens = [getattr(Key, n, None) for n in names]
        self.hot_flags = sum(FLAGS[t] for t in tokens if t in FLAGS)
        last = tokens[-1]
        self.hot_code = CODES[last] if last else LETTERS[names[-1]]

    def start(self) -> bool:
        self._thread.start()
        self._started.wait(3)
        return bool(self.ok)

    def works(self) -> bool:
        if not self.ok or not self._thread.is_alive():
            return False
        if not Q.CGEventTapIsEnabled(self.tap):  # macOS pauses one that was slow, and then this is enough
            Q.CGEventTapEnable(self.tap, True)
        return bool(Q.CGEventTapIsEnabled(self.tap))

    def _run(self):
        moves = (Q.kCGEventMouseMoved, Q.kCGEventLeftMouseDragged, Q.kCGEventRightMouseDragged)
        downs = {Q.kCGEventLeftMouseDown: Button.left, Q.kCGEventRightMouseDown: Button.right}
        mask = sum(1 << k for k in (*moves, *downs, Q.kCGEventKeyDown))
        every_flag = sum(FLAGS.values())

        def handle(_proxy, kind, event, _info):
            if kind in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
                Q.CGEventTapEnable(self.tap, True)
                return event
            ours = Q.CGEventGetIntegerValueField(event, Q.kCGEventSourceUserData) == MARK
            if kind == Q.kCGEventKeyDown:
                code = Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode)
                if not ours and code == self.hot_code and Q.CGEventGetFlags(event) & every_flag == self.hot_flags:
                    self.on_hotkey()
                else:
                    self.on_press(Key.esc if code == CODES[Key.esc] else None, ours)
            else:
                at = Q.CGEventGetLocation(event)
                if kind in downs:
                    self.on_click(at.x, at.y, downs[kind], True, ours)
                else:
                    self.on_move(at.x, at.y, ours)
            return event

        self.tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap,
                                      Q.kCGEventTapOptionListenOnly, mask, handle, None)
        self.ok = self.tap is not None
        self._started.set()
        if self.ok:
            self.loop = Q.CFRunLoopGetCurrent()
            Q.CFRunLoopAddSource(self.loop, Q.CFMachPortCreateRunLoopSource(None, self.tap, 0), Q.kCFRunLoopCommonModes)
            Q.CGEventTapEnable(self.tap, True)
            Q.CFRunLoopRun()

    def stop(self):
        if self.ok:
            Q.CFRunLoopStop(self.loop)
