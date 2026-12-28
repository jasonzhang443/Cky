"""Lets a person's own Claude Code do the thinking, for people who use it with their Claude plan.

They install Claude Code and sign in to it themselves, then start it with the add-on: python -m cky.addon --start.
Claude Code runs this file as an MCP server that is also a "channel", which can hand messages to Claude. It only
passes messages on to the app, which has to be open. The app keeps the screen, the pointer and the voice, and macOS ties its permissions to the app.
The app never signs in to that account or sees it.
"""
import asyncio
import json
import os
import secrets
import shlex
import shutil
import subprocess
import sys
import threading
import time
from multiprocessing.connection import Client, Listener
from pathlib import Path

from . import NAME
from .config import data_dir

SERVER = "cky"
GET_IT = "https://code.claude.com/docs/en/setup"
PROTOCOL = "2025-06-18"  # channels do not register with the newest one
OPENING = f"""You are now also {NAME}, the voice assistant on this computer. The user's requests come as
<channel source="{SERVER}" request="..."> messages, each with the screen as it is then. Answer them only with the {SERVER} tools,
and give each tool the request number from the tag. End every request with done, because the user does not see your text here.

"""


def _place():
    """Where the app listens, and the secret that shows a caller can read this person's own files."""
    folder = data_dir()
    secret = folder / "addon.key"
    if not secret.exists():
        fresh = folder / f"addon.{os.getpid()}"
        fresh.touch(mode=0o600)
        fresh.write_bytes(secrets.token_hex(32).encode())
        fresh.replace(secret)
    if sys.platform == "win32":
        return rf"\\.\pipe\{SERVER}-{os.environ.get('USERNAME', 'user')}", "AF_PIPE", secret.read_bytes()
    return str(folder / "addon.sock"), "AF_UNIX", secret.read_bytes()


def _app_is_open() -> bool:
    address, family, secret = _place()
    try:
        Client(address, family, authkey=secret).close()
        return True
    except (OSError, EOFError):
        return False


def _tell(text: str):
    if sys.platform == "win32" and getattr(sys, "packaged", False):  # there is no console to print to
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, NAME, 0x40)
    else:
        print(text)


def claude_code() -> str | None:
    """Where this person's own Claude Code is, if they have installed it. Can take some seconds, so don't call it from the interface's thread."""
    places = [Path.home() / ".local" / "bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    if found := shutil.which("claude") or shutil.which("claude", path=os.pathsep.join(map(str, places))):
        return found
    if sys.platform != "darwin":
        return None
    try:  # an app is not told where the person's terminal looks for programs
        out = subprocess.run([os.environ.get("SHELL", "/bin/zsh"), "-lic", "command -v claude"], stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, timeout=10).stdout.split("\n")
    except (OSError, subprocess.SubprocessError):
        return None
    return next((line for line in reversed(out) if line.startswith("/") and os.access(line, os.X_OK)), None)


def open_window() -> str:
    """For the app: opens the person's own Claude Code with the add-on, in a window of its own. Returns "" or what went wrong.

    Claude Code's own questions, and its sign-in if it needs one, are between it and the person. The app hears about
    the connection through AddonBrain.on_change."""
    if not claude_code():
        return f"Claude Code is not installed yet. Get it from {GET_IT}, then try this again."
    try:
        if sys.platform == "win32":
            start([])  # opens a window by itself
            return ""
        script = data_dir() / "Cky with Claude Code.command"
        script.write_text(f"#!/bin/bash\ncd {shlex.quote(str(Path(__file__).parents[1]))} || exit 1\n"
                          f"exec {shlex.quote(sys.executable)} -m cky.addon --start\n", "utf-8")
        script.chmod(0o700)
        if sys.platform == "darwin":
            subprocess.run(["open", str(script)], check=True, timeout=20)
        else:
            subprocess.Popen(["x-terminal-emulator", "-e", str(script)], start_new_session=True)
        return ""
    except (OSError, subprocess.SubprocessError) as e:
        return f"The window for Claude Code did not open: {e}"


def start(more: list[str]) -> int:
    """Opens the app if needed, then the Claude Code that this person installed, with the add-on switched on for this once.

    It is their own program with their own sign-in, in a window they can see. Nothing in it is changed or answered for them.
    """
    program = claude_code()
    if not program:
        _tell(f"Claude Code is not installed yet. Get it from {GET_IT} and sign in, then start this again.")
        return 1
    if not _app_is_open():
        if sys.platform == "darwin" and getattr(sys, "packaged", False):
            subprocess.run(["open", str(Path(sys.executable).parents[2])], check=True)  # not as a child of the terminal
        else:
            subprocess.Popen([sys.executable, "-m", "cky"], cwd=Path(__file__).parents[1], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        end = time.monotonic() + 90
        while not _app_is_open():
            if time.monotonic() > end:
                _tell(f"{NAME} did not open. Open it yourself, then start this again.")
                return 1
            time.sleep(0.5)
    # A file, because Windows changes quotation marks on the way to some programs.
    config = data_dir() / "addon.json"
    config.write_text(json.dumps({"mcpServers": {SERVER: {
        "command": sys.executable, "args": ["-m", "cky.addon"],
        "env": {} if getattr(sys, "packaged", False) else {"PYTHONPATH": str(Path(__file__).parents[1])}}}}), "utf-8")
    folder = data_dir() / "claude-code"  # empty, so no project's files or instructions come into it
    folder.mkdir(exist_ok=True)
    command = [program, "--mcp-config", str(config), "--dangerously-load-development-channels", f"server:{SERVER}",
               "--allowedTools", f"mcp__{SERVER}", "--tools", "", "--effort", "low", *more]
    # For this window only: no record of the conversation on disk, because it holds the text that was on the screen.
    env = {**os.environ, "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1"}
    if sys.platform == "win32":
        subprocess.Popen(command, cwd=folder, env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)
        return 0
    os.chdir(folder)
    os.execve(program, command, env)


class AddonBrain:
    """Stands in front of the usual brain and takes over while a Claude Code is connected."""

    def __init__(self, usual, system: str, on_change=lambda connected: None):
        self.usual, self.system, self.on_change = usual, system, on_change
        self.runner, self.events = usual.runner, usual.events
        self.connection, self._sending = None, threading.Lock()
        self._request, self._current, self._added = 0, None, []
        self._tools, self._listener, self._notes = {}, None, ""

    @property
    def connected(self) -> bool:
        """Whether a person's own Claude Code does the thinking now."""
        return self.connection is not None

    # The same calls as any brain. Called from any thread.
    def start(self):
        self.usual.start()
        address, family, secret = _place()
        try:
            if family == "AF_UNIX" and os.path.exists(address):
                os.unlink(address)
            self._listener = Listener(address, family, authkey=secret)
        except OSError:
            return  # another copy of the app has it
        threading.Thread(target=self._welcome, daemon=True).start()

    def reconnect(self):
        self.usual.reconnect()

    def close(self):
        if self._listener:
            self._listener.close()
        self.usual.close()

    def ask(self, text: str):
        if not self.connection:
            self.usual.ask(text)
            return
        if self._current:
            self._added.append(text)  # goes along with the next tool result, which is sooner than a new message
            return
        self._request += 1
        self._current = str(self._request)
        self.events.busy(True)
        eye, notes = self.runner.eye, self.events.notes()
        eye.catch_up(0.5)
        if notes != self._notes:
            self._notes = notes
            text = f"<user_notes>\n{notes or '(none any more)'}\n</user_notes>\n\n{text}"
        self._send({"method": "notifications/claude/channel", "params": {
            "content": f"{text}\n\n<screen from={eye.area['left']},{eye.area['top']} size={eye.width}x{eye.height}>\n"
                       f"{eye.scene.describe()}\n</screen>",
            "meta": {"request": self._current}}})

    def interrupt(self):
        if self._current:
            # Claude Code cannot be interrupted from here. Its calls for this request are refused from now on.
            self._finish()
        else:
            self.usual.interrupt()

    def _finish(self):
        self._current = None
        self._added.clear()
        self.events.busy(False)

    # The connection
    def _welcome(self):
        while True:
            try:
                connection = self._listener.accept()
            except (OSError, EOFError):
                if self._listener._listener is None:
                    return  # closed
                time.sleep(0.2)
                continue
            except Exception:  # a caller without the secret: multiprocessing's AuthenticationError
                continue
            if self.connection:
                connection.close()  # one at a time
                continue
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection):
        try:
            while True:
                message = json.loads(connection.recv_bytes())
                if message.get("method") == "initialize":
                    self.connection, self._notes = connection, ""
                    self._tools = {t.name: t for t in self.usual._tools(passing_on=False)
                                   if t.name != "see"}  # one that was not started by start() would save the pictures to disk
                    self.on_change(True)
                if "id" in message and "method" in message:
                    threading.Thread(target=self._answer, args=(message,), daemon=True).start()
        except (OSError, EOFError, ValueError):
            pass
        connection.close()
        if self.connection is connection:
            self.connection = None
            if self._current:
                self.runner.hands.halt()
                self.events.failed("Claude Code closed.")
                self._finish()
            self.on_change(False)

    def _send(self, message: dict):
        connection = self.connection
        if connection:
            with self._sending:
                try:
                    connection.send_bytes(json.dumps({"jsonrpc": "2.0", **message}).encode())
                except OSError:
                    pass  # _serve notices as well, and cleans up

    def _answer(self, message):
        method, params = message["method"], message.get("params") or {}
        if method == "initialize":
            result = {"protocolVersion": PROTOCOL, "serverInfo": {"name": SERVER, "version": "1"},
                      "capabilities": {"tools": {}, "experimental": {"claude/channel": {}}},
                      "instructions": OPENING + self.system}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [self._described(t.name, t.description, t.input_schema) for t in self._tools.values()]
                      + [self._described("done", "End a request. Say in one short sentence what happened, or answer the question.",
                                         {"type": "object", "required": ["say"], "properties": {"say": {"type": "string"}}})]}
        elif method == "tools/call":
            result = self._call(params.get("name"), dict(params.get("arguments") or {}))
        else:
            self._send({"id": message["id"], "error": {"code": -32601, "message": f"no method {method}"}})
            return
        self._send({"id": message["id"], "result": result})

    @staticmethod
    def _described(name, description, schema):
        schema = {**schema, "properties": {**schema.get("properties", {}), "request": {
            "type": "string", "description": "the request number from the channel tag"}},
            "required": [*schema.get("required", []), "request"]}
        return {"name": name, "description": description, "inputSchema": schema}

    def _call(self, name, arguments) -> dict:
        def said(text, error=False):
            return {"content": [{"type": "text", "text": text}], "isError": error}

        request = str(arguments.pop("request", ""))
        if not self._current or request != self._current:
            return said("That request is over or was stopped by the user. Do nothing more for it, and do not call done.", True)
        if name == "done":
            if not self._added:
                self.events.reply(str(arguments.get("say") or "Done."))
                self._finish()
                return said("Shown to the user.")
            result = said("Not finished yet.")
        elif name in self._tools:
            out = asyncio.run(self._tools[name].handler(arguments))
            result = {"content": out["content"], "isError": out.get("is_error", False)}
        else:
            return said(f"There is no tool called {name}.", True)
        if request == self._current and self._added:
            added, self._added = self._added, []
            result["content"] = [*result["content"], {"type": "text", "text": "The user now says: " + "\n".join(added)}]
        return result


def main():
    """Runs inside Claude Code: its messages go to the app and back, unread."""
    address, family, secret = _place()
    for _ in range(40):  # the app may still be starting
        try:
            app = Client(address, family, authkey=secret)
            break
        except (OSError, EOFError):
            time.sleep(0.5)
    else:
        sys.exit(f"Open {NAME} first, then start Claude Code again.")

    def back():
        try:
            while True:
                sys.stdout.buffer.write(app.recv_bytes() + b"\n")
                sys.stdout.buffer.flush()
        except (OSError, EOFError):
            os._exit(0)

    threading.Thread(target=back, daemon=True).start()
    for line in sys.stdin.buffer:
        if line.strip():
            app.send_bytes(line)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--start"]:
        sys.exit(start(sys.argv[2:]))
    main()
