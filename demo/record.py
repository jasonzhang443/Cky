"""Records the real app being used by voice, on a virtual Linux desktop. Run: python demo/record.py SCENE OUT.mp4

Nothing is staged inside the app. A synthetic voice is played into a virtual microphone, the app hears it the
way it hears a person, and ffmpeg films the screen and that microphone while the app works.

Needs Xvfb, openbox, picom, xdotool, pulseaudio with the ALSA plugin, ffmpeg, Google Chrome and LibreOffice.
Set PIPER (the piper program) and PIPER_VOICE (an .onnx voice) for a better voice than espeak-ng.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from cky import NAME  # noqa: E402

SIZE = "1600x900"
DISPLAY = ":21"
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")  # needs x11grab and pulse input
NOTE = "Real recording - virtual Linux desktop, synthetic voice"

# Each scene: what to open first, then (what to say, seconds to wait afterwards).
SITE = "http://localhost:8123/index.html"  # demo/site, made for filming, so it never changes
SCENES = {
    "browser": (["chrome", SITE], [
        ("Scroll down a lot.", 1.8), ("Go to the top.", 1.8), ("Click search walks.", 1.6), ("Type lighthouse.", 1.6),
        ("Press enter.", 2.4), ("Click reserve a spot.", 2.4), ("Go back.", 2.6)]),
    "writer": (["writer"], [
        ("Type meeting notes for Friday.", 2.2), ("Press enter twice.", 1.6),
        ("Type please bring your notes to the meeting.", 2.6), ("Select all.", 1.6), ("Press control B.", 1.8),
        ("Undo that.", 1.8), ("Delete the last word.", 2.2)]),
    "cursor": (["chrome", SITE], [
        ("Make your cursor bigger.", 2.0), ("Make your cursor a star.", 2.0),
        ("Make your cursor blue with pink highlights.", 2.2), ("Give your cursor sparkles.", 2.0),
        ("Change your click effect to sparks.", 2.0), ("Click search walks.", 2.2), ("Make your cursor normal.", 2.4),
        ("Click search walks.", 2.4)]),
    "look": (["chrome", SITE], [
        ("Make yourself bigger.", 2.0), ("Cky, dark mode.", 2.2), ("Make yourself 90% transparent.", 2.6),
        ("Make yourself solid.", 2.0), ("Make your highlights green.", 2.0), ("Make yourself normal.", 2.2)]),
}


class Desk:
    """The virtual desktop, its microphone and everything started on it."""

    def __init__(self):
        self.started, self.home = [], Path(tempfile.mkdtemp(prefix="cky-demo-"))
        self.env = {**os.environ, "DISPLAY": DISPLAY, "APPDATA": str(self.home / "config"),
                    "PYTHONPATH": str(ROOT), "BROWSER": "google-chrome"}
        self.start("Xvfb", DISPLAY, "-screen", "0", SIZE + "x24")
        time.sleep(1.5)
        self.start("openbox")
        self.start("picom", "--backend", "xrender", "--config", "/dev/null")  # for see-through windows
        time.sleep(0.5)
        subprocess.run(["hsetroot", "-solid", "#dfe8ea"], env=self.env, check=False)
        if subprocess.run(["pactl", "info"], capture_output=True).returncode:
            subprocess.run(["pulseaudio", "-D", "--exit-idle-time=-1"], capture_output=True)
            time.sleep(1)
        if "cky_mic" not in subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True).stdout:
            subprocess.run(["pactl", "load-module", "module-null-sink", "sink_name=cky_mic"], check=True, capture_output=True)
        subprocess.run(["pactl", "set-default-source", "cky_mic.monitor"], check=True)

    def start(self, *command, **more):
        p = subprocess.Popen(command, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more)
        self.started.append(p)
        return p

    def open(self, what, *args):
        if what == "chrome":
            chrome = ["google-chrome", "--no-sandbox", "--test-type", "--no-first-run", "--no-default-browser-check",
                      "--disable-sync", "--disable-infobars", f"--user-data-dir={self.home / 'chrome'}", "--window-position=0,0",
                      f"--window-size={SIZE.replace('x', ',')}"]
            proxy = os.environ.get("HTTPS_PROXY")
            if proxy:
                chrome += [f"--proxy-server={proxy}", "--proxy-bypass-list=localhost"]
            self.start(*chrome, *args)
        else:
            self.start("soffice", f"-env:UserInstallation=file://{self.home}/office", "--norestore", "--nologo", "--writer")

    def do(self, *args):
        subprocess.run(["xdotool", *args], env=self.env, check=True)

    def close(self):
        for p in reversed(self.started):
            p.terminate()
        for p in self.started:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        shutil.rmtree(self.home, ignore_errors=True)


def voices(lines, folder) -> dict:
    """One sound file per line, made before filming starts."""
    out = {}
    for n, text in enumerate(dict.fromkeys(t for t in lines)):
        out[text] = folder / f"{n}.wav"
        if os.environ.get("PIPER"):
            subprocess.run([os.environ["PIPER"], "-m", os.environ["PIPER_VOICE"], "-f", str(out[text]),
                            "--noise-scale", "0", "--noise-w-scale", "0"],
                           input=text, text=True, check=True, capture_output=True)
        else:
            subprocess.run(["espeak-ng", "-v", "en-us", "-s", "150", "-w", str(out[text]), text], check=True)
    return out


def film(scene: str, out: Path):
    first, script = SCENES[scene]
    desk = Desk()
    try:
        sounds = voices([t for t, _ in script], desk.home)
        desk.start(sys.executable, "-m", "http.server", "8123", "--bind", "127.0.0.1", "-d", str(ROOT / "demo" / "site"))
        desk.open(*first)
        time.sleep(9)
        config = desk.home / "config" / NAME
        config.mkdir(parents=True)
        (config / "settings.json").write_text('{"own_pointer": true}')  # the pointer Mac and Windows show
        speech = Path.home() / ".cache" / NAME / "speech"  # keep the speech model between runs
        speech.mkdir(parents=True, exist_ok=True)
        (config / "speech").symlink_to(speech)
        app = desk.start(sys.executable, "-m", "cky")
        time.sleep(9)
        desk.do("mousemove", "800", "480")
        desk.do("key", "ctrl+alt+space")
        time.sleep(2.5)
        raw = desk.home / "raw.mkv"
        camera = desk.start(FFMPEG, "-y", "-f", "x11grab", "-framerate", "30", "-video_size", SIZE, "-i", DISPLAY,
                            "-f", "pulse", "-i", "cky_mic.monitor", "-c:v", "libx264", "-preset", "ultrafast",
                            "-qp", "12", "-c:a", "pcm_s16le", str(raw), stdin=subprocess.PIPE)
        time.sleep(1.5)
        for text, pause in script:
            subprocess.run(["paplay", "--device=cky_mic", str(sounds[text])], check=True)
            time.sleep(pause)
        if app.poll() is not None:
            raise SystemExit("The app closed while filming.")
        camera.communicate(b"q", timeout=20)
        style = "fontsize=20:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=8:x=16:y=h-44"
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(raw), "-vf",
                        f"drawtext=text='{NOTE}':{style},scale=1280:-2", "-c:v", "libx264", "-crf", "24", "-preset",
                        "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-map_metadata", "-1",
                        "-movflags", "+faststart", str(out)], check=True)
        log = config / "timings.jsonl"
        if log.exists():
            rows = [json.loads(line) for line in log.read_text().splitlines()]
            print("timings", [(r["stage"], r["ms"]) for r in rows])
    finally:
        desk.close()


if __name__ == "__main__":
    film(sys.argv[1], Path(sys.argv[2]).resolve())
