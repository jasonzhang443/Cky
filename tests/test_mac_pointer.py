"""Where typing goes on a Mac, with a stand-in for the Mac's own part."""
import os
import sys
from types import SimpleNamespace

import pytest


@pytest.fixture
def pointer(monkeypatch):
    has = SimpleNamespace(keyboard=os.getpid(), front=77, asked=[], obeys=True)

    def set_front(app, name, value):
        has.asked.append((app, name))
        if has.obeys:
            has.keyboard = has.front = app
    monkeypatch.setitem(sys.modules, "ApplicationServices", SimpleNamespace(
        AXUIElementCreateSystemWide=lambda: "all", AXUIElementCreateApplication=lambda pid: pid, AXUIElementSetAttributeValue=set_front,
        AXUIElementCopyAttributeValue=lambda element, name, _: (0, has.keyboard), AXUIElementGetPid=lambda app, _: (0, app)))
    monkeypatch.setitem(sys.modules, "Quartz", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "cky.mac_input", SimpleNamespace(MARK=1))
    monkeypatch.delitem(sys.modules, "cky.mac_pointer", raising=False)
    from cky.mac_pointer import Pointer
    monkeypatch.setattr(Pointer, "front", lambda self: has.front)
    p = Pointer()
    p.pid = p._front = 77
    yield p, has
    sys.modules.pop("cky.mac_pointer", None)


def test_takes_the_keyboard_from_our_own_window(pointer):
    p, has = pointer
    p.focus()
    assert has.asked == [(77, "AXFrontmost")] and has.keyboard == 77


def test_leaves_an_app_alone_that_has_it(pointer):
    p, has = pointer
    has.keyboard = 77
    p.focus()
    assert not has.asked


def test_types_nothing_into_our_own_window(pointer):
    p, has = pointer
    has.obeys = False
    with pytest.raises(ValueError, match="nothing was typed"):
        p.focus()
