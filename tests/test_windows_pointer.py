"""The Windows pointer against stand-ins. tests/wine/wine_pointer.py runs its window calls for real, under Wine."""
import sys
import time
from types import SimpleNamespace as NS

import pytest
from pynput import keyboard

from cky.hands import Watcher
from cky.windows_pointer import EXPAND, INVOKE, SELECT, TOGGLE, Pointer


class Refused(Exception):
    hresult = -1


class TooSlow(Refused):
    hresult = -2146233083


class Control:
    def __init__(self, kind, ways=(), parent=None, enabled=True, state=0, fails=None):
        self.CurrentControlType, self.ways, self.parent = kind, ways, parent
        self.CurrentIsEnabled, self.CurrentExpandCollapseState = enabled, state
        self.fails, self.log, self.CurrentHasKeyboardFocus = fails, [], False

    def GetCurrentPattern(self, way):
        return self if way in self.ways else None

    def QueryInterface(self, _):
        return self

    def SetFocus(self):
        self.CurrentHasKeyboardFocus = True

    def __getattr__(self, name):
        if name not in ("Invoke", "Toggle", "Select", "Expand", "Collapse"):
            raise AttributeError(name)

        def act():
            self.log.append(name)
            if self.fails:
                raise self.fails
        return act


def pointer(control=None, windows=None, at=1, front=1):
    """windows: number -> (process, title length)."""
    windows = windows or {1: (10, 5)}
    p = Pointer.__new__(Pointer)
    p.window, p._front, p.person_at, p.posted = 1, 1, 0.0, []
    p.user32 = NS(WindowFromPoint=lambda point: at, GetAncestor=lambda w, _: w, GetForegroundWindow=lambda: front,
                  GetWindowTextLengthW=lambda w: windows[w][1], GetWindowLongW=lambda *a: 0,
                  PostMessageW=lambda *a: p.posted.append(a) or 1)
    p._process, p._showing = lambda w: windows[w][0], lambda w: w in windows
    api = NS(**{f"IUIAutomation{n}Pattern": 0 for n in ("Invoke", "Toggle", "SelectionItem", "ExpandCollapse")})
    uia = NS(ElementFromPoint=lambda point: control, ControlViewWalker=NS(GetParentElement=lambda e: e.parent))
    p._automation = lambda: NS(uia=uia, api=api, error=Refused)
    return p


@pytest.mark.parametrize("control, did", [
    (Control(50000, (INVOKE,)), "Invoke"), (Control(50002, (TOGGLE,)), "Toggle"), (Control(50019, (SELECT,)), "Select"),
    (Control(50003, (EXPAND,)), "Expand"), (Control(50003, (EXPAND,), state=1), "Collapse"),
    (Control(50011, (EXPAND, INVOKE), state=3), "Invoke"), (Control(50000, (INVOKE,), fails=TooSlow()), "Invoke")])
def test_a_control_is_asked_to_act_once(control, did):
    assert pointer(control).click(5, 5) and control.log == [did]


def test_text_inside_a_button_presses_the_button():
    button = Control(50000, (INVOKE,))
    assert pointer(Control(50020, parent=button)).click(5, 5) and button.log == ["Invoke"]


def test_other_things_are_left_to_a_real_click():
    row = Control(50007, (INVOKE, SELECT))
    assert not pointer(row).click(5, 5) and not pointer(Control(50020, parent=row)).click(5, 5) and row.log == []
    button = Control(50000, (INVOKE,))
    p = pointer(button)
    assert not p.click(5, 5, "right") and not p.click(5, 5, count=2) and not p.click(5, 5, hold="ctrl") and button.log == []
    assert not pointer(Control(50000, (INVOKE,), fails=Refused())).click(5, 5)
    assert not pointer(None).click(5, 5)


def test_a_field_gets_the_keyboard_and_a_grey_button_says_so():
    field = Control(50004)
    assert pointer(field).click(5, 5) and field.CurrentHasKeyboardFocus
    with pytest.raises(ValueError, match="greyed out"):
        pointer(Control(50000, (INVOKE,), enabled=False)).click(5, 5)


def test_a_window_in_between_is_not_clicked_by_mistake():
    button = Control(50000, (INVOKE,))
    two = {1: (10, 5), 2: (20, 5)}
    with pytest.raises(ValueError, match="covers"):
        pointer(button, two, at=2).click(5, 5, control=True)
    assert button.log == []
    p = pointer(button, two, at=2)
    assert p.click(5, 5) and p.window == 2  # words on the screen may be in any window
    p = pointer(button, {1: (10, 5), 2: (20, 0)}, at=2)
    assert p.click(5, 5, control=True) and p.window == 1  # a menu has no title, and the work stays where it was


def test_the_work_stays_in_its_window_when_the_person_opens_another():
    two = {1: (10, 5), 2: (20, 5)}
    p = pointer(windows=two, front=2)
    p.person_at = time.monotonic()
    assert p.app() == 1
    p = pointer(windows=two, front=2)
    assert p.app() == 2  # nobody clicked, so the work itself opened it
    p = pointer(windows={2: (20, 5)}, front=2)
    p.person_at = time.monotonic()
    assert p.app() == 2  # the old window is gone


def test_scrolling_is_sent_to_the_window_under_the_pointer():
    p = pointer()
    assert p.scroll(-20, 300, 0, -1) and p.scroll(10, 20, 1, 0)
    assert p.posted == [(1, 0x20A, 0xFF88 << 16, 300 << 16 | 0xFFEC), (1, 0x20E, 120 << 16, 20 << 16 | 10)]


@pytest.mark.skipif(sys.platform == "darwin", reason="a Mac tells the hotkey apart in mac_input.py")
def test_the_hotkey_is_not_typing():
    seen = []
    w = Watcher(NS(pointer=NS(person_at=0.0), last_key=0.0), lambda: seen.append("pause"), lambda: None)
    Key, space = keyboard.Key, keyboard.Key.space
    for key in (Key.ctrl_l, Key.alt_l, space):
        w._pressed(key)
    assert seen == []
    for key in (space, Key.alt_l, Key.ctrl_l):
        w._released(key)
    w._pressed(space)
    assert seen == ["pause"]
