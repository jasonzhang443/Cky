"""The microphone, in a small process of its own.

On a Mac, closing a microphone inside the app can wait forever: the audio library (PortAudio) and macOS each
hold a lock that the other one needs. That froze the whole app once. Ending a process always works, so turning
the microphone off ends this one. It also finds newly plugged in microphones, because each start looks afresh.
"""
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path


class Microphone:
    """Calls on_block(bytes) for every block of sound. on_end(why) comes only if it ends without close()."""

    def __init__(self, rate: int, block: int, on_block, on_end, command=None, name=""):
        self.size, self.on_block, self.on_end = block * 4, on_block, on_end
        self.closed, self.process = False, None
        self.command = [*(command or [sys.executable, "-m", __name__]), str(rate), str(block), name]
        # Starting a process can take most of a second on a busy computer, so the window does not wait for it.
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            self.process = subprocess.Popen(
                self.command, cwd=Path(__file__).parent.parent,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            if not self.closed:
                self.on_end(str(e))
            return
        with self.process as p:
            if self.closed:  # close() came before there was a process to end
                p.kill()
            while len(data := p.stdout.read(self.size)) == self.size and not self.closed:
                self.on_block(data)
            why = "" if self.closed else p.stderr.read().decode("utf-8", "replace").strip()
        if not self.closed:
            self.on_end(why.splitlines()[-1] if why else "it stopped")

    def close(self):
        self.closed = True
        if self.process:
            self.process.kill()


def microphones() -> list[str]:
    """The names of what is plugged in now. Takes about a second. Asked in a process of its own for the same reasons."""
    try:
        out = subprocess.run([sys.executable, "-m", __name__, "names"], cwd=Path(__file__).parent.parent, capture_output=True,
                             timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return json.loads(out)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def _inputs() -> dict[str, int]:
    import sounddevice as sd
    system = sd.query_hostapis(sd.default.hostapi)["devices"]  # Windows lists each microphone once for every sound system
    found = {}
    for number in system:
        device = sd.query_devices(number)
        if device["max_input_channels"] > 0:
            found.setdefault(device["name"], number)
    return found


def main(rate: int, block: int, name: str = ""):
    import sounddevice as sd
    sound = queue.SimpleQueue()

    def until_the_app_ends():
        sys.stdin.buffer.read()
        os._exit(0)

    threading.Thread(target=until_the_app_ends, daemon=True).start()
    try:
        stream = sd.RawInputStream(device=_inputs().get(name) if name else None, samplerate=rate, blocksize=block, channels=1, dtype="float32",
                                   callback=lambda data, *_: sound.put(bytes(data)))
        stream.start()
        while True:
            sys.stdout.buffer.write(sound.get())
            sys.stdout.buffer.flush()
    except sd.PortAudioError as e:
        print(e, file=sys.stderr, flush=True)
    except OSError:
        pass  # the app is gone
    os._exit(1)  # without the audio library's own clean-up, which is what can hang


if __name__ == "__main__":
    if sys.argv[1] == "names":
        print(json.dumps(list(_inputs())), flush=True)
        os._exit(0)
    main(int(sys.argv[1]), int(sys.argv[2]), *sys.argv[3:4])
