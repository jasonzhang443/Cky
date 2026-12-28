"""The screen of a Mac without our own windows. macOS is asked to keep them out of pictures of the screen, but does not do
so in every version. So this names every window that belongs in the picture. The watcher checks it before it relies on it."""
import ctypes
import ctypes.util
import os

import numpy as np
import Quartz as Q

ON_SCREEN = 1                    # kCGWindowListOptionOnScreenOnly
OPTIONS = 1 << 0 | 1 << 1 | 1 << 4  # without shadows around it, opaque, and one pixel for each point


class Rect(ctypes.Structure):
    _fields_ = [(side, ctypes.c_double) for side in ("x", "y", "w", "h")]


core = ctypes.CDLL(ctypes.util.find_library("CoreGraphics"))
found = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
P, N = ctypes.c_void_p, ctypes.c_long
for lib, name, gives, takes in (
        (core, "CGWindowListCreate", P, (ctypes.c_uint32, ctypes.c_uint32)),
        (core, "CGWindowListCreateImageFromArray", P, (Rect, P, ctypes.c_uint32)),
        (core, "CGImageGetWidth", ctypes.c_size_t, (P,)), (core, "CGImageGetHeight", ctypes.c_size_t, (P,)),
        (core, "CGImageGetBytesPerRow", ctypes.c_size_t, (P,)), (core, "CGImageGetBitsPerPixel", ctypes.c_size_t, (P,)),
        (core, "CGImageGetDataProvider", P, (P,)), (core, "CGDataProviderCopyData", P, (P,)),
        (found, "CFArrayGetCount", N, (P,)), (found, "CFArrayGetValueAtIndex", P, (P, N)),
        (found, "CFArrayCreate", P, (P, ctypes.POINTER(P), N, P)),
        (found, "CFDataGetBytePtr", P, (P,)), (found, "CFDataGetLength", N, (P,)), (found, "CFRelease", None, (P,))):
    call = getattr(lib, name)
    call.restype, call.argtypes = gives, takes


class Others:
    """Takes pictures of all windows but ours."""

    def __init__(self):
        self._ours: dict[int, bool] = {}  # window number -> whether it is one of ours

    def _wanted(self) -> list[int]:
        listed = core.CGWindowListCreate(ON_SCREEN, 0)
        if not listed:
            return []
        try:
            ids = [found.CFArrayGetValueAtIndex(listed, i) or 0 for i in range(found.CFArrayGetCount(listed))]
        finally:
            found.CFRelease(listed)
        if any(i not in self._ours for i in ids):  # asking for the owners takes longer, so only when there is a new window
            me = os.getpid()
            self._ours = {int(w["kCGWindowNumber"]): int(w["kCGWindowOwnerPID"]) == me
                          for w in Q.CGWindowListCopyWindowInfo(ON_SCREEN, 0) or []}
        return [i for i in ids if self._ours.get(i) is False]

    def picture(self, area: dict) -> np.ndarray | None:
        """The same as an ordinary picture of this part of the screen: rows of blue, green, red and one unused byte."""
        ids = self._wanted()
        if not ids:
            return None
        names = found.CFArrayCreate(None, (P * len(ids))(*ids), len(ids), None)
        image = data = None
        try:
            image = core.CGWindowListCreateImageFromArray(Rect(area["left"], area["top"], area["width"], area["height"]), names, OPTIONS)
            if not image or core.CGImageGetBitsPerPixel(image) != 32:
                return None
            wide, high, row = core.CGImageGetWidth(image), core.CGImageGetHeight(image), core.CGImageGetBytesPerRow(image)
            data = core.CGDataProviderCopyData(core.CGImageGetDataProvider(image))
            if not data or found.CFDataGetLength(data) < row * high:
                return None
            raw = np.frombuffer((ctypes.c_ubyte * (row * high)).from_address(found.CFDataGetBytePtr(data)), np.uint8)
            return raw.reshape(high, row)[:, :wide * 4].reshape(high, wide, 4).copy()
        finally:
            for thing in (data, image, names):
                if thing:
                    found.CFRelease(thing)
