"""Says Cky's answers out loud with the computer's own voice, if the person turned that on. Nothing leaves the computer.

The microphone gets silence meanwhile (Voice.deafened), or Cky would take its own words for the person's. So it speaks
only when no work is going on that "stop" would have to reach, and any new request, or Esc twice, cuts it short.
"""
import re
import shutil
import subprocess
import sys
import threading
import time

LONGEST = 400  # characters. The whole answer is on the bar


def speakable(text: str) -> str:
    """The text without what sounds odd, and not too long."""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://(?:www\.)?([^\s/]+)\S*", r"\1", text)
    text = re.sub(r"[*_`#\[\]{}<>|~“”\"]+", "", text)  # also keeps out the brackets with which a voice can be told things
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > LONGEST:
        cut = max(text.rfind(end, 0, LONGEST) for end in (". ", "! ", "? "))
        text = text[:cut + 1] if cut > 80 else text[:LONGEST].rsplit(" ", 1)[0]
    return text


class _Program:
    """A program that speaks what it is given, and stops when it is ended."""

    def __init__(self, *command):
        self.command = command

    def say(self, text: str, cancelled: threading.Event):
        p = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            p.stdin.write(text.encode())
            p.stdin.close()
            end = time.monotonic() + 60
            while p.poll() is None and not cancelled.wait(0.02) and time.monotonic() < end:
                pass
        finally:
            if p.poll() is None:
                p.kill()
            p.wait()
        if p.returncode > 0 and not cancelled.is_set():
            raise OSError(f"{self.command[0]} ended with error {p.returncode}")


class NoSound(Exception):
    """Told to the person as it is."""


class _Windows:
    ASYNC, PURGE, PLAIN = 1, 2, 16  # not waiting, dropping what is being said, and text that is never read as XML

    def say(self, text: str, cancelled: threading.Event):
        import comtypes.client
        comtypes.CoInitialize()
        try:
            voice = comtypes.client.CreateObject("SAPI.SpVoice", dynamic=True)
            try:
                voice.Speak(text, self.ASYNC | self.PLAIN)
            except comtypes.COMError:
                for what, missing in ((voice.GetAudioOutputs, "it has no speakers or headphones"), (voice.GetVoices, "Windows has no voice installed")):
                    if not what().Count:
                        raise NoSound(missing) from None
                raise
            end = time.monotonic() + 60
            while not voice.WaitUntilDone(20):
                if cancelled.is_set() or time.monotonic() > end:
                    voice.Speak("", self.ASYNC | self.PURGE)
                    break
            del voice
        finally:
            comtypes.CoUninitialize()


def voice_here():
    """What speaks on this computer, or None."""
    if sys.platform == "win32":
        return _Windows()
    if sys.platform == "darwin":
        return _Program("say", "-f", "-")
    found = next((p for p in ("espeak-ng", "espeak") if shutil.which(p)), None)
    return found and _Program(found, "--stdin")


class Speaker:
    ECHO_S = 0.4   # sound is still on its way for a moment, longer with wireless headphones
    PAUSE_S = 0.9  # between the parts of something long, so that "stop" can be heard
    WAIT_S = 10    # how long to wait for the person to finish what they are saying

    def __init__(self, voice=None):
        self.voice = voice or voice_here()
        self.hearing = lambda: False   # whether the person is speaking now
        self.on_trouble = lambda text: None
        self._talking, self._quiet_at = False, 0.0
        self._news, self._next, self._cancel = threading.Condition(), None, threading.Event()
        self._thread = None

    @property
    def speaking(self) -> bool:
        return self._talking or time.monotonic() < self._quiet_at

    def say(self, text: str):
        """Says this instead of anything that is still being said."""
        self.read([text])

    def read(self, parts: list[str], begun=lambda n: None):
        """Says these one after the other, with a pause to listen in between. begun(n) is told which one comes next, and
        at the end how many there were."""
        parts = [speakable(p) for p in parts]
        if not any(parts) or not self.voice:
            return
        with self._news:
            self._cancel.set()
            self._cancel = threading.Event()
            self._next = parts, begun, self._cancel
            if not self._thread:
                self._thread = threading.Thread(target=self._work, daemon=True)
                self._thread.start()
            self._news.notify()

    def hush(self):
        with self._news:
            self._cancel.set()
            self._next = None

    def _work(self):
        while True:
            with self._news:
                self._news.wait_for(lambda: self._next)
                (parts, begun, cancelled), self._next = self._next, None
            for n, text in enumerate(parts):
                begun(n)
                if n and cancelled.wait(self.ECHO_S + self.PAUSE_S) or text and not self._say_one(text, cancelled):
                    break
            else:
                begun(len(parts))

    def _say_one(self, text: str, cancelled: threading.Event) -> bool:
        """False if nothing more should be said."""
        end = time.monotonic() + self.WAIT_S
        while self.hearing() and time.monotonic() < end and not cancelled.wait(0.05):
            pass
        if cancelled.is_set() or self.hearing():
            return False
        self._talking, failed = True, True
        try:
            self.voice.say(text, cancelled)
            failed = False
        except NoSound as e:
            self.on_trouble(f"I can't speak on this computer, because {e}")
        except Exception as e:  # the errors of Windows' voices have no common type
            self.on_trouble(f"I can't speak on this computer: {e}")
        finally:
            self._quiet_at = time.monotonic() + self.ECHO_S
            self._talking = False
        return not cancelled.is_set() and not failed
