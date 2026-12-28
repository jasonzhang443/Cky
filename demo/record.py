"""Records the real app being used by voice, on a virtual Linux desktop. Run: python demo/record.py SCENE OUT.mp4

A synthetic voice is played into a virtual microphone, the app hears it the way it hears a person, and ffmpeg films
the screen and that microphone while the app works. In the scenes under ANSWERS, a stand-in gives Claude's answers.

Needs Xvfb, openbox, picom, hsetroot, xdotool, pulseaudio with the ALSA plugin, ffmpeg and Google Chrome.
Set PIPER (the piper program) and PIPER_VOICE (an .onnx voice) for a better voice than espeak-ng.
"""
import json
import math
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from Xlib import X, display
from Xlib.ext import shape

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from cky import NAME  # noqa: E402
from demo import claude  # noqa: E402

SIZE = "1280x800"
DISPLAY = os.environ.get("CKY_FILM_DISPLAY", ":21")
N = int(DISPLAY[1:])  # so that several scenes can be filmed at once, each on a display of its own
MIC, PORT = f"cky_mic{N}", 8100 + N
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")  # needs x11grab and pulse input
NOTE = "Real recording. Virtual Linux desktop, synthetic voice"
SCRIPTED = "Re-enacted on a virtual Linux desktop with real answers of Claude from a test on a Mac. Synthetic voice"
SITE = f"http://localhost:{PORT}/"  # demo/site, made for filming, so it never changes

# Each scene: the page to open, then what to say and the seconds to wait afterwards. A place such as (300, 200)
# is where the person's own mouse clicks.
SCENES = {
    "voice": ("index.html", [
        ("Scroll down.", 1.5), ("Go to the top.", 1.5), ("Click search walks.", 1.4), ("Type cliffs.", 1.4), ("Press enter.", 1.8),
        ("Click lighthouse trail.", 2.2), ("Go back.", 2.0)]),
    "task": ("index.html", [
        ("Book the lighthouse trail for two people on Saturday.", 11.5), ("Approve.", 8.0)]),
    "pictures": ("pictures.html", [("What's in this photo?", 7.5), ("Which month was the busiest?", 5.5)]),
    "watch": ("camera.html?6", [("Tell me when you see a boat.", 10.0)]),
    "dictate": ("notes.html", [
        ("Start dictating.", 1.8), ("Dinner is on Friday at seven.", 2.2), ("New line.", 1.6), ("Please bring a dessert.", 2.4),
        ("Scratch that.", 2.0), ("Please bring a friend.", 2.4), ("Stop dictating.", 2.4)]),
    "undo": ("notes.html", [
        ("Type packing list.", 2.0), ("Select all.", 1.4), ("Press control B.", 1.8), ("Undo that.", 2.2)]),
    "pointer": ("index.html", [
        ("Make your cursor bigger.", 1.8), ("Make your cursor a star.", 1.8), ("Make your cursor blue with pink highlights.", 2.0),
        ("Give your cursor sparkles.", 1.8), ("Click search walks.", 1.8), ("Make your cursor a heart.", 1.8), ("Make your cursor normal.", 2.2)]),
    "bar": ("index.html", [
        ("Cky, dark mode.", 2.0), ("Make your highlights green.", 2.0), ("Make yourself 60% transparent.", 2.4), ("Make yourself solid.", 1.8),
        ("Make yourself normal.", 2.0)]),
    "teach": ("day.html", [
        ("When I say good morning, click kitchen lights and click coffee machine.", 3.0), ("Good morning.", 3.6)]),
    "settings": ("index.html", [
        ("Open your settings.", 1.8), ((60, 165), 1.4), ((501, 343), 1.4), ((341, 450), 1.4), ((541, 598), 1.6), ("Close your settings.", 1.6),
        ("Click search walks.", 2.2)]),
}
CROP = {"bar": "crop=800:500:480:0,", **dict.fromkeys(("dictate", "undo", "teach"), "crop=1280:600:0:0,")}  # the part to show, where that is not the whole screen
# What the stand-in for Claude answers, see demo/claude.py. The words, the steps and roughly the times are those of
# Claude Sonnet 5.6 with low thinking, from a test on a Mac with the same pages.
ANSWERS = {
    "task": [(0.9, "act", {"steps": ["click Lighthouse trail"]}),
             (2.0, "act", {"steps": ["click Saturday", "click Two people"]}),
             (1.6, "ask_approval", {"summary": 'Book the Lighthouse trail (Bayside Walks) for two people on Saturday by pressing "Book it". No price is shown on the screen.'}),
             (0.7, "act", {"steps": ["click Book it"]}),
             (1.4, "text", 'You\'re booked: the Lighthouse trail for two people on Saturday, and the page says "See you on Saturday!"')],
    "pictures": [(1.7, "text", "It's a view of Earth, partly lit, rising in a black sky above the Moon's gray, cratered horizon. "
                               'It looks like the famous "Earthrise" photo taken from Apollo 8 in 1968.'),
                 (0.8, "text", 'July was the busiest month, with the tallest bar on the "Visitors this year" chart, followed by August.')],
    "watch": [(1.4, "see", {"area": [90, 90, 1190, 620], "seconds": 10, "until": "change"}),
              (1.2, "text", "Boat! A sailboat with an orange sail is just coming into view from the left side of the harbor camera.")],
}


class Desk:
    """The virtual desktop, its microphone and everything started on it."""

    def __init__(self):
        self.started, self.home = [], Path(tempfile.mkdtemp(prefix="cky-demo-"))
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC", "CLAUDE"))}, "DISPLAY": DISPLAY, "APPDATA": str(self.home / "config"),
                    "PYTHONPATH": str(ROOT), "PULSE_SOURCE": f"{MIC}.monitor", "BROWSER": "google-chrome"}
        self.start("Xvfb", DISPLAY, "-screen", "0", SIZE + "x24")
        time.sleep(1.5)
        rules = self.home / "openbox.xml"  # no window frames
        rules.write_text('<openbox_config xmlns="http://openbox.org/3.4/rc"><applications><application class="*"><decor>no</decor>'
                         '</application></applications></openbox_config>')
        self.start("openbox", "--config-file", str(rules))
        looks = self.home / "picom.conf"
        looks.write_text('backend = "xrender"; shadow = true; shadow-radius = 26; shadow-opacity = 0.35; shadow-offset-x = -26; shadow-offset-y = -16;'
                         ' shadow-exclude = [ "class_g != \'Google-chrome\'" ]; shadow-ignore-shaped = false;')
        self.start("picom", "--config", str(looks))
        time.sleep(0.5)
        subprocess.run(["hsetroot", "-add", "#ff9d6b", "-add", "#a06bff", "-add", "#3c2a8c", "-gradient", "140"], env=self.env, check=False)
        if subprocess.run(["pactl", "info"], capture_output=True).returncode:
            subprocess.run(["pulseaudio", "-D", "--exit-idle-time=-1"], capture_output=True)
            time.sleep(1)
        if MIC not in subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True).stdout:
            subprocess.run(["pactl", "load-module", "module-null-sink", f"sink_name={MIC}"], check=True, capture_output=True)

    def start(self, *command, **more):
        p = subprocess.Popen(command, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more)
        self.started.append(p)
        return p

    def open(self, page):
        self.start("google-chrome", "--no-sandbox", "--test-type", "--no-first-run", "--no-default-browser-check", "--disable-sync",
                   "--disable-infobars", f"--user-data-dir={self.home / 'chrome'}", "--window-position=40,28", "--window-size=1200,744",
                   f"--app={SITE}{page}")
        time.sleep(8)
        self.round_corners(16)

    def round_corners(self, radius):
        """As windows look on a Mac and on Windows 11."""
        d = display.Display(DISPLAY)
        for w in d.screen().root.query_tree().children:
            size = w.get_geometry()
            if size.width < 1000 or w.get_attributes().map_state != X.IsViewable:
                continue
            wide, tall, rows = size.width, size.height, []
            for y in range(radius):
                cut = round(radius - math.sqrt(radius ** 2 - (radius - y - 0.5) ** 2))
                rows += [(cut + 1, y + 1, wide - 2 * cut - 2, 1), (cut + 1, tall - 2 - y, wide - 2 * cut - 2, 1)]
            w.shape_rectangles(shape.SO.Set, shape.SK.Bounding, X.Unsorted, 0, 0, [(1, radius + 1, wide - 2, tall - 2 * radius - 2), *rows])
        d.sync()

    def do(self, *args):
        subprocess.run(["xdotool", *args], env=self.env, check=True)

    def point(self, x, y, press=True):
        """The person's own mouse, moved by hand, as it were."""
        at = subprocess.run(["xdotool", "getmouselocation", "--shell"], env=self.env, capture_output=True, text=True).stdout
        x0, y0 = (int(line.split("=")[1]) for line in at.splitlines()[:2])
        for i in range(1, 31):
            part = (1 - math.cos(math.pi * i / 30)) / 2
            self.do("mousemove", str(round(x0 + (x - x0) * part)), str(round(y0 + (y - y0) * part)))
            time.sleep(0.014)
        if press:
            self.do("click", "1")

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
    page, script = SCENES[scene]
    desk = Desk()
    try:
        sounds = voices([t for t, _ in script if isinstance(t, str)] + ["Go to the top."], desk.home)
        began = []  # when filming started

        class Site(SimpleHTTPRequestHandler):
            def __init__(self, *a):
                super().__init__(*a, directory=str(ROOT / "demo" / "site"))

            def do_GET(self):
                if self.path != "/filmed":
                    return super().do_GET()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(f"{time.monotonic() - began[0] if began else 0:.2f}".encode())

            def log_message(self, *_):
                pass

        threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", PORT), Site).serve_forever, daemon=True).start()
        desk.open(page)
        config = desk.home / "config" / NAME
        config.mkdir(parents=True)
        (config / "settings.json").write_text(json.dumps({  # the pointer Mac and Windows show, and "yes" to the question about pictures
            "own_pointer": True, "pictures_agreed": True, "use_api_key": True}))
        claude.serve(ANSWERS.get(scene, []), PORT + 100, lambda: began)
        desk.env |= {"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT + 100}", "ANTHROPIC_API_KEY": secrets.token_hex(8),
                     "NO_PROXY": "127.0.0.1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
        if scene != "bar":
            (config / "look.json").write_text('{"scale": 1.2}')  # easier to read in a small picture
        speech = Path.home() / ".cache" / NAME / "speech"  # keep the speech model between runs
        speech.mkdir(parents=True, exist_ok=True)
        (config / "speech").symlink_to(speech)
        app = desk.start(sys.executable, "-m", "cky")
        log = config / "timings.jsonl"

        def done(stage, seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end and not (log.exists() and stage in log.read_text()):
                time.sleep(0.2)
            return log.exists() and stage in log.read_text()

        done("connect", 40)
        time.sleep(4)
        desk.do("mousemove", "1262", "520")
        for _ in range(3):  # one command before filming, so that the speech model is loaded
            desk.do("key", "ctrl+alt+space")
            time.sleep(3)
            subprocess.run(["paplay", f"--device={MIC}", str(sounds["Go to the top."])], check=True)
            if done("transcribe", 8):
                break
        else:
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "x11grab", "-video_size", SIZE, "-i", DISPLAY, "-frames:v", "1", "/tmp/failed.png"])
            print(log.read_text())
            raise SystemExit("Cky did not hear the first command.")
        time.sleep(3)
        raw = desk.home / "raw.mkv"
        camera = desk.start(FFMPEG, "-y", "-f", "x11grab", "-framerate", "30", "-draw_mouse", "1" if scene == "settings" else "0", "-video_size", SIZE, "-i", DISPLAY,
                            "-f", "pulse", "-i", f"{MIC}.monitor", "-c:v", "libx264", "-preset", "ultrafast",
                            "-qp", "12", "-c:a", "pcm_s16le", str(raw), stdin=subprocess.PIPE)
        time.sleep(0.8)
        began.append(time.monotonic())
        for text, pause in script:
            if isinstance(text, tuple):
                desk.point(*text)
                time.sleep(pause)
                continue
            subprocess.run(["paplay", f"--device={MIC}", str(sounds[text])], check=True)
            time.sleep(pause)
        if app.poll() is not None:
            raise SystemExit("The app closed while filming.")
        camera.communicate(b"q", timeout=20)
        style = "fontsize=15:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=6:x=12:y=h-30"
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(raw), "-vf",
                        f"{CROP.get(scene, '')}scale=1280:-2:flags=lanczos,drawtext=text='{SCRIPTED if scene in ANSWERS else NOTE}':{style}", "-c:v", "libx264", "-crf", "24", "-preset",
                        "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-map_metadata", "-1",
                        "-movflags", "+faststart", str(out)], check=True)
        if log.exists():
            rows = [json.loads(line) for line in log.read_text().splitlines()]
            print("timings", [(r["stage"], r["ms"]) for r in rows])
    finally:
        desk.close()


if __name__ == "__main__":
    film(sys.argv[1], Path(sys.argv[2]).resolve())
