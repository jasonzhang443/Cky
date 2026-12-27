"""Under Wine: does the app notice a person's mouse and keys, and not its own? Started by tests/wine/wine_person.sh."""
import os
import sys
import time

from PySide6.QtWidgets import QApplication, QLineEdit

from cky.hands import Hands, Watcher

out = open(os.environ["PERSON_LOG"], "w", buffering=1)  # noqa: SIM115
app, box, hands, seen = QApplication([]), QLineEdit(), Hands(), []
box.setGeometry(100, 100, 900, 700)
box.show()


def rest(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


watcher = Watcher(hands, lambda: seen.append("takeover"), lambda: seen.append("stop"), on_hotkey=lambda: seen.append("hotkey"))
watcher.start()
rest(3)
hands.move(150, 300)  # Wine repeats each pointer position from Linux, first where it was resting, as if a person moved it
rest(0.2)
seen.clear()
for x in range(200, 600, 100):
    hands.move(x, 300)
    rest(0.05)
hands.click(500, 300)
hands.type("typed by the app")
hands.press("esc")
hands.press("esc")
rest(0.5)
print("own input seen as a person's:", seen or "none", file=out)
for step in ("mouse", "escape", "hotkey"):
    seen.clear()
    print("now", step, file=out)
    rest(2)
    print(step, "->", seen, file=out)
watcher.close()
sys.exit()
