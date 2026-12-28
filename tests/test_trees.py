"""The Windows and Mac control readers, run against stand-ins for the system calls. Not the real systems."""
import importlib
import os
import sys
import threading
import time
from types import SimpleNamespace as NS

import pytest

from cky.eye import Eye, Item, Scene, label, pick_screen

AREA = {"left": 0, "top": 0, "width": 1000, "height": 800}


def test_label_picks_the_best_name():
    assert label("\ue711", "Close  tab") == "Close tab"
    assert label("", None, identifier="btnSearch") == "(id btnSearch)"
    assert label("", identifier="_NS:42") == label("", identifier="80431") == ""


def test_a_nameless_button_takes_the_words_seen_on_it():
    s = Scene()
    s.update(controls=[Item("button", "", 100, 50, 80, 30), Item("button", "", 300, 50, 30, 30),
                       Item("button", "(id ok1)", 500, 50, 80, 30)],
             texts=[Item("text", "Save", 100, 50, 30, 12), Item("text", "Fine", 500, 50, 30, 12)])
    assert [(i.kind, i.text) for i in s.items] == [("button", "Save"), ("button", ""), ("button", "Fine")]
    assert s.matches("save")[0].x == 100
    assert s.matches(s.items[1].id)[0].x == 300


class FakeAx(NS):
    """Elements are dictionaries of attributes."""
    kAXValueCGPointType, kAXValueCGSizeType = 1, 2

    def AXUIElementCreateSystemWide(self):
        return self.system

    def AXUIElementGetPid(self, app, _):
        return 0, self.owner

    def AXUIElementCreateApplication(self, pid):
        return self.apps[pid]

    def AXUIElementSetMessagingTimeout(self, app, seconds):
        pass

    def AXUIElementCopyAttributeValue(self, element, name, _):
        return (0, element[name]) if name in element else (-1, None)

    def AXUIElementSetAttributeValue(self, element, name, value):
        self.told.append(name)
        return 0

    def AXUIElementCopyMultipleAttributeValues(self, element, names, _, __):
        return 0, [element.get(n) for n in names]

    def AXValueGetValue(self, value, kind, _):
        return True, value


def ax(role, x=100, y=100, children=(), **more):
    return {"AXRole": role, "AXPosition": NS(x=x, y=y), "AXSize": NS(width=20, height=20),
            "AXChildren": list(children), **more}


@pytest.mark.parametrize("app_name,told", [
    ("Slack", ["AXManualAccessibility"]), ("Google Chrome", ["AXManualAccessibility", "AXEnhancedUserInterface"])])
def test_mac_controls(monkeypatch, app_name, told):
    window = ax("AXWindow", AXTitle="Inbox", children=[
        ax("AXButton", 0, AXSubrole="AXCloseButton"), ax("AXButton", 100, AXHelp="Search mail"),
        ax("AXButton", 200, AXIdentifier="archive-button"), ax("AXButton", 300), ax("AXLink", 400),
        ax("AXButton", 5000, AXTitle="off screen")])
    app = {"AXTitle": app_name, "AXFocusedWindow": window}
    fake = FakeAx(system={"AXFocusedApplication": app}, told=[], owner=77, apps={
        1: {"AXChildren": [ax("AXList", children=[ax("AXDockItem", 700, 780, AXTitle="Mail"),
                                                 ax("AXDockItem", 740, 780)])]},
        2: {"AXExtrasMenuBar": ax("AXMenuBar", children=[ax("AXMenuBarItem", 900, 5, AXDescription="Wi-Fi")])}})
    pids = {"com.apple.dock": 1, "com.apple.controlcenter": 2}
    monkeypatch.setitem(sys.modules, "AppKit", NS(NSRunningApplication=NS(
        runningApplicationsWithBundleIdentifier_=lambda b: [NS(processIdentifier=lambda: pids[b])])))
    monkeypatch.setitem(sys.modules, "ApplicationServices", fake)
    monkeypatch.delitem(sys.modules, "cky.mac_tree", raising=False)
    tree = importlib.import_module("cky.mac_tree").MacTree()
    tree.open()
    assert tree.title() == f"{app_name}: Inbox"
    assert tree.middle() == (110, 110)
    fake.owner = os.getpid()
    assert tree.middle() is None
    for _ in range(2):
        found = tree.controls(AREA)
    assert [i.text for i in found] == ["close window", "Search mail", "(id archive-button)", "", "Mail", "Wi-Fi"]
    assert [i.kind for i in found[-2:]] == ["bar", "bar"]
    assert fake.told == told  # once, not on every pass
    monkeypatch.delitem(sys.modules, "cky.mac_tree")


@pytest.mark.parametrize("role,room", [("AXTextArea", True), ("AXWebArea", True), ("AXTextField", False), ("AXComboBox", False), (None, True)])
def test_mac_boxes_for_one_line(monkeypatch, role, room):
    app = {"AXTitle": "Safari", **({"AXFocusedUIElement": ax(role)} if role else {})}
    monkeypatch.setitem(sys.modules, "ApplicationServices", FakeAx(system={"AXFocusedApplication": app}, told=[], owner=77, apps={}))
    monkeypatch.delitem(sys.modules, "cky.mac_tree", raising=False)
    assert importlib.import_module("cky.mac_tree").takes_lines() is room
    monkeypatch.delitem(sys.modules, "cky.mac_tree")


def test_windows_controls(monkeypatch):
    import ctypes

    from cky.windows_tree import WindowsTree
    monkeypatch.setattr(ctypes, "windll", NS(user32=NS(GetForegroundWindow=lambda: 7, FindWindowW=lambda *a: 8)), raising=False)

    def e(kind, name="", tip="", ident="", x=10, secret=False):
        return NS(CachedControlType=kind, CachedName=name, CachedHelpText=tip, CachedAutomationId=ident, CachedIsPassword=secret,
                  CachedBoundingRectangle=NS(left=x, top=10, right=x + 20, bottom=30))
    rows = [e(50000, "\ue721", "Find"), e(50000, ident="MoreButton"), e(50000), e(50005), e(50005, "Help", ident="x"), e(50004, "Sign in", secret=True)]
    tree = WindowsTree()
    tree.shown = tree.wanted = None
    tree._com_error = OSError
    found = NS(Length=len(rows), GetElement=rows.__getitem__)
    bar = [e(50000, "Google Chrome - 1 running window", x=500), e(50000, ident="Tray")]
    bars = NS(Length=len(bar), GetElement=bar.__getitem__)
    tree.uia = NS(ElementFromHandle=lambda w: NS(FindAllBuildCache=lambda *a: found if w == 7 else bars))
    assert [(i.kind, i.text) for i in tree.controls(AREA)] == [
        ("button", "Find"), ("button", "(id MoreButton)"), ("button", ""), ("link", "Help"), ("field", "Sign in (password)"),
        ("bar", "Google Chrome - 1 running window")]


def test_controls_that_an_app_lists_late_are_still_found():
    class Late:
        reads = 0

        def open(self):
            pass

        def title(self):
            return "App"

        def middle(self):
            return None

        def controls(self, area):
            self.reads += 1
            return [Item("button", "Archive", 50, 50, 20, 20)] if self.reads > 1 else []
    tree = Late()
    eye = Eye(tree=tree)
    eye.on.set()
    threading.Thread(target=eye._follow_tree, daemon=True).start()
    assert eye.wait_for("Archive", 2, threading.Event())
    time.sleep(2.6)
    eye.close()
    assert tree.reads == 3  # and then it rests


def test_bar_icons_answer_to_their_number_only():
    s = Scene()
    s.update(controls=[Item("bar", "Mail", 500, 790, 30, 30)])
    icon = s.items[0]
    assert not s.matches("Mail") and s.matches(icon.id) == [icon]
    s.update(texts=[Item("text", "Mail", 40, 40, 30, 12)])
    assert [i.y for i in s.matches("Mail")] == [40]


def test_the_display_with_the_front_window_is_watched():
    a, b = ({"left": 0, "top": 0, "width": 1000, "height": 800}, {"left": -1200, "top": 100, "width": 1200, "height": 900})
    assert pick_screen([b, a], None, None) == a
    assert pick_screen([b, a], (-300, 500), a) == b
    assert pick_screen([b, a], None, b) == b     # our own bar in front: stay
    assert pick_screen([a], None, b) == a        # unplugged


def test_a_window_moved_to_another_display_is_followed(monkeypatch):
    left, right = ({"left": x, "top": 0, "width": 900, "height": 900} for x in (0, 900))
    monkeypatch.setattr("cky.eye.main_screen",
                        lambda front=None, current=None: pick_screen([left, right], front, current))
    eye = Eye()
    eye.on.set()
    threading.Thread(target=eye._watch, daemon=True).start()
    time.sleep(0.3)
    eye.front = (1300, 400)
    time.sleep(0.5)
    assert eye.area == right
    eye.close()
