"""Mouse and keyboard output, plus the watcher that notices the person's own input."""
import sys
import threading
import time
from collections import deque

from pynput import keyboard, mouse

from . import motion

Key, Button = keyboard.Key, mouse.Button
BUTTONS = {"left": Button.left, "right": Button.right, "middle": Button.middle}
_NAMES = {
    "enter": "enter", "return": "enter", "esc": "esc", "escape": "esc", "tab": "tab",
    "space": "space", "backspace": "backspace", "delete": "delete", "del": "delete",
    "up": "up", "down": "down", "left": "left", "right": "right", "home": "home",
    "end": "end", "pageup": "page_up", "page_up": "page_up", "pagedown": "page_down",
    "page_down": "page_down", "insert": "insert", "ctrl": "ctrl", "control": "ctrl",
    "alt": "alt", "shift": "shift", "win": "cmd", "windows": "cmd", "super": "cmd",
    "cmd": "cmd", "command": "cmd", "option": "alt", "opt": "alt", "volumeup": "media_volume_up", "volumedown": "media_volume_down",
    "mute": "media_volume_mute", "playpause": "media_play_pause",
    "nexttrack": "media_next", "previoustrack": "media_previous",
    "printscreen": "print_screen", "capslock": "caps_lock",
    **{f"f{n}": f"f{n}" for n in range(1, 13)},
}
# A Mac has no Insert or Print Screen key, so keep only the keys this computer has.
KEYS = {spoken: getattr(Key, name) for spoken, name in _NAMES.items() if hasattr(Key, name)}


# On their own these type nothing, and the hotkey starts with them.
ALONE = {getattr(Key, n) for n in ("ctrl", "ctrl_l", "ctrl_r", "alt", "alt_l", "alt_r", "alt_gr", "shift", "shift_l",
                                   "shift_r", "cmd", "cmd_l", "cmd_r") if hasattr(Key, n)}


class Stopped(Exception):
    """The person stopped the work or took over."""


def parse_combo(text: str) -> list:
    text = text.strip().lower()
    names = ["+"] if text == "+" else text.replace("++", "+plus").split("+")
    combo = []
    for name in (n.strip() for n in names):
        if name == "plus":
            name = "+"
        if name in KEYS:
            combo.append(KEYS[name])
        elif len(name) == 1:
            combo.append(keyboard.KeyCode.from_char(name))
        else:
            raise ValueError(f"unknown key {name!r}")
    return combo


def FLAGS_OF(key) -> int:
    """The Mac event flag of a key that is held down during a click."""
    from .mac_input import FLAGS
    return FLAGS.get(key, 0)


class Hands:
    """With own_pointer, acts through a pointer of its own and leaves the person's alone where it can."""
    CATCH_UP_S = 0.08  # some Windows apps take an emoji at once, and so before the letters that were typed just ahead of it
    FONT_S = 0.4  # and the first emoji holds an app up, while it gets the font for it

    def __init__(self, own_pointer: bool = False):
        if sys.platform == "darwin":
            from .mac_input import Keyboard, Mouse
            self.keys = Keyboard()
            self.mouse = Mouse(self.keys)
        else:
            self.mouse, self.keys = mouse.Controller(), keyboard.Controller()
        self.pointer = None
        if own_pointer and sys.platform == "darwin":
            from .mac_pointer import Pointer
            self.pointer = Pointer()
        elif own_pointer and sys.platform == "win32":
            from .windows_pointer import Pointer
            self.pointer = Pointer()
        elif own_pointer:
            from .linux_pointer import Pointer
            self.pointer = Pointer()
        self.at = None                       # where our own pointer is
        self.on_glide = lambda points: None  # draws it along these points, 120 a second
        self.on_tap = lambda: None           # shows a click
        self.on_borrow = lambda: None        # the person's pointer is about to be used for a moment
        self.can_be_stopped = lambda: True   # whether the stop keys work now. If not, it also tells the person
        self.scrolled = lambda moment, x, y, sideways: True  # whether what is around x, y moved after a time.perf_counter() moment
        self._deaf = set(getattr(self.pointer, "deaf", ()))  # apps that took no scrolling from our own pointer
        self.shut = False                    # true while nothing may be done at all (guard.py)
        self.stoppable = lambda: True        # whether the ways to stop us work
        self.stop = threading.Event()
        self.stops = 0  # how often work was stopped, so work asked for before a stop can never run after it
        self.recent = deque(maxlen=64)   # where we moved the pointer, and when
        self.last_key = 0.0
        self._held_keys, self._held_buttons = [], []
        self._lock = threading.Lock()

    def check(self):
        """Before every act: nothing may go on after a stop, or while the stop keys do not work."""
        if self.shut or self.stop.is_set() or not self.can_be_stopped():
            raise Stopped

    def glide(self, x: int, y: int) -> list:
        """Shows our own pointer going there as a hand would, and waits until it has all but arrived."""
        self.check()
        points = motion.path(self.at or tuple(self.mouse.position), (x, y))
        self.at = (x, y)
        self.on_glide(points)
        # The end of the way is slow and within a few pixels, so the act can start a little before it.
        if self.stop.wait(max(0.0, len(points) / 120 - 0.05)):
            raise Stopped
        return points

    def _borrow(self, act):
        """For the few things that only answer to the real pointer: use it, and put it back at once."""
        end = time.monotonic() + 5
        while self.pointer.held():  # never click in the middle of the person's own drag
            if time.monotonic() > end:
                raise ValueError("the user is holding a mouse button, so their pointer could not be borrowed")
            self.wait(0.03)
        self.on_borrow()
        x, y = self.mouse.position
        try:
            act()
            time.sleep(0.03)
        finally:
            # Put it back where the hand would have taken it meanwhile.
            now, there = self.mouse.position, self.recent[-1][1:] if self.recent else (x, y)
            by = [a - b for a, b in zip(now, there)]
            if max(map(abs, by)) < 200:
                x, y = x + by[0], y + by[1]
            self.recent.append((time.monotonic(), x, y))
            self.mouse.position = (x, y)
            # The system carries that out a moment later. Until then, others would read the borrowed place.
            end = time.monotonic() + 0.1
            while max(abs(a - b) for a, b in zip((x, y), there)) > 2 and time.monotonic() < end:
                if max(abs(a - b) for a, b in zip(self.mouse.position, there)) > 2:
                    break
                time.sleep(0.002)

    def move(self, x: int, y: int):
        if self.pointer:
            self.glide(x, y)
            self.pointer.move(x, y)
            return
        self._jump(x, y)

    def _jump(self, x: int, y: int):
        self.check()
        self.recent.append((time.monotonic(), x, y))
        self.mouse.position = (x, y)

    def _press(self, key):
        self.check()
        self.last_key = time.monotonic()
        with self._lock:
            self._held_keys.append(key)
        self.keys.press(key)

    def _release(self, key):
        self.last_key = time.monotonic()
        self.keys.release(key)
        with self._lock:
            if key in self._held_keys:
                self._held_keys.remove(key)

    def press(self, combo: str, times: int = 1):
        keys = parse_combo(combo)
        if self.pointer:
            self.pointer.focus()
        for _ in range(times):
            try:
                for k in keys:
                    self._press(k)
            finally:
                for k in reversed(keys):
                    self._release(k)

    def type(self, text: str):
        if self.pointer:
            self.pointer.focus()
        wide, first = False, float("-inf")  # first: when the first emoji of this text went out
        for n, ch in enumerate(text.replace("\r\n", "\n")):
            if n % 20 == 0 and n >= 100:
                time.sleep(0.01)  # or a whole page would be out before anyone could say stop
            self.check()
            after, wide = wide, sys.platform == "win32" and ord(ch) > 0xffff
            if wide and not after and (early := max(self.last_key + self.CATCH_UP_S, first + self.FONT_S) - time.monotonic()) > 0:
                self.wait(early)
            self.last_key = time.monotonic()
            if ch in "\n\t":
                key = Key.enter if ch == "\n" else Key.tab
                self.keys.press(key)
                self.keys.release(key)
            elif wide:
                from .windows_apps import type_wide
                type_wide(ch)
                first = first if first > 0 else self.last_key
            else:
                self.keys.type(ch)

    def click(self, x, y, button="left", count=1, hold="", real=False, control=False, here=False):
        """here: exactly where the person's own pointer is. Then it is a real click, which also moves the cursor in a text."""
        if self.pointer:
            self.glide(x, y)
            self.on_tap()
            if here:  # a held key keeps it from pressing the control itself, but it still finds the window to work in
                self.pointer.click(x, y, button, count, hold or "here", False)
            if real or here or not self.pointer.click(x, y, button, count, hold, control):
                self._borrow(lambda: self._click(x, y, button, count, hold))
            return
        self._click(x, y, button, count, hold)

    def _click(self, x, y, button, count, hold):
        self._jump(x, y)
        mods = parse_combo(hold) if hold else []
        try:
            for m in mods:
                self._press(m)
            time.sleep(0.015)  # let the app see the hover first
            self.check()
            self.recent.append((time.monotonic(), x, y))
            self.mouse.click(BUTTONS[button], count)
        finally:
            for m in reversed(mods):
                self._release(m)

    def drag(self, x0, y0, x1, y1, real=False):
        if self.pointer:
            self.glide(x0, y0)
            points = motion.path((x0, y0), (x1, y1))
            if not self.pointer.drag(x0, y0):
                self.at = (x1, y1)
                self.on_glide(points)
                self._borrow(lambda: self._drag(x0, y0, x1, y1))
            self.check()
            return
        self._drag(x0, y0, x1, y1)

    def _drag(self, x0, y0, x1, y1):
        self._jump(x0, y0)
        self.check()
        with self._lock:
            self._held_buttons.append(Button.left)
        self.mouse.press(Button.left)
        try:
            for i in range(1, 13):
                self._jump(round(x0 + (x1 - x0) * i / 12), round(y0 + (y1 - y0) * i / 12))
                time.sleep(0.012)
        finally:
            self._release_buttons()

    def scroll(self, direction: str, amount: int, at=None):
        dx, dy = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}[direction]
        if self.pointer:
            place = at or self.pointer.middle()
            if place:
                self.glide(*place)
                app = self.pointer.app()
                if app not in self._deaf:
                    began = time.perf_counter()
                    for _ in range(amount):
                        self.check()
                        if not self.pointer.scroll(*place, dx, dy):
                            break
                        time.sleep(0.008)
                    end = time.perf_counter() + 0.35
                    while time.perf_counter() < end:
                        if self.scrolled(began, *place, bool(dx)):
                            return
                        self.wait(0.01)
                    # Nothing moved: this may be the end of the page, or an app that needs the real pointer.
                began = time.perf_counter()
                self._borrow(lambda: self._scroll(dx, dy, amount, place))
                if self.stop.wait(0.15):
                    raise Stopped
                if app not in self._deaf and self.scrolled(began, *place, bool(dx)):
                    self._deaf.add(app)
                return
        self._scroll(dx, dy, amount, at)

    def _scroll(self, dx, dy, amount, at):
        if at:
            self._jump(*at)
        for _ in range(amount):
            self.check()
            self.mouse.scroll(dx, dy)
            time.sleep(0.008)

    def wait(self, seconds: float):
        if self.stop.wait(seconds):
            raise Stopped

    def _release_buttons(self):
        with self._lock:
            held, self._held_buttons = self._held_buttons, []
        for b in held:
            self.mouse.release(b)

    def halt(self):
        """Stop now and let go of anything still held down."""
        self.stops += 1
        self.stop.set()
        with self._lock:
            held, self._held_keys = self._held_keys, []
        for k in held:
            self.keys.release(k)
        self._release_buttons()

    def ready(self):
        self.stop.clear()

    def begin(self):
        """New work is about to start, in the app that is in front now."""
        if self.pointer:
            self.pointer.begin()


class Watcher:
    """Tells our own input apart from the person's, and reports the latter."""

    MOVE_PX, WINDOW_S, DOUBLE_ESC_S = 25, 0.3, 0.6
    PROOF_S = 1.0  # how long a key that arrived shows that the next one will too
    _hotkey, _down = frozenset(), frozenset()
    _arrived = threading.Event()

    def __init__(self, hands: Hands, on_takeover, on_double_escape, ignore_click=lambda x, y: False,
                 hotkey="<ctrl>+<alt>+<space>", on_hotkey=lambda: None):
        self.hands, self.on_takeover, self.on_double_escape = hands, on_takeover, on_double_escape
        self.ignore_click, self._on_hotkey = ignore_click, on_hotkey
        self._pos, self._travel, self._esc = None, deque(), 0.0
        self.ignore_keys = lambda: False  # true while the person types in our own bar
        self._heard, self._arrived, self._testing = float("-inf"), threading.Event(), threading.Lock()
        if sys.platform == "darwin":
            from .mac_input import Listener
            self._listeners = [Listener(self._moved, self._clicked, self._pressed, hotkey, on_hotkey)]
        else:
            self._listen_for(hotkey)

    def _listen_for(self, hotkey: str):
        self._keys_text, self._hotkey, self._down = hotkey, set(keyboard.HotKey.parse(hotkey)), set()
        self._keys = keyboard.Listener(on_press=self._pressed, on_release=self._released)
        self._listeners = [
            mouse.Listener(on_move=self._moved, on_click=self._clicked),
            self._keys,
            keyboard.GlobalHotKeys({hotkey: self._on_hotkey}),
        ]

    def start(self):
        for listener in self._listeners:
            listener.start()
        if sys.platform != "darwin":
            for listener in self._listeners:
                listener.wait()

    def works(self) -> bool:
        """Whether it really listens, so that the person's keys can stop us."""
        if sys.platform == "darwin":
            return self._listeners[0].works()
        # Also asked every second by the window's own thread, so it only looks. hears() really tries, before every act.
        if not self._testing.acquire(blocking=False):
            return True  # hears() is at it now, and says so if it fails
        try:
            if not self._alive():
                self._listen_afresh()
            return self._alive()
        finally:
            self._testing.release()

    def _alive(self) -> bool:
        return all(listener.is_alive() and listener.running for listener in self._listeners)

    def _listen_afresh(self):
        old = self._listeners
        self._listen_for(self._keys_text)
        self.start()
        for listener in old:
            listener.stop()

    def hears(self) -> bool:
        """Whether the person's keys reach us now. Windows can drop a listener without a word, so this tries it."""
        if sys.platform == "darwin":
            return self.works()
        with self._testing:
            if sys.platform == "win32":
                from .windows_apps import front_is_above_us
                if front_is_above_us():
                    return False  # Windows keeps the keys typed there from us
            if self._answers():
                return True
            self._listen_afresh()
            return self._answers()

    def _answers(self) -> bool:
        if not self._alive():
            return False
        if sys.platform != "win32" or time.monotonic() - self._heard < self.PROOF_S:
            return True
        from .windows_apps import press_nothing
        for _ in range(2):  # a listener that has only just started can miss the first
            self._arrived.clear()
            press_nothing()
            if self._arrived.wait(0.5):
                return True
        return False

    def _proof(self):
        self._heard = time.monotonic()
        self._arrived.set()

    def set_hotkey(self, hotkey: str):
        """Other keys from now on."""
        if sys.platform == "darwin":
            self._listeners[0].set_hotkey(hotkey)
            return
        old, new = self._listeners[-1], keyboard.GlobalHotKeys({hotkey: self._on_hotkey})
        if old.running:
            new.start()  # before the old ones go, so that some keys always stop it
            old.stop()
        self._listeners[-1], self._keys_text = new, hotkey
        self._hotkey, self._down = set(keyboard.HotKey.parse(hotkey)), set()

    def close(self):
        for listener in self._listeners:
            listener.stop()

    def _ours(self, x, y, injected) -> bool:
        now = time.monotonic()
        return injected or any(
            now - t < 0.5 and abs(x - a) <= 3 and abs(y - b) <= 3 for t, a, b in list(self.hands.recent)
        )

    def _moved(self, x, y, injected=False):
        last, self._pos = self._pos, (x, y)
        if self.hands.pointer:
            return  # the person's pointer is theirs to move
        if self._ours(x, y, injected) or last is None:
            return
        now = time.monotonic()
        self._travel.append((now, abs(x - last[0]) + abs(y - last[1])))
        while self._travel and now - self._travel[0][0] > self.WINDOW_S:
            self._travel.popleft()
        if sum(d for _, d in self._travel) >= self.MOVE_PX:
            self._travel.clear()
            self.on_takeover()

    def _clicked(self, x, y, button, pressed, injected=False):
        if pressed and self.hands.pointer:
            if not injected and not self.ignore_click(x, y):
                self.hands.pointer.person_at = time.monotonic()
        elif pressed and not self._ours(x, y, injected) and not self.ignore_click(x, y):
            self.on_takeover()

    def _pressed(self, key, injected=False):
        self._proof()
        # Windows and macOS mark synthetic keys. Elsewhere, go by how recently we typed.
        if injected or (sys.platform not in ("win32", "darwin") and time.monotonic() - self.hands.last_key < 0.3):
            return
        if self._hotkey:
            self._down.add(self._keys.canonical(key))
            if self._down >= self._hotkey:
                return  # calls us, so it is not typing
        if key == Key.esc:
            now = time.monotonic()
            if now - self._esc < self.DOUBLE_ESC_S:
                self._esc = 0.0
                self.on_double_escape()
            else:
                self._esc = now
        elif self.hands.pointer and key not in ALONE and not self.ignore_keys():
            # There is only one keyboard focus, so while the person types, we must not.
            self.hands.pointer.person_at = time.monotonic()
            self.on_takeover()

    def _released(self, key, injected=False):
        self._proof()
        if not injected:
            self._down.discard(self._keys.canonical(key))
