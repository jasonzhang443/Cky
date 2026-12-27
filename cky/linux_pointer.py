"""Cky's own pointer on Linux: only the picture. Every click, drag and scroll borrows the system pointer for a moment.

Linux is not a supported system and this is off unless settings.json has "own_pointer": true. It is there so that the
pointer Mac and Windows show can be seen, tested and filmed on a virtual desktop.
"""
from pynput import mouse
from Xlib import X, display
from Xlib.error import XError


class Pointer:
    deaf = {None}  # app() is always None, and no app takes scrolling from a picture

    def __init__(self):
        self.display = display.Display()
        self.root = self.display.screen().root
        self._active = self.display.intern_atom("_NET_ACTIVE_WINDOW")
        self._mouse = mouse.Controller()

    def begin(self):
        pass

    def app(self):
        return None

    front = app

    def focus(self):
        """Typing already goes to the front window."""

    def held(self) -> bool:
        return bool(self.root.query_pointer().mask & (X.Button1Mask | X.Button2Mask | X.Button3Mask))

    def middle(self) -> tuple[int, int]:
        """The middle of the front window, or where the system pointer is."""
        try:
            window = self.display.create_resource_object("window", self.root.get_full_property(self._active, X.AnyPropertyType).value[0])
            size, corner = window.get_geometry(), self.root.translate_coords(window, 0, 0)
            return corner.x + size.width // 2, corner.y + size.height // 2
        except (XError, AttributeError, IndexError):
            return tuple(self._mouse.position)

    def move(self, x, y) -> bool:
        return False

    def click(self, *_) -> bool:
        return False

    drag = scroll = click
