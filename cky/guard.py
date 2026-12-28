"""Nothing is heard, sent to Claude or done on the screen unless the system allows all we need, and the ways to stop us work."""
from . import NAME

KEYS = "the stop keys"


def what_to_do(gone: list[str], app: str, macos: tuple = ()) -> tuple[str, list[str]]:
    """What to tell the person, and the pages of System Settings to offer. app is what macOS lists us as."""
    again = f"quit {NAME} and open it again"
    if gone == [KEYS]:
        return f"{NAME} can't notice the keys that stop it, so it does nothing. Please {again}.", []
    # What macOS calls the permission to control other apps depends on its version.
    control = "System & App Protection Override" if macos >= (27, 3) else \
        "Device Control and Data Access" if macos >= (27,) else "Accessibility"
    names = [control if name == "Accessibility" else name for name in gone]
    text = [f"{NAME} does nothing until macOS allows {' and '.join(names)} for {app}. You find "
            f"{'these' if len(names) > 1 else 'it'} in System Settings > Privacy & Security."]
    if macos >= (27, 3) and control in names:
        text.append(f"In {control}, add {app} with + and follow the steps. It lets {app} read and control everything on your Mac.")
    else:
        text.append(f"If {app} is already on there, turn it off and on again.")
    if app != NAME:
        text.append(f"The access goes to everything you run in {app}, not only to {NAME}.")
    text.append(f"Then {again}.")
    return " ".join(text), ["Privacy & Security" if name == "Accessibility" and macos >= (27,) else name for name in gone]


class Guard:
    """check() is called at the start and then every second, always from the same thread.

    lacking(ask) lists the permissions that are missing. Only with ask does the system show its own question.
    Once something was lost, or the stop keys failed, only a fresh start of the app helps."""
    SCREEN_EVERY = 5  # checks: asking about the screen takes longer than the rest

    def __init__(self, hands, watcher, lacking, on_open, on_shut):
        self.hands, self.watcher, self.lacking = hands, watcher, lacking
        self.on_open, self.on_shut = on_open, on_shut
        self.open, self._over, self._told, self._checks = False, False, None, 0
        hands.shut = True
        hands.stoppable = watcher.works

    def check(self):
        if self._over:
            return
        first, self._checks = not self._checks, self._checks + 1
        gone = self.lacking(ask=first, screen=not self.open or self._checks % self.SCREEN_EVERY == 0)
        if not self.open and not gone:
            self.watcher.start()
        if not gone and not self.watcher.works():
            gone = [KEYS]
        if not gone:
            if not self.open:
                self.open, self.hands.shut = True, False
                self.on_open()
            return
        self._over = self.open or KEYS in gone
        self.open, self.hands.shut = False, True
        if gone != self._told:
            self._told = gone
            self.on_shut(gone)
