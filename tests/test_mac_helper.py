"""How the Mac's reader gets ready, with stand-ins for macOS."""
import subprocess
import sys
import time

import pytest

if sys.platform != "darwin":
    pytest.skip("only on a Mac", allow_module_level=True)
from cky import mac_reader
from cky.eye import Reader
from cky.mac_reader import MacReader


@pytest.fixture
def bare(monkeypatch):
    def init(self, remember=6000):
        self._pool = "every core"
    monkeypatch.setattr(Reader, "__init__", init)
    monkeypatch.setattr(MacReader, "WAITS", (0, 0, 0))
    monkeypatch.setattr(MacReader, "_load", lambda self: None)


def until(done, seconds=5):
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        time.sleep(0.01)
    return done()


def test_the_app_itself_only_asks_once_a_helper_got_an_answer(bare, monkeypatch):
    order, answers = [], [False, False, True]
    monkeypatch.setattr(MacReader, "_helper_reads", staticmethod(lambda: order.append("helper") or answers.pop(0)))
    monkeypatch.setattr(MacReader, "_proves", lambda self: order.append("app") or True)
    reader = MacReader()
    assert reader.standing_in
    assert until(lambda: reader.ready)
    assert order == ["helper"] * 3 + ["app"] and reader._pool == "every core" and not reader.standing_in


def test_it_says_so_when_macos_never_gets_there(bare, monkeypatch, capsys):
    monkeypatch.setattr(MacReader, "_helper_reads", staticmethod(lambda: False))
    monkeypatch.setattr(MacReader, "_proves", lambda self: pytest.fail("the app must not ask"))
    said = []
    MacReader()
    assert until(lambda: said.append(capsys.readouterr().err) or "macOS did not prepare it" in "".join(said)), said


def test_the_helper_ends_with_the_app():
    code = ("import sys, time; from cky import mac_reader as m; "
            "m.MacReader._load = lambda s: time.sleep(60); m.help_prepare(1)")  # its parent is not process 1
    began = time.monotonic()
    assert subprocess.run([sys.executable, "-c", code], timeout=30).returncode == 1
    assert time.monotonic() - began < 25
