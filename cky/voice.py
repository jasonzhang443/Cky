"""Microphone to text, on this PC. Audio is kept in memory only and never sent anywhere."""
import queue
import re
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from .config import data_dir
from .ear import Microphone

RATE, BLOCK = 16000, 480  # 30 ms blocks
# Showing the recogniser typical commands steers it away from sound-alikes such as "scroll out".
EXAMPLES = ("Scroll down. Open Notepad. Click Save. Press Enter. New tab. Turn the volume up. "
            "Type hello world. Stop.")
# Things Whisper tends to write when it hears only noise.
NOISE_TEXT = {"", "you", "thank you", "thanks for watching", "bye", "thank you for watching"}


def load_model(name: str):
    """Whisper that skips most of the silence it normally adds to fill 30 seconds.

    Encoding that silence was most of the wait. 11 seconds of it are kept, because with less the
    recogniser starts repeating words.
    """
    from faster_whisper import WhisperModel
    from faster_whisper.utils import download_model

    # Kept as plain files in the app's own folder. The usual shared folder uses links, which Windows only
    # partly supports, and it asks the internet at every start.
    folder = Path(__file__).parent / "speech" / name  # in the installed app
    if not folder.exists():
        folder = data_dir() / "speech" / name
    if not (folder / "complete").exists():
        download_model(name, output_dir=str(folder))
        (folder / "complete").touch()

    class ShortWindow(WhisperModel):
        SPARE = 1100  # hundredths of a second

        def encode(self, features):
            return super().encode(np.ascontiguousarray(features[..., :self.window]))

    model = ShortWindow(str(folder), device="cpu", compute_type="int8")
    model.window = 3000
    return model


class PhraseCutter:
    """Splits a stream of audio blocks into phrases at short pauses."""

    def __init__(self, pause_ms: int = 350, max_s: float = 20):
        self.pause = max(1, round(pause_ms / 30))
        self.max_blocks = round(max_s * 1000 / 30)
        self.floor = 0.004
        self.lead = deque(maxlen=10)  # keeps the start of the first word
        self.blocks, self.loud, self.quiet = [], 0, 0

    def draft(self) -> np.ndarray | None:
        """The phrase so far, once at a short pause, so recognition can start before the phrase is sure to be over."""
        return np.concatenate(self.blocks) if self.blocks and self.quiet == 5 < self.pause else None

    def feed(self, block: np.ndarray) -> np.ndarray | None:
        level = float(np.sqrt(np.mean(block * block)))
        speech = level > max(0.006, self.floor * 3)
        if not self.blocks:
            self.lead.append(block)
            if speech:
                self.loud += 1
                if self.loud >= 3:
                    self.blocks, self.quiet = list(self.lead), 0
            else:
                self.loud = 0
                self.floor += (level - self.floor) * 0.05
            return None
        self.blocks.append(block)
        self.quiet = 0 if speech else self.quiet + 1
        if self.quiet < self.pause and len(self.blocks) < self.max_blocks:
            return None
        phrase = np.concatenate(self.blocks)
        self.blocks, self.loud, self.quiet = [], 0, 0
        self.lead.clear()
        return phrase


class Voice:
    def __init__(self, settings, on_text, on_state, timings):
        self.settings, self.on_text, self.on_state, self.timings = settings, on_text, on_state, timings
        self.audio, self.on = queue.Queue(), threading.Event()
        self._model = self._ear = None
        self._loaded, self._began = threading.Event(), False
        threading.Thread(target=self._work, daemon=True).start()

    def transcribe(self, phrase: np.ndarray) -> str:
        self._model.window = min(3000, len(phrase) // 160 + self._model.SPARE)
        parts, _ = self._model.transcribe(phrase, beam_size=1, language="en", initial_prompt=EXAMPLES,
                                          condition_on_previous_text=False, without_timestamps=True)
        text = " ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.6).strip()
        return "" if re.sub(r"[^a-z ]", "", text.lower()).strip() in NOISE_TEXT else text

    def set_on(self, on: bool):
        if on == self.on.is_set():
            return
        if on:
            self._began = False
            self.on.set()
            self.on_state("loading", "Starting the microphone." if self._loaded.is_set() else "")
            self._ear = Microphone(RATE, BLOCK, self._sound, self._ended)
        else:
            self.on.clear()
            if self._ear:
                self._ear.close()
                self._ear = None
            self.audio.put(None)
            self.on_state("off", "")

    def _sound(self, data: bytes):
        if not self._began:
            self._began = True
            self.on_state("listening" if self._loaded.is_set() else "loading", "")
        self.audio.put(np.frombuffer(data, np.float32))

    def _ended(self, why: str):
        self.on.clear()
        self._ear = None
        self.audio.put(None)
        self.on_state("error", f"Microphone problem: {why}")

    def lost(self):
        """The microphone went away. The next start looks for microphones afresh."""
        self.set_on(False)
        self.on_state("error", "The microphone stopped sending sound, so I can't hear “stop”. Press the "
                               "microphone button to try again. Esc twice still stops me.")

    def _work(self):
        try:
            self._model = load_model(self.settings.speech_model)
            self.transcribe(np.zeros(RATE, np.float32))  # the first call is slow, so spend it now
        except Exception as e:  # download, disk and runtime errors have no common type
            self.on_state("error", f"Speech could not load, but typing works: {e}")
            return
        self._loaded.set()
        if self.on.is_set() and self._began:
            self.on_state("listening", "")
        cutter = PhraseCutter(self.settings.pause_ms)
        last_heard, draft, silent = time.monotonic(), None, 0
        while True:
            try:
                block = self.audio.get(timeout=1)
            except queue.Empty:
                last_heard = time.monotonic()
                silent += 1
                if self.on.is_set() and silent == (4 if self._began else 60):  # macOS may be asking for permission first
                    # An open microphone sends blocks even in a quiet room, so it was unplugged or taken away.
                    self.on_state("lost", "")
                continue
            silent = 0
            if block is None:
                cutter, draft = PhraseCutter(self.settings.pause_ms), None
                continue
            phrase = cutter.feed(block)
            if (early := cutter.draft()) is not None:
                started = time.perf_counter()
                draft = self.transcribe(early)
                self.timings.add("transcribe", started)
            elif cutter.blocks and cutter.quiet == 0:
                draft = None  # more was said, so the draft is incomplete
            if phrase is not None:
                text, draft = self.transcribe(phrase) if draft is None else draft, None
                if text and self.on.is_set():
                    last_heard = time.monotonic()
                    self.on_text(text)
            elif self.on.is_set() and time.monotonic() - last_heard > self.settings.mic_off_minutes * 60:
                last_heard = time.monotonic()
                self.on_state("idle", "")
