"""The computer's own volume, battery, lock and dark mode, and what it is, without Claude: "Set the volume to 30",
"How much battery is left?", "Lock the screen", "Turn on dark mode", "Am I online?", "What computer is this?"."""
import platform
import re
import subprocess
import sys
import threading
import time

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

_MODE = r"(?P<a>dark|light|night) (?:mode|theme)"
DARK = re.compile(rf"(?:(?:turn|switch|go|change|set)(?: (?:(?:the|my|this) )?(?:computer|screen|pc|mac|macbook|laptop|windows|everything))?(?: (?P<on>on|off|to|into|back to))?(?: the)? |use |enable |(?P<no>disable |stop using ))?{_MODE}(?: (?P<late>on|off))?")
ONLINE = re.compile(r"(?:am i|are we|is (?:this|the|my) (?:computer|mac|pc|laptop)) (?:online|offline|connected(?: to the internet)?)|is (?:the|my) (?:internet|wifi|wi fi|connection) (?:working|down|on|up|ok)|do i have (?:an )?internet(?: connection)?|(?:check|test) (?:the|my) (?:internet|connection|internet connection)")
ABOUT = re.compile(r"(?:what|which) (?:kind of |sort of )?(?:computer|mac|macbook|pc|laptop) (?:is this|do i have|am i (?:on|using))|(?:what|which) version of (?:windows|macos|mac os) (?:is this|do i have|am i (?:on|using|running))|(?:what|which) (?:windows|macos|mac os)(?: version)? (?:is this|do i have|am i (?:on|using|running))"
                   r"|how much (?:memory|ram) (?:do i have|does (?:this|my) (?:computer|mac|macbook|pc|laptop) have|is there)")
HOW_LONG = re.compile(r"how long has (?:this|the|my) (?:computer|mac|macbook|pc|laptop) been (?:on|running|up)|when did i (?:last )?(?:restart|start) (?:this|the|my) (?:computer|mac|macbook|pc|laptop)(?: last)?|whats my uptime|uptime")


class Mac:
    @staticmethod
    def _look():
        """The part of macOS that System Settings uses for this. It needs no permission, unlike asking by a script."""
        import ctypes
        return ctypes.CDLL("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight")

    def dark(self) -> bool:
        import ctypes
        ask = self._look().SLSGetAppearanceThemeLegacy
        ask.restype = ctypes.c_bool
        return ask()

    def set_dark(self, on: bool):
        import ctypes
        tell = self._look().SLSSetAppearanceThemeLegacy
        tell.argtypes, tell.restype = [ctypes.c_bool], None
        tell(on)

    @staticmethod
    def _kernel(name: str) -> str:
        return subprocess.run(["/usr/sbin/sysctl", "-n", name], capture_output=True, text=True, timeout=5).stdout.strip()

    def about(self) -> tuple[str, str, int]:
        """The system, the processor, and the bytes of memory."""
        return "macOS " + subprocess.run(["/usr/bin/sw_vers", "-productVersion"], capture_output=True, text=True, timeout=5).stdout.strip(), self._kernel("machdep.cpu.brand_string"), int(self._kernel("hw.memsize") or 0)

    def on_for(self) -> float:
        return time.time() - int(re.search(r"sec = (\d+)", self._kernel("kern.boottime"))[1])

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
    COLORS = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"

    def dark(self) -> bool:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.COLORS) as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        except FileNotFoundError:  # never changed
            return False

    def set_dark(self, on: bool):
        import ctypes
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.COLORS) as key:
            for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
                winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(not on))
        # Tells all windows, but waits for none of them that hangs: HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG.
        tell = ctypes.WinDLL("user32").SendMessageTimeoutW
        tell.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
        tell(0xFFFF, 0x1A, 0, "ImmersiveColorSet", 2, 100, None)

    def about(self) -> tuple[str, str, int]:
        import ctypes
        import winreg

        class Memory(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong), *((n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e"))]
        now = Memory(size=ctypes.sizeof(Memory))
        ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(now))
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                chip = " ".join(winreg.QueryValueEx(key, "ProcessorNameString")[0].split())
        except OSError:
            chip = ""
        return f"Windows {platform.release()}", chip, now.total

    def on_for(self) -> float:
        import ctypes
        ticks = ctypes.WinDLL("kernel32").GetTickCount64
        ticks.restype = ctypes.c_ulonglong
        return ticks() / 1000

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
    if m := DARK.fullmatch(text):
        on = (m["a"] != "light") != (m["on"] == "off" or m["late"] == "off" or bool(m["no"]))
        return [{"do": "dark", "on": on}]
    return [{"do": "lock"}] if LOCK.fullmatch(text) else None


def carry_out(step: dict, hands, system=None):
    system = system or here()
    if step["do"] == "lock":
        return system.lock(hands)
    if step["do"] == "dark":
        try:
            step["was"] = system.dark()
            system.set_dark(step["on"])
        except (OSError, AttributeError) as e:
            raise ValueError("this computer did not let me change that") from e
        return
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


def reached(addresses, seconds: float = 3) -> list[bool]:
    """Which of these answer, asked all at once. Any answer counts, also a refusal."""
    import urllib.error
    import urllib.request
    got = [False] * len(addresses)

    def ask(i):
        try:
            urllib.request.urlopen(urllib.request.Request(addresses[i], method="HEAD"), timeout=seconds).close()
            got[i] = True
        except urllib.error.HTTPError:
            got[i] = True
        except Exception:
            pass
    asking = [threading.Thread(target=ask, args=(i,), daemon=True) for i in range(len(addresses))]
    for one in asking:
        one.start()
    end = time.monotonic() + seconds
    for one in asking:
        one.join(max(0, end - time.monotonic()))
    return got


def online() -> str:
    claude, other = reached(("https://api.anthropic.com/", "https://www.google.com/generate_204"))
    if claude:
        return "You're online, and I can reach Claude."
    return "You're online, but I can't reach Claude right now." if other else "I can't reach the internet, so this computer seems to be offline."


def lasted(seconds: float) -> str:
    minutes = int(seconds // 60)
    parts = [(minutes // 1440, "day"), (minutes // 60 % 24, "hour"), (minutes % 60, "minute")]
    parts = [f"{n} {word}{'s' * (n != 1)}" for n, word in parts if n][:2]
    return " and ".join(parts) or "less than a minute"


def said(text: str, system=None) -> str | None:
    """Answers a question about the computer: volume, battery, internet, what it is, and since when it is on."""
    text = plain(FILLER.sub("", CALLED.sub("", text.strip()))).removesuffix(" please")
    system = system or here()
    try:
        if HOW_LOUD.fullmatch(text):
            level, muted = system.sound()
            return f"The volume is at {level}%{', but the sound is muted' if muted else ''}."
        if HOW_FULL.fullmatch(text):
            now = system.battery()
            return f"The battery is at {now[0]}%, {'plugged in' if now[1] else 'and not plugged in'}." if now else "This computer has no battery that I can see."
        if ONLINE.fullmatch(text):
            return online()
        if ABOUT.fullmatch(text):
            name, chip, memory = system.about()
            return f"This computer runs {name}{f', has the processor {chip}' if chip else ''} and has {round(memory / 2 ** 30)} GB of memory."
        if HOW_LONG.fullmatch(text):
            return f"This computer was last started {lasted(system.on_for())} ago."
    except (ValueError, TypeError, OSError, subprocess.SubprocessError) as e:
        return f"I can't tell: {e}."
    return None
