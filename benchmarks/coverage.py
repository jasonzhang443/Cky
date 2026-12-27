"""How much on-screen text the watcher reads, by style. Run: python benchmarks/coverage.py [folder for pictures]"""
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parents[1] / "tests")]
from conftest import font_file
from cky.eye import Reader, norm, text_lines

WORDS = ("File Edit View Insert", "Reply", "Send message", "Search settings", "Your order ships Monday", "Sign out",
         "Total 1,284.50", "Meeting notes", "Add to cart", "Don't allow", "Privacy and security", "12:45 PM")
STYLES = {  # background, text colour, size
    "black on white": ("#ffffff", "#111111", 14), "grey on white": ("#ffffff", "#8a8a8a", 14),
    "faint grey on white": ("#ffffff", "#b4b4b4", 14), "light on dark": ("#1e1e1e", "#e6e6e6", 14),
    "dim on dark": ("#1e1e1e", "#808080", 14), "very dim on dark": ("#202020", "#606060", 14),
    "white on blue": ("#2f6fed", "#ffffff", 14), "blue link": ("#ffffff", "#0b57d0", 14),
    "red on dark": ("#1e1e1e", "#c0392b", 14), "blue on dark": ("#121212", "#3b5bdb", 14),
    "small 11 px": ("#ffffff", "#222222", 11), "small 11 px dark": ("#1e1e1e", "#cccccc", 11),
    "large 32 px": ("#ffffff", "#222222", 32), "heading 56 px": ("#ffffff", "#222222", 56),
}


def page(style):
    back, ink, size = STYLES[style]
    img = Image.new("RGB", (1280, 1100), back)
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(font_file(), size)
    for i, w in enumerate(WORDS):
        d.text((40 + (i % 2) * 640, 30 + i // 2 * (size * 2 + 14)), w, fill=ink, font=font)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def main():
    reader, total = Reader(), 0
    for style in STYLES:
        bgr = page(style)
        started = time.perf_counter()
        boxes = text_lines(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY))
        took = (time.perf_counter() - started) * 1000
        crops = [np.ascontiguousarray(bgr[max(0, y - 2):y + h + 2, max(0, x - 1):x + w + 1]) for x, y, w, h in boxes]
        got = " ".join(norm(t) for t in (reader.read(crops) if crops else [])).replace(" ", "")
        missed = [w for w in WORDS if norm(w).replace(" ", "") not in got]
        total += len(WORDS) - len(missed)
        print(f"{style:20} {len(WORDS) - len(missed):2}/{len(WORDS)}  {took:4.0f} ms  missed: {', '.join(missed)}")
    print(f"read {total} of {len(WORDS) * len(STYLES)}")


if __name__ == "__main__":
    main()
