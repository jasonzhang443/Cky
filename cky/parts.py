"""Loads everything the app needs, without touching the screen, mouse or microphone. Used to check an installer."""
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

from . import NAME, __version__


def main() -> None:
    def done(what):
        print(f"OK  {what}, {time.perf_counter() - began:.1f} s", flush=True)

    print(f"{NAME} {__version__}, {sys.executable}", flush=True)
    began = time.perf_counter()
    from . import __main__, ui  # noqa: F401
    done("the app and its interface")
    import cv2

    from .eye import Reader
    line = np.full((30, 260, 3), 255, np.uint8)
    cv2.putText(line, "Send message", (6, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0), 1, cv2.LINE_AA)
    read = Reader().read([line])
    if read != ["Send message"]:
        raise SystemExit(f"The text reader read something else: {read}")
    done("reading text")
    if sys.platform == "darwin":
        from .mac_reader import MacReader
        reader, end = MacReader(), time.monotonic() + 180  # the first use after installing took 100 s
        while not reader.ready and time.monotonic() < end:
            time.sleep(0.1)
        if reader.ready:
            done("the Mac's own text reader")
        else:
            print("WARNING  The Mac's own text reader did not get ready in 180 s. Cky works without it, only slower.", flush=True)
    from .config import Settings
    from .voice import load_model
    model = load_model(Settings.speech_model)
    list(model.transcribe(np.zeros(16000, np.float32), language="en")[0])
    done("speech recognition")
    if sys.platform == "darwin":  # the Mac says a sentence into a file, so no microphone is needed
        with tempfile.TemporaryDirectory() as folder:
            spoken = Path(folder) / "spoken.wav"
            subprocess.run(["say", "--file-format=WAVE", "--data-format=LEI16@16000", "-o", spoken, "Open the calendar and click today"], check=True)
            with wave.open(str(spoken)) as f:
                sound = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
        heard = " ".join(s.text for s in model.transcribe(sound, language="en")[0]).strip()
        if "calendar" not in heard.lower():
            raise SystemExit(f"Speech recognition heard something else: {heard!r}")
        done(f"a spoken sentence, heard as {heard!r}")
    import sounddevice
    print(f"OK  sound, {len(sounddevice.query_devices())} devices", flush=True)
    from .brain import cli_path
    print("OK  Claude Code", subprocess.run([cli_path(), "--version"], capture_output=True, text=True, check=True, timeout=60).stdout.strip())


if __name__ == "__main__":
    main()
