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
            "Type hello world. Start dictating. Stop.")
# The same for dictation. The words before come after it.
DICTATING = "New line. New paragraph. Scratch that. Stop dictating."
DICTATION_PAUSE_MS = 700  # people stop to think, and a sentence is heard better in one piece
# Things Whisper tends to write when it hears only noise.
NOISE_TEXT = {"", "you", "thank you", "thanks for watching", "bye", "thank you for watching"}


LANGUAGES = {"en": "English", "zh": "Chinese", "nl": "Dutch", "fr": "French", "de": "German", "hi": "Hindi", "it": "Italian",
             "ja": "Japanese", "ko": "Korean", "pl": "Polish", "pt": "Portuguese", "ru": "Russian", "es": "Spanish",
             "tr": "Turkish", "uk": "Ukrainian"}
# "Stop" has to work in the language that is spoken. All other short commands are understood here in English only.
STOPS = {"stop", "停", "停止", "停下", "arrête", "arrete", "arrêtez", "stopp", "halt", "रुको", "रुकिए", "basta", "ferma", "fermati",
         "ストップ", "止まって", "止めて", "やめて", "멈춰", "정지", "그만", "stój", "zatrzymaj", "para", "pare", "parar", "стоп",
         "остановись", "хватит", "alto", "detente", "detén", "dur", "зупинись", "досить"}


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
    _context = None  # while dictating: gives the words before, which help to hear the next ones right

    def __init__(self, settings, on_text, on_state, timings):
        self.settings, self.on_text, self.on_state, self.timings = settings, on_text, on_state, timings
        self.on_speech = lambda: None  # someone began to speak
        self.deafened = lambda: False  # true while Cky itself speaks, which it must not take for the person
        self.hearing = False           # whether someone is speaking now
        self.audio, self.on = queue.Queue(), threading.Event()
        self._model = self._ear = None
        self._model_name = ""
        self._loaded, self._began = threading.Event(), False
        threading.Thread(target=self._work, daemon=True).start()

    def transcribe(self, phrase: np.ndarray) -> str:
        self._model.window = min(3000, len(phrase) // 160 + self._model.SPARE)
        language = self.settings.language
        # Without these limits, a voice from a video or another person can make it start over up to five times
        # and repeat words for many seconds, while what the person says next has to wait. Nobody says more than
        # about 8 tokens a second in English. Other languages take up to about twice as many for the same words.
        most = 16 + len(phrase) * (8 if language == "en" else 16) // RATE
        prompt = EXAMPLES if language == "en" else None
        if context := self._context:
            # With only the words before as a hint, "scratch that" was heard as "crash now" and typed.
            prompt = f"{DICTATING} {context() or 'Hello, how are you?'}" if language == "en" else context() or None
        parts, _ = self._model.transcribe(phrase, beam_size=1, language=language, initial_prompt=prompt,
                                          condition_on_previous_text=False, without_timestamps=True,
                                          temperature=0, max_new_tokens=most)
        parts = list(parts)
        text = " ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.6 and p.compression_ratio < 2.4).strip()
        plain = re.sub(r"[^\w ]", "", text.lower()).strip()
        if language != "en" and plain in STOPS:
            return "Stop"
        if context and plain and all(p.no_speech_prob < 0.45 and p.avg_logprob > -0.5 for p in parts):
            return text  # a letter does say "thank you"
        return "" if plain in NOISE_TEXT else text

    def dictate(self, context=None):
        """context() gives what was dictated so far. Pauses may be longer then. Without it, back to commands."""
        self._context = context

    def _pause_ms(self) -> int:
        return max(DICTATION_PAUSE_MS, self.settings.pause_ms) if self._context else self.settings.pause_ms

    def set_on(self, on: bool):
        if on == self.on.is_set():
            return
        if on:
            self._began = False
            self.on.set()
            self.on_state("loading", "Starting the microphone." if self._loaded.is_set() else "")
            self._ear = Microphone(RATE, BLOCK, self._sound, self._ended, name=self.settings.microphone)
        else:
            self.on.clear()
            if self._ear:
                self._ear.close()
                self._ear = None
            self.audio.put(None)
            self.on_state("off", "")

    def refresh(self, name: str):
        """One of the settings has changed: use it from now on, also while listening."""
        if name == "microphone" and self.on.is_set():
            self.set_on(False)
            self.set_on(True)
        elif name in ("speech_model", "language"):
            self.audio.put("model")
        elif name == "pause_ms":
            self.audio.put(None)

    def _load(self):
        name = self.settings.speech_model
        if self.settings.language != "en":
            name = name.removesuffix(".en")  # the ones ending in .en know only English
        if name != self._model_name:
            self._model, self._model_name = load_model(name), name
        self.transcribe(np.zeros(RATE, np.float32))  # the first call is slow, so spend it now

    def _sound(self, data: bytes):
        if not self._began:
            self._began = True
            self.on_state("listening" if self._loaded.is_set() else "loading", "")
        data = np.frombuffer(data, np.float32)
        self.audio.put(np.zeros_like(data) if self.deafened() else data)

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
        while True:
            try:
                self._load()
                break
            except Exception as e:  # download, disk and runtime errors have no common type
                self.on_state("error", f"Speech could not load, but typing works: {e}")
                while not isinstance(self.audio.get(), str):
                    pass  # until another model is chosen in the settings
        self._loaded.set()
        if self.on.is_set() and self._began:
            self.on_state("listening", "")
        cutter = PhraseCutter(self._pause_ms())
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
            if isinstance(block, str):
                while not self.audio.empty():  # the latest settings count, and sound from before is not worth its wait
                    self.audio.get()
                self.on_state("loading", "Getting speech ready. A new choice is downloaded once.")
                try:
                    self._load()
                    self.on_state("listening" if self.on.is_set() else "off", "")
                except Exception as e:
                    self.on_state("problem", f"That speech model could not load, so I keep using the one from before: {e}")
                block = None
            if block is None:
                cutter, draft, self.hearing = PhraseCutter(self._pause_ms()), None, False
                continue
            cutter.pause = max(1, round(self._pause_ms() / 30))  # longer while dictating, without losing what is being said
            before = bool(cutter.blocks)
            phrase = cutter.feed(block)
            self.hearing = bool(cutter.blocks)
            if cutter.blocks and not before:
                self.on_speech()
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
