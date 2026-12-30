"""The Mac's clipboard, with a stand-in for the Mac's own part."""
import sys
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication


class Item:
    def __init__(self, forms=None):
        self.forms = dict(forms or {})

    alloc = classmethod(lambda cls: cls())
    init = lambda self: self
    types = lambda self: list(self.forms)
    dataForType_ = lambda self, form: self.forms[form]

    def setData_forType_(self, data, form):
        self.forms[form] = data


class Board:
    def __init__(self):
        self.items = []

    generalPasteboard = classmethod(lambda cls: BOARD)
    pasteboardItems = lambda self: self.items or None

    def clearContents(self):
        self.items = []

    def writeObjects_(self, items):
        self.items = items

    def setString_forType_(self, text, form):
        self.items = [Item({form: text.encode()})]

    def stringForType_(self, form):
        return next((i.forms[form].decode() for i in self.items if form in i.forms), None)


BOARD = Board()


@pytest.fixture
def clipboard(monkeypatch):
    app = QApplication.instance() or QApplication([])  # noqa: F841, kept while the test runs
    monkeypatch.setitem(sys.modules, "AppKit", SimpleNamespace(NSPasteboard=Board, NSPasteboardItem=Item, NSPasteboardTypeString="text"))
    monkeypatch.delitem(sys.modules, "cky.mac_clipboard", raising=False)
    from cky.mac_clipboard import MacClipboard
    yield MacClipboard()
    sys.modules.pop("cky.mac_clipboard", None)


def test_everything_comes_back(clipboard):
    BOARD.items = [Item({"text": b"one", "rich": b"<b>one</b>", "promised": None}), Item({"picture": b"\x89PNG"})]
    kept = clipboard.take()
    assert clipboard.text() == "" and not BOARD.items
    clipboard.give("changed")
    assert clipboard.text() == "changed"
    clipboard.back(kept)
    assert [i.forms for i in BOARD.items] == [{"text": b"one", "rich": b"<b>one</b>"}, {"picture": b"\x89PNG"}]


def test_an_empty_one_is_empty_again(clipboard):
    BOARD.items = []
    kept = clipboard.take()
    clipboard.give("changed")
    clipboard.back(kept)
    assert clipboard.text() == "" and not BOARD.items
