"""Under Wine: the window side of the pointer. Wine cannot ask a control to act, so clicks must borrow the real pointer.
Run: bash tests/wine/wine.sh 'Z:\\...\\tests\\wine\\wine_pointer.py'"""
import queue
import subprocess
import sys
import threading
import time

from cky.hands import Hands
from cky.windows_tree import WindowsTree

practice = subprocess.Popen([sys.executable, "-m", "cky.practice"], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True)
events = queue.Queue()
threading.Thread(target=lambda: [events.put(line.strip()) for line in practice.stdout], daemon=True).start()


def expect(kind):
    while not (line := events.get(timeout=5)).startswith(kind):
        pass
    return line


other = None
try:
    expect("ready")
    time.sleep(1.5)
    hands, borrowed = Hands(own_pointer=True), []
    p = hands.pointer
    hands.on_borrow = lambda: borrowed.append(1)
    hands._jump(1500, 900)
    hands.begin()
    ours = p.window
    tree = WindowsTree()
    tree.target = p.app
    assert tree.title() == "Practice window", tree.title()
    x, y = p.middle()
    hands.scroll("down", 3, (x, y + 200))
    print("PASS  scrolls through a message,", expect("scrolled"), "borrowed", len(borrowed), flush=True)
    assert tuple(hands.mouse.position) == (1500, 900), hands.mouse.position
    from cky.windows_apps import bring_to_front, open_windows
    other = subprocess.Popen(["notepad.exe"])
    p.person_at = time.monotonic() + 5  # as if the person had just opened it
    time.sleep(2.5)
    note = next(w for _, program, w in open_windows() if program == "notepad")
    bring_to_front(note)
    assert p.front() == note and p.app() == ours and tree.title() == "Practice window"
    print("PASS  keeps to its window when the person opens another", flush=True)
    p.focus()
    assert p.front() == ours
    print("PASS  brings its window back before typing", flush=True)
    p.person_at = 0.0
    other.kill()
    other = subprocess.Popen(["winver.exe"])
    time.sleep(2.5)
    assert p.app() not in (ours, note) and "About" in tree.title(), tree.title()
    print("PASS  follows a window that opens by itself", flush=True)
finally:
    practice.kill()
    if other:
        other.kill()
