"""Under Wine: is a keyboard listener that Windows dropped noticed, and does nothing act meanwhile?"""
import ctypes
import sys
import time

from pynput._util.win32 import SystemHook
from pynput.keyboard import Key

from cky.hands import Hands, Stopped, Watcher
from cky.windows_apps import _trust, front_is_above_us

hands, stops = Hands(), []
watcher = Watcher(hands, lambda: None, lambda: stops.append(1))
watcher.start()
hands.can_be_stopped = watcher.hears
time.sleep(2)


def show(what, ok):
    print("PASS" if ok else "FAIL", what, flush=True)


def drop(listener):
    """What Windows does to a listener that once answered too slowly: it is gone, and nobody is told."""
    ctypes.windll.user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    assert ctypes.windll.user32.UnhookWindowsHookEx(SystemHook._HOOKS[listener.ident]._hook)
    watcher._heard = float("-inf")


show("the front window has no more rights than we have", not front_is_above_us())
show(f"our own rights can be read ({_trust(-1)})", _trust(-1))
began = time.perf_counter()
show("the keys are heard", watcher.hears())
print(f"     asking took {(time.perf_counter() - began) * 1000:.1f} ms")
drop(watcher._keys)
show("a dropped listener still looks alive", watcher._keys.is_alive())
show("but is noticed", not watcher._answers())
show("and replaced", watcher.hears())
watcher._pressed(Key.esc)
watcher._pressed(Key.esc)
show("double Esc still stops", stops == [1])
drop(watcher._keys)
watcher._listen_for = lambda hotkey: None  # now it cannot be replaced
watcher.start = lambda: None
try:
    hands.type("x")
    show("nothing is typed without it", False)
except Stopped:
    show("nothing is typed without it", True)
sys.exit()
