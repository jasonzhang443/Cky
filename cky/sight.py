"""Lets Claude see what words can't describe: photos, charts, drawings, video and things that move.

Claude can't take in video, so this gives it what comes closest: fresh frames from the live view with their times, sent
when a picture on screen is new or has changed, and short runs of frames when something moves. The text description still
does the rest, because it is faster.

Frames go out only while a request is being worked on. They are cut to the part that matters, never saved, and leave
out our own bar and places for passwords and card numbers. show() is called with every area that Claude gets.
"""
import base64
import threading
import time
from collections import deque

import cv2
import numpy as np

from .eye import HIDDEN, SECRET, TILE, norm

KEEP_S = 3.0      # how far back a run of frames can go
SMALL_S = 20.0    # the same for the small ones that only serve to notice a change
EVERY_S = 0.12    # between the frames that are kept
SHARP, SMALL, RUN = 1540, 980, 560  # the longest side when asked for, when sent along, and in a run of frames


def secret_boxes(items) -> list[tuple[int, int, int, int]]:
    """Where a password or the like may be, as left, top, right, bottom. Beside and below a label, or the field itself."""
    out = []
    for i in items:
        if HIDDEN in i.text:
            out.append((i.x - i.w // 2 - 6, i.y - i.h // 2 - 6, i.x + i.w // 2 + 6, i.y + i.h // 2 + 6))
        if len(i.text) > 80 or not SECRET.search(norm(i.text)):
            continue
        left, top, right, bottom = i.x - i.w // 2, i.y - i.h // 2, i.x + i.w // 2, i.y + i.h // 2
        out.append((left - 6, top - 6, right + 6, bottom + 6) if i.kind == "field" and i.w > 60 else
                   (left - 16, top - 8, max(right, left) + 440, bottom + 70))
    return out


def _without_lines(marks: np.ndarray) -> np.ndarray:
    """Takes out what is long, straight and thin: window borders, title bars, dividers and scroll bars."""
    def keep(shape):
        return cv2.morphologyEx(marks, cv2.MORPH_OPEN, np.ones(shape, np.uint8))
    return marks & ~((keep((1, 14)) | keep((14, 1))) & ~keep((4, 4)))


def picture_tiles(bgr: np.ndarray, items, area: dict, moving=None) -> np.ndarray:
    """Marks the tiles that hold something to look at, rather than text, controls and plain background."""
    rows, cols = -(-bgr.shape[0] // TILE), -(-bgr.shape[1] // TILE)
    half = np.ascontiguousarray(bgr[::2, ::2])
    small = cv2.copyMakeBorder(half, 0, rows * 8 - half.shape[0], 0, cols * 8 - half.shape[1], cv2.BORDER_REPLICATE)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
    size = (cols, rows)
    mean = cv2.resize(gray, size, interpolation=cv2.INTER_AREA)
    spread = np.sqrt(np.maximum(cv2.resize(gray * gray, size, interpolation=cv2.INTER_AREA) - mean * mean, 0))
    colored = cv2.resize(((small.max(2).astype(np.int16) - small.min(2)) > 60).astype(np.float32), size,
                         interpolation=cv2.INTER_AREA) > 0.04
    words = np.zeros((rows, cols), np.uint8)
    for i in items:
        if i.h > 80:
            continue  # a document or a list is not words, and may hold pictures
        x, y = i.x - area["left"], i.y - area["top"]
        words[max(0, (y - i.h // 2 - 3) // TILE):max(0, (y + i.h // 2 + 3) // TILE + 1),
              max(0, (x - i.w // 2 - 3) // TILE):max(0, (x + i.w // 2 + 3) // TILE + 1)] = 1
    marks = _without_lines(((spread > 5) | colored).astype(np.uint8) & (1 - words))
    if moving is not None and moving.shape == marks.shape:
        marks |= moving.astype(np.uint8)
    joined = cv2.morphologyEx(cv2.copyMakeBorder(marks, 3, 3, 3, 3, cv2.BORDER_CONSTANT), cv2.MORPH_CLOSE,
                              np.ones((5, 5), np.uint8))[3:-3, 3:-3]
    count, parts, stats, _ = cv2.connectedComponentsWithStats(joined)
    out = np.zeros((rows, cols), bool)
    lively = (spread > 5) & (words == 0) | (moving if moving is not None and moving.shape == marks.shape else False)
    for n in range(1, count):
        x, y, w, h, _ = stats[n]
        here = parts == n
        if w >= 4 and h >= 4 and (marks[here] > 0).sum() >= 10 and (lively & here).sum() >= 4:
            out[y:y + h, x:x + w] = True
    return out


def areas_of(tiles: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Boxes around the marked tiles, in pixels, the largest first."""
    _, _, stats, _ = cv2.connectedComponentsWithStats(tiles.astype(np.uint8))
    boxes = sorted((tuple(int(v) for v in s[:4]) for s in stats[1:]), key=lambda b: -b[2] * b[3])
    return [(x * TILE, y * TILE, (x + w) * TILE, (y + h) * TILE) for x, y, w, h in boxes]


def _steps(tiny: list) -> np.ndarray:
    return np.stack([np.abs(b - a).max(2) for a, b in zip(tiny, tiny[1:])])


def _likeness(a: np.ndarray, b: np.ndarray) -> float:
    """How much two small frames show the same, 1 at most, wherever the camera has moved in between."""
    up, side = (min(8, n // 4) for n in a.shape[:2])
    middle = a[up:a.shape[0] - up, side:a.shape[1] - side].astype(np.float32)
    if middle.std((0, 1)).max() < 4:  # one plain color
        return 1.0 if np.abs(middle.mean((0, 1)) - b.mean((0, 1))).max() < 14 else 0.0
    return float(cv2.matchTemplate(b.astype(np.float32), middle, cv2.TM_CCOEFF_NORMED).max())


def something_happened(tiny: list) -> bool | None:
    """Whether the newest of these small frames differs from the ones before by more than the usual movement there: another
    scene in a video, or something new beside it. None if nothing was moving, so that any change counts."""
    if len(tiny) < 5:
        return None
    steps = _steps(tiny)
    usual, now = steps[:-1], steps[-1]
    if ((usual > 8).sum((1, 2)) >= 2).sum() < 3:
        return None
    lively = cv2.dilate((usual > 8).any(0).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    if ((now > 12) & ~lively).sum() >= 3:
        return True
    moving = (usual > 8).any(0) | (now > 8)
    rows, cols = np.nonzero(cv2.dilate(moving.astype(np.uint8), np.ones((3, 3), np.uint8)))
    part = np.s_[rows.min():rows.max() + 1, cols.min():cols.max() + 1]
    large = min(np.ptp(rows), np.ptp(cols)) >= 9
    if large:
        shrink = max(1, -(-max(np.ptp(rows), np.ptp(cols)) // 48))
        views = [cv2.blur(t[part], (shrink, shrink))[::shrink, ::shrink] for t in tiny]
    for back in (1, 4):  # a cut, and one scene that fades into the next
        if len(tiny) < 2 * back + 3:
            break
        if large:
            like = [_likeness(a, b) for a, b in zip(views, views[back:])]
            if back == 1:
                step = like
            # A camera that moves on fast also ends up elsewhere, but each frame is still much like the one before.
            fades = back == 1 or np.mean(step[-back:]) < min(0.93, np.median(step[:-back]) - 0.04 - 2 * np.std(step[:-back]))
            if fades and like[-1] < min(0.6, np.median(like[:-back]) - 0.25):
                return True
            continue
        apart = [np.abs(b - a).max(2)[moving] for a, b in zip(tiny, tiny[back:])]
        before = np.median([d.mean() for d in apart[:-back]])
        if apart[-1].mean() > max(14, 2.8 * before) and (apart[-1] > 14).mean() > 0.4:
            return True
    return False


class Sight:
    def __init__(self, eye, on: bool = True):
        self.eye, self.on = eye, on
        self.show = lambda box: None  # tells the person which part Claude was just given
        self.watching = lambda on: None  # tells whether pictures can go out now
        self.agree = None             # asks the person once, before the first picture goes out
        self.sent = 0                 # pictures since the last forget()
        self._active, self._closed = threading.Event(), False
        self._kept, self._secrets = deque(), deque()  # (when, frame, area) and (when, boxes)
        self._small = deque()         # (when, small frame, area), for longer than the frames themselves
        self._given = None            # the frame that was newest when Claude last got to know the screen
        self._shown, self._shown_area = None, None    # what Claude last saw of each tile
        self._lock, self._thread = threading.Lock(), None

    # A request begins and ends. Nothing is kept or given outside that.
    def begin(self):
        if self.on and not self._active.is_set():
            self._active.set()
            self.watching(self.agree is None)
            threading.Thread(target=self._follow, daemon=True).start()

    def end(self):
        if self._active.is_set():
            self.watching(False)
        self._active.clear()
        with self._lock:
            self._kept.clear()
            self._secrets.clear()
            self._small.clear()
            self._given = None

    def forget(self):
        """For a new conversation, which has seen nothing yet."""
        self._shown, self.sent = None, 0

    def _follow(self):
        eye, last = self.eye, 0.0
        while self._active.is_set():
            with eye._news:
                eye._news.wait_for(lambda: eye._frame_at > last, timeout=0.1)
                frame, at, area = eye._frame, eye._frame_at, eye._frame_area
            now = time.perf_counter()
            tiny = self._tiny(frame) if frame is not None and at > last else None
            with self._lock:
                if not self._active.is_set():
                    return
                self._secrets.append((now, secret_boxes(eye.scene.items)))
                if tiny is not None:
                    self._small.append((at, tiny, area))
                    self._kept.append((at, frame, area))
                    last = at
                while len(self._kept) > 1 and now - self._kept[0][0] > KEEP_S:
                    self._kept.popleft()
                while now - self._small[0][0] > SMALL_S if self._small else False:
                    self._small.popleft()
                while len(self._secrets) > 1 and now - self._secrets[1][0] > KEEP_S + 1:
                    self._secrets.popleft()
            time.sleep(EVERY_S)

    def _frames(self, since: float = 0.0) -> list[tuple]:
        """Frames whose text has been read, so that it is known where a password may be. The newest is last."""
        eye = self.eye
        with eye._news:
            now = (eye._frame_at, eye._frame, eye._frame_area)
        with self._lock:
            all_ = [*self._kept, now] if not self._kept or now[0] > self._kept[-1][0] else list(self._kept)
        return [f for f in all_ if f[1] is not None and since <= f[0] <= eye.read_up_to and f[2] is eye.area]

    def _newest(self) -> tuple | None:
        began, want = time.perf_counter(), self.eye.last_change
        while self._active.is_set():
            frames, waited = self._frames(), time.perf_counter() - began
            # Where something never rests, the newest frame that was read is new enough.
            if frames and (frames[-1][0] >= want or waited > 0.12):
                return frames[-1]
            if waited > 1.0:
                return None
            time.sleep(0.01)
        return None

    def _cut(self, frame, box, longest: int) -> tuple[bytes, float]:
        """One part of a frame as a JPEG, without the places that may hold a password."""
        at, shot, area = frame
        with self._lock:
            hide = [b for when, boxes in self._secrets if when >= at - 0.3 for b in boxes]
        hide += secret_boxes(self.eye.scene.items)
        left, top, right, bottom = box
        part = shot[top:bottom, left:right, :3].copy()
        for x1, y1, x2, y2 in set(hide):
            part[max(0, y1 - area["top"] - top):max(0, y2 - area["top"] - top),
                 max(0, x1 - area["left"] - left):max(0, x2 - area["left"] - left)] = 90
        scale = min(1.0, longest / max(part.shape[:2]))
        if scale < 1:
            part = cv2.resize(part, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        return cv2.imencode(".jpg", part, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes(), scale

    def _may(self) -> bool:
        if self.agree and not self.agree():
            return False
        if self.agree and self._active.is_set():
            self.watching(True)
        self.agree = None
        return self.on and self._active.is_set()

    def _blocks(self, frames, box, longest: int) -> list[dict]:
        """Text and picture blocks in the form that a tool result has."""
        out, now, area = [], time.perf_counter(), frames[-1][2]
        place = (f"x {box[0] + area['left']} to {box[2] + area['left']}, y {box[1] + area['top']} to {box[3] + area['top']}")
        for n, frame in enumerate(frames):
            data, scale = self._cut(frame, box, longest)
            # A frame stays true until the next change, however old it is.
            text = "Now" if frame[0] >= self.eye._frame_at else f"{now - frame[0]:.1f} s ago"
            if n == 0:
                text = f"Live view, {place}" + (f", at {scale:.2f} of its size" if scale < 1 else "") + f". {text}"
            out += [{"type": "text", "text": text},
                    {"type": "image", "data": base64.b64encode(data).decode(), "mimeType": "image/jpeg"}]
        self.sent += len(frames)
        self._remember(frames[-1], box)
        self.show((box[0] + area["left"], box[1] + area["top"], box[2] - box[0], box[3] - box[1]))
        return out

    @staticmethod
    def _tiny(shot) -> np.ndarray:
        part = np.ascontiguousarray(shot[::4, ::4, :3])  # sixteen points for each tile are enough, and ten times as fast
        rows, cols = -(-shot.shape[0] // TILE), -(-shot.shape[1] // TILE)
        part = cv2.copyMakeBorder(part, 0, rows * 4 - part.shape[0], 0, cols * 4 - part.shape[1], cv2.BORDER_REPLICATE)
        return cv2.resize(part, (cols, rows), interpolation=cv2.INTER_AREA).astype(np.int16)

    def _remember(self, frame, box):
        tiny = self._tiny(frame[1])
        if self._shown is None or self._shown.shape != tiny.shape or self._shown_area is not frame[2]:
            self._shown, self._shown_area = np.full(tiny.shape, -999, np.int16), frame[2]
        part = self._tiles(box)
        self._shown[part] = tiny[part]

    def _fresh(self, frame) -> np.ndarray:
        """Tiles that look different from what Claude last saw there."""
        tiny = self._tiny(frame[1])
        if self._shown is None or self._shown.shape != tiny.shape or self._shown_area is not frame[2]:
            return np.ones(tiny.shape[:2], bool)
        return np.abs(tiny - self._shown).max(2) > 8

    @staticmethod
    def _tiles(box):
        return np.s_[box[1] // TILE:-(-box[3] // TILE), box[0] // TILE:-(-box[2] // TILE)]

    def news(self) -> list[dict]:
        """Pictures on screen that Claude has not seen yet, or not like this. Usually nothing, and then it costs nothing."""
        if not self.on or not self._active.is_set() or not (frame := self._newest()):
            return []
        self._given = frame
        fresh = self._fresh(frame)
        if fresh.sum() < 3:
            return []
        recent = self._frames(time.perf_counter() - 1.5)
        moved = self._moved([*recent, frame])
        tiles = picture_tiles(frame[1][:, :, :3], self.eye.scene.items, frame[2], moved)
        if self._shown is not None and self._shown_area is frame[2]:
            self._shown[~tiles] = self._tiny(frame[1])[~tiles]  # nothing to see there, so do not look at it again
        out, boxes = [], areas_of(tiles)
        if boxes and not self._may():
            return []
        if moved is not None and len(running := [b for b in boxes if moved[self._tiles(b)].any()]) > 1:
            boxes = [b for b in boxes if b not in running]  # one run of frames for everything that moves
            boxes.append((*(min(b[n] for b in running) for n in (0, 1)), *(max(b[n] for b in running) for n in (2, 3))))
        for box in boxes:
            part = self._tiles(box)
            if fresh[part].sum() < 3 or len(out) >= 12:
                continue
            goes = moved is not None and moved[part].any()
            edge = 90 if goes else 12  # where something moves, also show what it moves towards
            box = self._fit((box[0] - edge, box[1] - edge, box[2] + edge, box[3] + edge), frame[1])
            if goes:
                out += self._blocks(self._spread(recent, 3) or [frame], box, RUN)
            else:
                out += self._blocks([frame], box, SMALL)
        if out:
            self._shown[~tiles] = self._tiny(frame[1])[~tiles]
        return out

    def _moved(self, frames) -> np.ndarray | None:
        """Tiles that kept changing over these frames. One change, such as a new page, is not movement."""
        tiny = [self._tiny(f[1]) for f in frames]
        if len(tiny) < 4:
            return None
        steps = [np.abs(b - a).max(2) > 8 for a, b in zip(tiny, tiny[1:])]
        near = [cv2.dilate(s.astype(np.uint8), np.ones((7, 7), np.uint8)) for s in steps]
        return (sum(near) >= 3) & (sum(s.astype(np.uint8) for s in steps) > 0)

    @staticmethod
    def _spread(frames: list, count: int) -> list:
        if len(frames) <= count:
            return frames
        return [frames[round(i * (len(frames) - 1) / (count - 1))] for i in range(count)]

    @staticmethod
    def _fit(box, shot) -> tuple[int, int, int, int]:
        """The box within the frame, and large enough to show anything."""
        height, width = shot.shape[:2]
        left, top, right, bottom = (round(v) for v in box)
        left, right = max(0, min(left, width - 56)), min(width, max(right, left + 56))
        top, bottom = max(0, min(top, height - 56)), min(height, max(bottom, top + 56))
        return left, top, max(right, left + 56), max(bottom, top + 56)

    def look(self, box=None, seconds: float = 0.0, until: str = "", stop=None) -> list[dict]:
        """What Claude asked to see: one sharp frame, or a run of frames over the next seconds.

        until "change" or "still" ends the run early, once the area changes or has come to rest. Changes since Claude last
        got to know the screen count too, or it would miss what happened while it was thinking. Where something moves all
        the time, such as a video, a change is another scene or something new beside it.
        """
        if not self.on:
            raise ValueError("The user has switched off pictures. Work from the text, or say what you can't see.")
        last = self._given
        if not self._may():
            raise ValueError("The user did not agree to pictures. Work from the text, or say what you can't see.")
        if not (first := self._newest()):
            raise ValueError("No frame is ready. Try again.")
        area = first[2]
        if box:
            box = (box[0] - area["left"], box[1] - area["top"], box[2] - area["left"], box[3] - area["top"])
        box = self._fit(box or (0, 0, first[1].shape[1], first[1].shape[0]), first[1])
        seconds = max(0.0, min(10.0, float(seconds)))
        if not seconds:
            self._given = first
            return self._blocks([first], box, SHARP)
        if until == "change" and last and last[2] is area:
            first = last
        began, before, changed_at, frames = time.perf_counter(), first, None, [first]
        judged, end, moved = first[0], began + seconds, False
        while (now := time.perf_counter()) < end and not (stop and stop()) and self._active.is_set():
            got = self._frames(frames[-1][0] + 1e-6)
            if got and got[-1][2] is area:
                frames += got
            if until == "change":
                for at, happened in self._judge(judged, box, area):
                    judged = at
                    if happened:
                        changed_at = at
                        break
                    if happened is not None:
                        moved = True
                    elif moved:  # it came to rest
                        moved, before = False, frames[-1]
                if not changed_at and not moved and self._differs(before, frames[-1], box):
                    changed_at = frames[-1][0]
                if changed_at:
                    break
            elif len(frames) > 1 and before is not frames[-1]:
                if self._differs(before, frames[-1], box):
                    changed_at = now
                before = frames[-1]
            if until == "still" and now - max(changed_at or began, began) > 0.6:
                break
            time.sleep(0.03)
        # What is new goes out once its text has been read, because only then it is known where a password may be.
        while until == "change" and changed_at and frames[-1][0] < changed_at and time.perf_counter() < end + 2 \
                and self._active.is_set():
            frames += [f for f in self._frames(frames[-1][0] + 1e-6) if f[2] is area]
            time.sleep(0.01)
        if not self.on or not self._active.is_set():
            raise ValueError("The user has switched off pictures. Work from the text, or say what you can't see.")
        self._given = frames[-1]
        frames = [first, *(f for f in frames[1:] if f[2] is area)]
        if until == "change" and changed_at:  # a frame from before the change makes the change itself visible
            was = [f for f in frames if f[0] < changed_at - 0.05] or [first]
            out = self._blocks([was[-1], frames[-1]], box, SMALL)
        else:
            out = self._blocks(self._spread(frames, 8), box, RUN)
        if until:
            happened = changed_at if until == "change" else now - max(changed_at or began, began) > 0.6
            out.insert(0, {"type": "text", "text": "It changed." if until == "change" and happened else
                           "It is still." if happened else f"That did not happen within {seconds:g} seconds."})
        return out

    def _judge(self, since: float, box, area):
        """For each small frame after that time: when it was, and what something_happened() makes of it."""
        with self._lock:
            all_ = [(at, tiny) for at, tiny, where in self._small if where is area]
        part = self._tiles(box)
        for n, (at, _) in enumerate(all_):
            if at > since:
                yield at, something_happened([tiny[part] for when, tiny in all_[:n + 1] if when > at - 2])

    @staticmethod
    def _differs(a, b, box) -> bool:
        cut = np.s_[box[1]:box[3]:2, box[0]:box[2]:2, :3]
        return int((cv2.absdiff(a[1][cut], b[1][cut]).max(2) > 25).sum()) > 12
