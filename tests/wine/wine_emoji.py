"""Under Wine: does an emoji arrive whole? Run: bash tests/wine/wine.sh 'Z:\\...\\tests\\wine\\wine_emoji.py'"""
import ctypes

from cky.check import Practice
from cky.eye import make_eye
from cky.hands import Hands
from cky.windows_apps import _Key

print("PASS" if ctypes.sizeof(_Key) == 40 else "FAIL", "size", ctypes.sizeof(_Key), flush=True)
eye, hands, window = make_eye(), Hands(), Practice()
eye.on.set()
eye.start()
field = eye.wait_for("Full name", 30, hands.stop)[0]
hands.click(field.x, field.y)
hands.type("a\U00020000b\U00020001")  # written in two halves too. Wine crashes when it draws an emoji after a letter
window.expect("text", "a\U00020000b\U00020001")
print("PASS typed", flush=True)
window.close()
eye.close()
import os
os._exit(0)
