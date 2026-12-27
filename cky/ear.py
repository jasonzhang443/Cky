"""The microphone, in a small process of its own.

On a Mac, closing a microphone inside the app can wait forever: the audio library (PortAudio) and macOS each
hold a lock that the other one needs. That froze the whole app once. Ending a process always works, so turning
the microphone off ends this one. It also finds newly plugged in microphones, because each start looks afresh.
"""
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path


class Microphone:
    """Calls on_block(bytes) for every block of sound. on_end(why) comes only if it ends without close()."""

    def __init__(self, rate: int, block: int, on_block, on_end, command=None):
        self.size, self.on_block, self.on_end = block * 4, on_block, on_end
        self.closed, self.process = False, None
        self.command = [*(command or [sys.executable, "-m", __name__]), str(rate), str(block)]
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


def main(rate: int, block: int):
    import sounddevice as sd
    sound = queue.SimpleQueue()

    def until_the_app_ends():
        sys.stdin.buffer.read()
        os._exit(0)

    threading.Thread(target=until_the_app_ends, daemon=True).start()
    try:
        stream = sd.RawInputStream(samplerate=rate, blocksize=block, channels=1, dtype="float32",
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
    main(int(sys.argv[1]), int(sys.argv[2]))
