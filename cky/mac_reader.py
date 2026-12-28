"""Reads text with the recogniser that is part of macOS. It runs on this Mac, mostly on its neural engine, so it leaves
the processor to speech recognition. A window full of text takes a tenth of the time that the other reader needs."""
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import objc
import Quartz as Q
from Foundation import NSData, NSLocale

from .eye import Quicker, Reader

GAP, COLUMN, SCALE = 10, 900, 2
# It sometimes gives Cyrillic letters for Latin ones that look the same, such as in "API". Words would then not be found.
ALIKE = str.maketrans("АВЕКМНОРСТУХІЈЅаеорсухіјѕ", "ABEKMHOPCTYXIJSaeopcyxijs")
CYRILLIC = {"ru", "uk", "bg", "sr", "mk", "be", "kk", "mn"}


def latin(text: str) -> str:
    """Look-alike letters as Latin ones, but only in words that would then be all Latin."""
    return re.sub(r"\S+", lambda m: new if (new := m[0].translate(ALIKE)).isascii() else m[0], text)


def plain(crop: np.ndarray) -> np.ndarray:
    """The crop as black on white. Light text on dark and pale text are often missed among other strips."""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32)
    paper = float(np.median(gray))
    away = gray - paper
    low, high = -float(away.min()), float(away.max())
    ink = away if high > low else -away  # letters differ more from the background than anything else does
    return (255 - np.clip(ink * (255 / max(low, high, 24)), 0, 255)).astype(np.uint8)


class MacReader(Reader):
    LIMIT_S = 2.0  # it normally needs 0.05 to 0.5 seconds
    FEW = 4  # as many lines as one change often brings
    BATCH = 200  # a whole window in one go takes about as long as 40 lines

    WAITS = (0, 2, 5, 10, 20, 30, 60, 60, 120, 120, 300)  # seconds before each try to get it ready

    def __init__(self, remember: int = 6000):
        super().__init__(remember)
        self.few = Quicker()
        self.ready, self._failed, self._rest_until, self._asking = False, 0, 0.0, None
        # While the other reader does all the work, it must not keep the whole processor busy for that.
        self._every_core, self._pool = self._pool, ThreadPoolExecutor(2, "read")
        threading.Thread(target=self._prepare, daemon=True).start()

    @property
    def standing_in(self) -> bool:
        return not self.ready

    def _prepare(self):
        """macOS has to prepare its model first, now and then for minutes. A process whose first request failed over that
        gets nothing but errors from then on. So helpers of our own do the asking, one at a time, until one gets an answer.
        Then the model is there for us too, within seconds."""
        for wait in self.WAITS:
            time.sleep(wait)
            if self._helper_reads():
                try:
                    self._load()
                    if self._proves():
                        self._pool, self.ready = self._every_core, True
                        return
                    why = "it found nothing"
                except Exception as e:  # its errors have no common type
                    why = repr(e)
                break  # this process will not get any further
        else:
            why = "macOS did not prepare it"
        print(f"The Mac's own text reader does not get ready, so the slower one is used: {why}", file=sys.stderr)

    @staticmethod
    def _helper_reads() -> bool:
        code = f"import sys; sys.path[:] = {sys.path!r}; from cky.mac_reader import help_prepare; help_prepare({os.getpid()})"
        try:
            return subprocess.run([sys.executable, "-c", code], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=900).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def _load(self):
        found = {}
        objc.loadBundle("Vision", found, "/System/Library/Frameworks/Vision.framework")
        for name, method, at in ((b"VNImageRequestHandler", b"performRequests:error:", 3),
                                 (b"VNRecognizeTextRequest", b"supportedRecognitionLanguagesAndReturnError:", 2)):
            objc.registerMetaDataForSelector(name, method, {"arguments": {at: {"type_modifier": b"o"}}})
        self._request, self._handler = found["VNRecognizeTextRequest"], found["VNImageRequestHandler"]
        wanted = [str(x) for x in NSLocale.preferredLanguages()]
        known, _ = self._new().supportedRecognitionLanguagesAndReturnError_(None)
        self._languages = [k for w in wanted for k in known if k.split("-")[0] == w.split("-")[0]][:3]
        self._cyrillic = any(w.split("-")[0] in CYRILLIC for w in wanted)
        self._languages += [] if "en-US" in self._languages else ["en-US"]

    def _proves(self) -> bool:
        """It has been seen to report success and find nothing while macOS was still preparing it."""
        proof = np.full((26, 200, 3), 255, np.uint8)
        cv2.putText(proof, "Ready 42", (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
        return self._look([proof]) == ["Ready 42"]

    def _new(self):
        return self._request.alloc().init()

    def _recognise(self, crops):
        # One question at a time: a second one would only wait behind the first.
        if not self.ready or time.monotonic() < self._rest_until or self._asking and self._asking.is_alive():
            return self._other(crops)
        began, few = time.perf_counter(), len(crops) <= self.FEW
        if few and self.few.ours(began):
            texts = self._other(crops)
            self.few.add("ours", time.perf_counter() - began)
            return texts
        try:
            texts = self._look_in_time(crops)
            self._failed = 0
            if few:
                self.few.add("system", time.perf_counter() - began)
        except Exception as e:  # keep reading, only slower, and try again soon
            self._failed += 1
            self._rest_until = time.monotonic() + min(60, 2 ** self._failed)
            if self._failed == 1:
                print(f"The Mac's own text reader had a problem, so the slower one steps in: {e!r}", file=sys.stderr)
            return self._other(crops)
        # It misses some lone letters, digits and short labels, so the other reader gets a look at what came out empty.
        missed = [i for i, text in enumerate(texts) if not text]
        for i, text in zip(missed, self._other([crops[i] for i in missed])):
            texts[i] = text
        return texts

    def _look_in_time(self, crops):
        """Should macOS never answer, then only a thread of ours is lost, and the app can still quit."""
        got = []

        def look():
            try:
                got.append((self._look(crops), None))
            except Exception as e:
                got.append((None, e))
        self._asking = asking = threading.Thread(target=look, daemon=True)
        asking.start()
        asking.join(self.LIMIT_S)
        if not got:
            raise TimeoutError(f"no answer in {self.LIMIT_S} s")
        texts, error = got[0]
        if error:
            raise error
        return texts

    def _other(self, crops) -> list[str]:
        """The other reader, one core for each line, so that a few odd spots never take the whole processor."""
        texts = []
        for crop, (text, sure) in zip(crops, self._pool.map(self._quickly, crops)):
            texts.append(text)
            if not sure and text:
                self.doubtful[crop.shape[:2], hash(crop.tobytes())] = None
        while len(self.doubtful) > self.remember:
            self.doubtful.popitem(last=False)
        return texts

    def _look(self, crops) -> list[str | None]:
        """The text of each crop, "" where there is none, and None where two crops were taken for one."""
        with objc.autorelease_pool():
            places, x, y, wide = [], GAP, GAP, 0
            for crop in crops:
                h, w = crop.shape[:2]
                if y + h + GAP > COLUMN and y > GAP:
                    x, y, wide = x + wide + 3 * GAP, GAP, 0
                places.append((x, y, w, h))
                y, wide = y + h + GAP, max(wide, w)
            height = COLUMN if x > GAP else max(y, 64)
            sheet = np.full((height, x + wide + GAP), 255, np.uint8)
            for crop, (x, y, w, h) in zip(crops, places):
                sheet[y:y + h, x:x + w] = plain(crop)
            sheet = cv2.resize(sheet, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
            height, width = sheet.shape[:2]
            raw = sheet.tobytes()
            image = Q.CGImageCreate(
                width, height, 8, 8, width, Q.CGColorSpaceCreateDeviceGray(),
                Q.kCGImageAlphaNone,
                Q.CGDataProviderCreateWithCFData(NSData.dataWithBytes_length_(raw, len(raw))), None, False, 0)
            request = self._new()
            request.setRecognitionLevel_(0)  # the accurate one
            request.setUsesLanguageCorrection_(False)  # it would turn names and codes into ordinary words
            request.setRecognitionLanguages_(self._languages)
            request.setMinimumTextHeight_(0.0)
            ok, error = self._handler.alloc().initWithCGImage_options_(image, None).performRequests_error_([request], None)
            if not ok:
                raise OSError(f"macOS could not read text: {error}")
            parts = [[] for _ in crops]
            for seen in request.results() or []:
                best, box = seen.topCandidates_(1)[0], seen.boundingBox()
                left, right = box.origin.x * width / SCALE, (box.origin.x + box.size.width) * width / SCALE
                middle = (1 - box.origin.y - box.size.height / 2) * height / SCALE
                over = [i for i, (x, y, w, h) in enumerate(places)
                        if y - GAP / 2 <= middle <= y + h + GAP / 2 and min(right, x + w) - max(left, x) > 6]
                if len(over) > 1:
                    for i in over:
                        parts[i] = None
                elif over and parts[over[0]] is not None and best.confidence() >= 0.3:
                    parts[over[0]].append((left, best.string()))
            texts = [None if p is None else re.sub(r"\s+", " ", " ".join(t for _, t in sorted(p))).strip() for p in parts]
            return texts if self._cyrillic else [t and latin(t) for t in texts]


def help_prepare(app: int):
    """What the helper process does. It ends with the app."""
    def watch():
        while os.getppid() == app:
            time.sleep(1)
        os._exit(1)
    threading.Thread(target=watch, daemon=True).start()
    reader = MacReader.__new__(MacReader)  # without the other reader
    good = False
    try:
        reader._load()
        good = reader._proves()
    finally:
        os._exit(0 if good else 1)
