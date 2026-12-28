"""Draws docs/media/pointers.png with the app's own drawing code. Run: python demo/pointers.py OUT.png"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parents[1]))
from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cky import pointer_art  # noqa: E402
from cky.look import Look, skin  # noqa: E402

ROWS = [
    [("the standard dot", {}), ("arrow", {"pointer_shape": "arrow"}), ("ring", {"pointer_shape": "ring"}),
     ("diamond", {"pointer_shape": "diamond"}), ("star", {"pointer_shape": "star"}), ("heart", {"pointer_shape": "heart"})],
    [("striped triangle", {"pointer_shape": "triangle", "pointer_texture": "stripes"}),
     ("blue drop", {"pointer_shape": "drop", "pointer": "#3b82f6"}),
     ("feathered arrow", {"pointer_shape": "arrow", "pointer_texture": "feather"}),
     ("checked circle", {"pointer_texture": "checks"}), ("sparkly heart", {"pointer_shape": "heart", "pointer_texture": "sparkle",
                                                                      "pointer": "#ec6cb0"}),
     ("wavy green star", {"pointer_shape": "star", "pointer_texture": "waves", "pointer": "#30a46c"})],
]
CELL, TALL, SCALE = 200, 190, 2.4


def main(out: str):
    app = QApplication(sys.argv)  # noqa: F841
    sheet = QPixmap(CELL * len(ROWS[0]), TALL * len(ROWS))
    sheet.fill(Qt.GlobalColor.transparent)  # for light and dark pages
    p = QPainter(sheet)
    p.setFont(QFont("Inter", 12))
    p.setPen(QColor("#8b86a0"))
    for r, row in enumerate(ROWS):
        for c, (name, look) in enumerate(row):
            s = skin(Look(**look), False)
            art = pointer_art.picture(s.pointer, s.pointer_glow, SCALE, 1, s.pointer_shape, s.pointer_texture,
                                      s.pointer_relief, s.pointer_edge)
            corner = (pointer_art.TIP + pointer_art.middle(s.pointer_shape)) * SCALE
            p.drawPixmap(round(CELL * (c + .5) - corner), round(TALL * r + 80 - corner), art)
            p.drawText(QRectF(CELL * c, TALL * r + 144, CELL, 30), Qt.AlignmentFlag.AlignCenter, name)
    p.end()
    sheet.save(out)


if __name__ == "__main__":
    main(sys.argv[1])
