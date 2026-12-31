"""Emoji on Windows, which takes them in two halves."""
import sys
from types import SimpleNamespace

import pytest

from cky.hands import Hands


@pytest.fixture
def typed(monkeypatch):
    hands, out = Hands(), []
    monkeypatch.setitem(sys.modules, "cky.windows_apps", SimpleNamespace(type_wide=lambda ch: out.append(("wide", ch))))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(hands, "keys", SimpleNamespace(type=out.append, press=lambda key: None, release=lambda key: None))
    monkeypatch.setattr(hands, "check", lambda: None)
    monkeypatch.setattr(hands, "wait", lambda seconds: out.append("wait"))
    return hands, out


def test_waits_for_the_letters_before_it(typed):
    hands, out = typed
    hands.type("a🚀🎈b")
    assert out == ["a", "wait", ("wide", "🚀"), ("wide", "🎈"), "b"]


def test_does_not_wait_after_a_rest(typed):
    hands, out = typed
    hands.last_key = 0.0
    hands.type("🚀")
    assert out == [("wide", "🚀")]
    hands.press("backspace")
    out.clear()
    hands.type("🚀")
    assert out == ["wait", ("wide", "🚀")]
