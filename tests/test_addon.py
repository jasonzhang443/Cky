"""The add-on for a person's own Claude Code: the real bridge process, with a stand-in for Claude Code."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

if sys.platform != "win32" and not os.environ.get("DISPLAY"):
    pytest.skip("no display", allow_module_level=True)

from cky import addon
from cky.config import Settings
from cky.brain import ClaudeCodeBrain
from cky.hands import Stopped


class Hands:
    def __init__(self):
        self.stop, self.stops, self.pointer = threading.Event(), 0, None

    def halt(self):
        self.stop.set()


class Runner:
    def __init__(self):
        self.hands, self.ran = Hands(), []
        scene = SimpleNamespace(items=[], title="", describe=lambda **k: "y40: 1@60 button Save", changes=lambda *a: "changed", matches=lambda t: [])
        self.eye = SimpleNamespace(scene=scene, area={"left": 0, "top": 0}, width=800, height=600, settle=lambda stop: None, catch_up=lambda *a: None)

    def run(self, steps, asked=None):
        if self.hands.stop.is_set():
            raise Stopped
        self.ran.append(steps)


class Events:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *a: self.log.append((name, *a))


class Usual(ClaudeCodeBrain):
    asked = ()

    def start(self): pass
    def close(self): pass
    def ask(self, text): self.asked = (*self.asked, text)
    def interrupt(self): pass


@pytest.fixture
def pair(monkeypatch, tmp_path):
    for name in ("HOME", "APPDATA"):
        monkeypatch.setenv(name, str(tmp_path))
    runner, events, changes = Runner(), Events(), []
    brain = addon.AddonBrain(Usual(Settings(), runner, events, SimpleNamespace(add=lambda *a: None)), "Be quick.", changes.append)
    brain.start()
    p = subprocess.Popen([sys.executable, "-m", "cky.addon"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         cwd=Path(__file__).parents[1])

    def say(method, params=None, id=None):
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}, **({"id": id} if id else {})}).encode() + b"\n")
        p.stdin.flush()

    def hear():
        return json.loads(p.stdout.readline())

    def call(tool, **arguments):
        say("tools/call", {"name": tool, "arguments": arguments}, id=9)
        return hear()["result"]

    say("initialize", {"protocolVersion": "2025-06-18"}, id=1)
    yield SimpleNamespace(brain=brain, runner=runner, events=events, changes=changes, say=say, hear=hear, call=call, process=p, first=hear())
    p.kill()
    p.wait()
    brain.close()


def test_a_request_from_start_to_end(pair):
    assert pair.first["result"]["capabilities"]["experimental"] == {"claude/channel": {}}
    assert "Be quick." in pair.first["result"]["instructions"] and pair.changes == [True]
    pair.say("tools/list", id=2)
    tools = {t["name"]: t["inputSchema"] for t in pair.hear()["result"]["tools"]}
    assert set(tools) == {"act", "replace", "look", "draw", "restyle", "ask_approval", "done"}
    assert all("request" in t["required"] for t in tools.values())
    pair.events.notes = lambda: "my sister is called Mia"
    pair.brain.ask("save it")
    told = pair.hear()
    assert told["method"] == "notifications/claude/channel" and "button Save" in told["params"]["content"]
    assert "called Mia" in told["params"]["content"]
    request = told["params"]["meta"]["request"]
    assert pair.call("act", steps=["click 1"], request=request)["content"][0]["text"] == "changed"
    pair.brain.ask("and close it")
    assert "and close it" in pair.call("look", request=request)["content"][-1]["text"]
    pair.call("done", say="Saved.", request=request)
    assert ("reply", "Saved.") in pair.events.log and pair.events.log[-1] == ("busy", False)
    assert len(pair.runner.ran) == 1 and pair.brain.usual.asked == ()


def test_nothing_runs_for_a_stopped_request(pair):
    pair.brain.ask("one")
    old = pair.hear()["params"]["meta"]["request"]
    pair.brain.interrupt()
    pair.brain.ask("two")
    pair.hear()
    assert pair.call("act", steps=["click 1"], request=old)["isError"] and not pair.runner.ran


def test_the_usual_brain_takes_over_again(pair):
    pair.brain.ask("one")
    pair.hear()
    pair.process.kill()
    end = time.monotonic() + 5
    while pair.changes != [True, False] and time.monotonic() < end:
        time.sleep(0.05)
    assert pair.changes == [True, False] and pair.runner.hands.stop.is_set()
    pair.brain.ask("two")
    assert pair.brain.usual.asked == ("two",)


@pytest.mark.skipif(sys.platform == "win32", reason="opens a window of its own there")
def test_start_opens_the_persons_own_claude_code(pair, tmp_path):
    program = tmp_path / "bin" / "claude"
    program.parent.mkdir()
    program.write_text('#!/bin/sh\npwd\necho "no records: $CLAUDE_CODE_SKIP_PROMPT_HISTORY"\nfor a in "$@"; do echo "[$a]"; done\n')
    program.chmod(0o755)
    out = subprocess.run([sys.executable, "-m", "cky.addon", "--start", "--model", "sonnet"], cwd=Path(__file__).parents[1],
                         env={**os.environ, "PATH": f"{program.parent}:/usr/bin:/bin"}, capture_output=True, text=True, timeout=30).stdout
    assert "claude-code\n" in out and "no records: 1" in out and "[server:cky]" in out and "[]" in out and "[sonnet]" in out
    config = json.loads(Path(out.split("[--mcp-config]\n[")[1].split("]")[0]).read_text())
    assert config["mcpServers"]["cky"]["args"] == ["-m", "cky.addon"]


@pytest.mark.skipif(sys.platform == "win32", reason="opens a window of its own there")
def test_the_app_can_open_the_window(pair, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.setattr(addon, "claude_code", lambda: None)
    assert "not installed" in addon.open_window()
    monkeypatch.undo()
    for name in ("HOME", "APPDATA"):  # the same as in pair, or this would open the real app
        monkeypatch.setenv(name, str(tmp_path))
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "claude").write_text(f'#!/bin/sh\necho "$@" > {tmp_path}/started\n')
    (folder / "x-terminal-emulator").write_text('#!/bin/sh\nexec "$2"\n')
    (folder / "open").write_text('#!/bin/sh\nexec "$1"\n')
    for f in folder.iterdir():
        f.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    assert addon.claude_code() == str(folder / "claude") and addon.open_window() == ""
    end = time.monotonic() + 20
    while not (tmp_path / "started").exists() and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(0.1)
    assert "server:cky" in (tmp_path / "started").read_text()
    assert pair.brain.connected
