"""Loads everything the app needs, without touching the screen, mouse or microphone. Used to check an installer."""
import subprocess
import sys
import time

import numpy as np

from . import NAME, __version__


def main() -> None:
    def done(what):
        print(f"OK  {what}, {time.perf_counter() - began:.1f} s", flush=True)

    print(f"{NAME} {__version__}, {sys.executable}", flush=True)
    began = time.perf_counter()
    from . import __main__, ui  # noqa: F401
    done("the app and its interface")
    from .eye import Reader
    Reader().read([np.full((24, 120, 3), 255, np.uint8)])
    done("reading text")
    if sys.platform == "darwin":
        from .mac_reader import MacReader
        reader, end = MacReader(), time.monotonic() + 60  # the first use after a macOS update takes a while
        while not reader.ready and time.monotonic() < end:
            time.sleep(0.1)
        if not reader.ready:
            raise SystemExit("The Mac's own text reader did not get ready.")
        done("the Mac's own text reader")
    from .config import Settings
    from .voice import load_model
    model = load_model(Settings.speech_model)
    list(model.transcribe(np.zeros(16000, np.float32), language="en")[0])
    done("speech recognition")
    import sounddevice
    print(f"OK  sound, {len(sounddevice.query_devices())} devices", flush=True)
    from .brain import cli_path
    print("OK  Claude Code", subprocess.run([cli_path(), "--version"], capture_output=True, text=True, check=True, timeout=60).stdout.strip())


if __name__ == "__main__":
    main()
