"""The computer's own volume, battery and lock, without Claude: "Set the volume to 30", "How much battery is left?",
"Lock the screen"."""
import re
import subprocess
import sys

from .commands import CALLED, FILLER, plain

TENS = {word: 10 * n for n, word in enumerate("zero ten twenty thirty forty fifty sixty seventy eighty ninety hundred".split())}
LEVELS = {**TENS, "half": 50, "halfway": 50, "a quarter": 25, "a hundred": 100, "one hundred": 100, "full": 100, "max": 100, "maximum": 100, "the maximum": 100,
          "the max": 100, "the minimum": 0, "minimum": 0}
_N = rf"(?P<n>\d{{1,3}}|{'|'.join(sorted(LEVELS, key=len, reverse=True))})(?: ?per ?cent)?(?: volume)?"
_SOUND = r"(?:the |my )?(?:volume|sound)(?: level)?"
SET = re.compile(rf"(?:(?:set|turn|put|change|bring|raise|lower) )?{_SOUND}(?: (?:up|down))?(?: (?:to|at|on))? {_N}"
                 rf"|(?:turn|bring) (?:up|down) {_SOUND} to (?P<n2>\d{{1,3}})(?: ?per ?cent)?|(?P<n3>half|full|max|maximum) volume")
MUTE = re.compile(r"(?P<un>un)?mute(?: (?:it|that|(?:the )?(?:sound|volume|audio|computer)))?|(?P<off>turn (?:off the sound|the sound off))|(?P<on>turn (?:on the sound|the sound on))")
LOCK = re.compile(r"lock (?:(?:the|my|this) )?(?:computer|screen|pc|mac|macbook|laptop)")
HOW_LOUD = re.compile(r"(?:whats|what is) (?:the |my )?(?:volume|sound level)(?: (?:at|set to|level))?|how loud is (?:it|the sound|the volume)|how high is the volume")
HOW_FULL = re.compile(r"(?:how much|whats|what is|hows|how is)(?: (?:the|my))? battery(?: (?:level|life|percentage|charge|status))?(?: (?:do i have|is|have i got))?(?: ?left)?(?: do i have)?"
                      r"|how full is (?:the|my) battery|(?:my )?battery (?:level|status)|is (?:the|my) (?:battery|laptop|computer|mac|macbook) charging")


class Mac:
    @staticmethod
    def _ask(script: str) -> str:
        done = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=5)
        if done.returncode:
            raise ValueError("macOS did not change the sound")
        return done.stdout.strip()

    def sound(self) -> tuple[int, bool]:
        level, _, muted = self._ask("set s to get volume settings\n(output volume of s as text) & \" \" & (output muted of s as text)").rpartition(" ")
        if not level.isdigit():
            raise ValueError("the speaker or screen in use has its own volume, which can't be set from here")
        return int(level), muted == "true"

    def set_level(self, level: int):
        self._ask(f"set volume output volume {int(level)}")

    def set_mute(self, on: bool):
        self._ask(f"set volume output muted {'true' if on else 'false'}")

    def lock(self, hands):
        hands.press("ctrl+cmd+q", 1)

    def battery(self) -> tuple[int, bool] | None:
        told = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"(\d{1,3})%", told)
        return (int(m[1]), "AC Power" in told) if m else None


class Windows:
    @staticmethod
    def _speaker():
        import ctypes
        from ctypes import wintypes

        import comtypes
        from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

        def rest(*names):  # calls that are not used, but have their place in the list
            return [COMMETHOD([], HRESULT, n) for n in names]

        class Device(IUnknown):
            _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
            _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], ctypes.POINTER(GUID)), (["in"], wintypes.DWORD), (["in"], ctypes.c_void_p),
                                   (["out"], ctypes.POINTER(ctypes.POINTER(IUnknown))))]

        class Devices(IUnknown):
            _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
            _methods_ = [*rest("EnumAudioEndpoints"), COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], ctypes.c_int), (["in"], ctypes.c_int),
                                                                (["out"], ctypes.POINTER(ctypes.POINTER(Device))))]

        class Volume(IUnknown):
            _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
            _methods_ = [*rest("Register", "Unregister", "ChannelCount", "SetLevel"),
                         COMMETHOD([], HRESULT, "SetScalar", (["in"], ctypes.c_float), (["in"], ctypes.c_void_p)), *rest("GetLevel"),
                         COMMETHOD([], HRESULT, "GetScalar", (["out"], ctypes.POINTER(ctypes.c_float))),
                         *rest("SetChannel", "SetChannelScalar", "GetChannel", "GetChannelScalar"),
                         COMMETHOD([], HRESULT, "SetMute", (["in"], wintypes.BOOL), (["in"], ctypes.c_void_p)),
                         COMMETHOD([], HRESULT, "GetMute", (["out"], ctypes.POINTER(wintypes.BOOL)))]
        comtypes.CoInitialize()
        try:
            devices = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), interface=Devices, clsctx=comtypes.CLSCTX_ALL)
            found = devices.GetDefaultAudioEndpoint(0, 1).Activate(Volume._iid_, comtypes.CLSCTX_ALL, None)
            return found.QueryInterface(Volume)
        except comtypes.COMError as e:
            raise ValueError("Windows has no speaker to set the volume of") from e

    @staticmethod
    def _call(act, *args):
        from comtypes import COMError
        try:
            return act(*args)
        except COMError as e:
            raise ValueError("this speaker does not let its volume be set") from e

    def sound(self) -> tuple[int, bool]:
        speaker = self._speaker()
        return round(self._call(speaker.GetScalar) * 100), bool(self._call(speaker.GetMute))

    def set_level(self, level: int):
        self._call(self._speaker().SetScalar, level / 100, None)

    def set_mute(self, on: bool):
        self._call(self._speaker().SetMute, on, None)

    def lock(self, hands):
        import ctypes
        if not ctypes.WinDLL("user32").LockWorkStation():
            raise ValueError("Windows did not lock the screen")

    def battery(self) -> tuple[int, bool] | None:
        import ctypes

        class Power(ctypes.Structure):
            _fields_ = [("plugged", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                        ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]
        now = Power()
        if not ctypes.WinDLL("kernel32").GetSystemPowerStatus(ctypes.byref(now)) or now.flag & 128 or now.percent > 100:
            return None
        return now.percent, now.plugged == 1


class Neither:
    """Any other system."""

    def __getattr__(self, name):
        raise ValueError("this works on Windows and on a Mac only")


def here():
    return Windows() if sys.platform == "win32" else Mac() if sys.platform == "darwin" else Neither()


def steps(text: str) -> list[dict] | None:
    """What to do for these words, or None when they are about something else."""
    text = plain(FILLER.sub("", CALLED.sub("", text.strip()))).removesuffix(" please")
    if m := SET.fullmatch(text):
        said = m["n"] or m["n2"] or m["n3"]
        level = int(said) if said.isdigit() else LEVELS[said]
        return [{"do": "volume", "level": level}] if level <= 100 else None
    if m := MUTE.fullmatch(text):
        return [{"do": "mute", "on": not (m["un"] or m["on"])}]
    return [{"do": "lock"}] if LOCK.fullmatch(text) else None


def carry_out(step: dict, hands, system=None):
    system = system or here()
    if step["do"] == "lock":
        return system.lock(hands)
    if step["do"] == "mute":
        try:
            step["was"] = system.sound()[1]
            system.set_mute(step["on"])
        except (ValueError, OSError, subprocess.SubprocessError):
            hands.press("mute", 1)  # the key can only switch over, but works with every speaker
        return
    step["was"], muted = system.sound()
    system.set_level(max(0, min(100, int(step["level"]))))
    if muted and step["level"]:
        system.set_mute(False)  # or it would stay silent


def said(text: str, system=None) -> str | None:
    """Answers a question about the volume or the battery."""
    text = plain(FILLER.sub("", CALLED.sub("", text.strip()))).removesuffix(" please")
    system = system or here()
    try:
        if HOW_LOUD.fullmatch(text):
            level, muted = system.sound()
            return f"The volume is at {level}%{', but the sound is muted' if muted else ''}."
        if HOW_FULL.fullmatch(text):
            now = system.battery()
            return f"The battery is at {now[0]}%, {'plugged in' if now[1] else 'and not plugged in'}." if now else "This computer has no battery that I can see."
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        return f"I can't tell: {e}."
    return None
