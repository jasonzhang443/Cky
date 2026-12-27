"""Whose Claude account Cky uses."""
import os
import sys

import pytest

from cky import account
from cky.config import Settings


@pytest.fixture
def public(monkeypatch, tmp_path):
    monkeypatch.setattr(account, "personal", None)
    monkeypatch.setattr(account, "data_dir", lambda: tmp_path)
    for name in (*account.KEY_NAMES, "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"):
        monkeypatch.setenv(name, "from-elsewhere")
    return tmp_path


@pytest.mark.skipif(sys.platform == "darwin", reason="would use the real keychain")
def test_only_the_saved_key_is_used(public):
    account.prepare(Settings())
    assert not account.signed_in()
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in os.environ
    assert os.environ["CLAUDE_CONFIG_DIR"] == str(public / "claude")
    account.save_key("sk-ant-test_1")
    account.prepare(Settings())
    assert account.signed_in() and os.environ["ANTHROPIC_API_KEY"] == "sk-ant-test_1"
    if sys.platform != "win32":
        assert (public / "key").stat().st_mode & 0o077 == 0


def test_a_key_set_on_the_computer_needs_the_setting(public):
    account.prepare(Settings(use_api_key=True))
    assert os.environ["ANTHROPIC_API_KEY"] == "from-elsewhere"


def test_a_key_cannot_carry_other_commands(public):
    with pytest.raises(ValueError):
        account.save_key("x\ndelete-keychain")
