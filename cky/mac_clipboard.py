"""The Mac's clipboard, read and written directly. Qt promises to notice what other apps copy only when it is the app in front, and Cky never is."""
from AppKit import NSPasteboard, NSPasteboardItem, NSPasteboardTypeString

from .ui import Borrowed


class MacClipboard(Borrowed):
    def __init__(self):
        super().__init__(None)
        self.board = NSPasteboard.generalPasteboard()

    def take(self) -> list[dict]:
        def act():
            kept = []
            for item in self.board.pasteboardItems() or []:
                forms = {form: item.dataForType_(form) for form in item.types()}
                kept.append({form: data for form, data in forms.items() if data is not None})
            self.board.clearContents()
            return kept
        return self._there(act)

    def text(self) -> str:
        return str(self._there(lambda: self.board.stringForType_(NSPasteboardTypeString)) or "")

    def give(self, text: str):
        def act():
            self.board.clearContents()
            self.board.setString_forType_(text, NSPasteboardTypeString)
        self._there(act)

    def back(self, kept: list[dict]):
        def act():
            items = []
            for forms in filter(None, kept):
                item = NSPasteboardItem.alloc().init()
                for form, data in forms.items():
                    item.setData_forType_(data, form)
                items.append(item)
            self.board.clearContents()
            if items:
                self.board.writeObjects_(items)
        self._there(act)

    def state(self) -> str:
        """For the self-test: how often it was changed, and what kinds of content it holds."""
        return self._there(lambda: f"change {self.board.changeCount()}, {len(self.board.types() or [])} kinds of content")
