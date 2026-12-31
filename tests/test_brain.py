"""The real Claude Agent SDK and Claude Code program, talking to a stand-in for the Claude API."""
import json
import os
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

if sys.platform != "win32" and not os.environ.get("DISPLAY"):
    pytest.skip("no display", allow_module_level=True)

from cky.brain import ClaudeCodeBrain
from cky.check import Practice, Quiet, Stages
from cky.config import Settings
from cky.eye import make_eye
from cky.hands import Hands
from cky.runner import Runner


class Api(BaseHTTPRequestHandler):
    seen, plan, times = [], None, []
    pace = 0.0  # seconds between pieces of a tool call, as when a model writes it
    cut = False  # break the connection in the middle of the next tool call

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "count_tokens" in self.path or not body.get("stream"):
            out = json.dumps({"input_tokens": 1, "id": "m", "type": "message", "role": "assistant", "model": "m",
                              "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
                              "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            return self.wfile.write(out)
        Api.seen.append(body)
        Api.times.append(time.perf_counter())
        kind, value = Api.plan(body)
        cut, Api.cut = Api.cut, False
        if kind == "text":
            block, delta = {"type": "text", "text": ""}, {"type": "text_delta", "text": value}
        else:
            block = {"type": "tool_use", "id": f"toolu_{time.time_ns()}", "name": f"mcp__pc__{kind}", "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(value)}
        deltas = [delta]
        if Api.pace and kind != "text":
            whole = delta["partial_json"]
            deltas = [delta | {"partial_json": whole[i:i + 4]} for i in range(0, len(whole), 4)]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for e in ({"type": "message_start", "message": {
                      "id": f"msg_{time.time_ns()}", "type": "message", "role": "assistant", "model": body["model"],
                      "content": [], "stop_reason": None, "stop_sequence": None,
                      "usage": {"input_tokens": 9, "output_tokens": 1}}},
                  {"type": "content_block_start", "index": 0, "content_block": block},
                  *({"type": "content_block_delta", "index": 0, "delta": d} for d in deltas),
                  {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": "end_turn" if kind == "text" else "tool_use",
                                                      "stop_sequence": None}, "usage": {"output_tokens": 9}},
                  {"type": "message_stop"}):
            if cut and e["type"] == "content_block_stop":
                self.close_connection = True
                return self.connection.close()
            self.wfile.write(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())
            if Api.pace and e["type"] == "content_block_delta":
                self.wfile.flush()
                time.sleep(Api.pace)
        self.wfile.flush()


def last(body):
    return json.dumps(body["messages"][-3:])


@pytest.fixture(scope="module")
def rig():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    old = dict(os.environ)
    os.environ.update(ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_port}", ANTHROPIC_API_KEY=secrets.token_hex(8),
                      NO_PROXY="127.0.0.1", CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
    eye, hands = make_eye(), Hands()
    eye.on.set()
    eye.start()
    window = Practice()
    assert eye.wait_for("Continue", 15, hands.stop)
    quiet, stages = Quiet(), Stages()
    b = ClaudeCodeBrain(Settings(), Runner(eye, hands, None), quiet, stages)
    b.start()
    yield b, window, quiet, stages
    b.close()
    window.close()
    eye.close()
    server.shutdown()
    os.environ.clear()
    os.environ.update(old)


def ask(rig, text, plan, timeout=40):
    b, _, quiet, _ = rig
    Api.plan, Api.seen, Api.times = staticmethod(plan), [], []
    quiet.done.clear()
    b.ask(text)
    assert quiet.done.wait(timeout), quiet.text


def test_whole_loop_sends_text_and_no_pictures(rig):
    def plan(body):
        if "tool_result" in json.dumps(body["messages"]):
            return "text", "Clicked Flash."
        return "act", {"steps": ["click Flash"]}
    ask(rig, "click flash", plan)
    b, window, quiet, stages = rig
    window.expect("clicked", "Flash")
    assert quiet.text == "Clicked Flash."
    sent = json.dumps(Api.seen)
    assert '"type": "image"' not in sent and "base64" not in sent
    assert "Row number 3 in the list" in sent and "Changed 1 times" in last(Api.seen[-1])
    names = {t["name"] for t in Api.seen[0]["tools"]}
    assert names == {f"mcp__pc__{n}" for n in ("act", "replace", "look", "see", "draw", "restyle", "ask_approval")}
    print("stages", stages.ms, "round trip", Api.times[1] - Api.times[0])


def test_declined_approval_and_guarded_keys(rig):
    replies = iter([("act", {"steps": ["key shift+delete"]}),
                    ("ask_approval", {"summary": "Permanently delete a file"}), ("text", "Not done.")])
    ask(rig, "delete it for good", lambda body: next(replies))
    assert "Call ask_approval first" in last(Api.seen[1]) and "Not approved" in last(Api.seen[2])


def test_interrupt_ends_the_turn_and_the_next_one_works(rig):
    b, _, quiet, _ = rig
    Api.plan = staticmethod(lambda body: ("act", {"steps": ["wait 9"]}))
    quiet.done.clear()
    b.ask("wait a while")
    time.sleep(2)
    began = time.perf_counter()
    b.runner.hands.halt()
    b.interrupt()
    assert quiet.done.wait(5)
    print("stopped after", time.perf_counter() - began)
    b.runner.hands.ready()
    ask(rig, "hello", lambda body: ("text", "Hello."))
    assert quiet.text == "Hello."


def test_new_sign_in_reconnects(rig):
    b, _, quiet, _ = rig
    old = b.client
    b.reconnect()
    ask(rig, "hello", lambda body: ("text", "Hello again."))
    assert quiet.text == "Hello again." and b.client is not old


def test_lost_connection_stops_the_hands_and_the_next_request_works(rig):
    b, _, quiet, _ = rig
    Api.plan = staticmethod(lambda body: ("act", {"steps": ["wait 9"]}))
    quiet.done.clear()
    b.ask("wait a while")
    time.sleep(1.5)
    b.client._transport._process.kill()
    assert quiet.done.wait(5) and b.runner.hands.stop.is_set()
    assert b.runner.begin(b.runner.hands.stops)
    ask(rig, "hello", lambda body: ("text", "Back."))
    assert quiet.text == "Back."


def test_talking_while_it_works(rig):
    b, _, quiet, _ = rig
    states, quiet.busy = [], lambda on: (states.append(on), on or quiet.done.set())
    try:
        # During an act, the new words reach the model with the act's result, in the same turn.
        def plan(body):
            return ("text", "both") if "also this" in json.dumps(body["messages"]) else ("act", {"steps": ["wait 1"]})
        threading.Timer(0.5, b.ask, ["also this"]).start()
        ask(rig, "do that", plan)
        assert quiet.text == "both" and len(Api.seen) == 2
        # During the last answer, they get a new turn, and the app counts as busy until that ends.
        states.clear()
        threading.Timer(0.3, b.ask, ["and one more"]).start()
        ask(rig, "say hi", lambda body: (time.sleep(0.8), ("text", "hi"))[1])
        assert len(Api.seen) == 2 and "and one more" in last(Api.seen[1])
        assert states.count(False) == 1 and states[-1] is False
        # A stop also drops what was waiting.
        threading.Timer(0.3, b.ask, ["never do this"]).start()
        threading.Timer(0.6, b.interrupt).start()
        ask(rig, "slow one", lambda body: (time.sleep(1), ("text", "late"))[1])
        time.sleep(1.5)
        assert "never do this" not in json.dumps(Api.seen)
    finally:
        del quiet.busy


LONG = {"steps": ["click Flash", "wait 0.1", "click Flash", "wait 0.1", "click Full name", "type " + "some longer text to write " * 6]}


def answered(body):
    return "tool_result" in json.dumps(body["messages"][-1:])


def drain(window):
    while not window.q.empty():
        window.q.get()


def test_steps_run_while_the_model_is_still_writing(rig):
    b, window, quiet, stages = rig
    drain(window)
    began, Api.pace = time.perf_counter(), 0.02
    try:
        ask(rig, "flash twice and type", lambda body: ("text", "Did it.") if answered(body) else ("act", LONG))
    finally:
        Api.pace = 0.0
    writing = len(json.dumps(LONG)) / 4 * 0.02
    first = window.expect("clicked", "Flash") - began
    window.expect("clicked", "Flash")
    print("first click after", first, "of", writing, "s of writing")
    assert first < writing * 0.6 and quiet.text == "Did it." and b._early
    with pytest.raises(AssertionError):
        window.expect("clicked", "Flash", timeout=0.5)  # nothing ran twice
    assert Api.seen[0]["tools"][0].get("eager_input_streaming")


def test_a_finished_request_needs_no_second_answer(rig):
    b, window, quiet, _ = rig
    count = int(b.runner.eye.scene.matches("Changed")[0].text.split()[1]) + 1
    act = {"steps": ["click Flash"], "done": {"when": f"Changed {count} times", "say": "Flashed it."}}
    ask(rig, "flash", lambda body: ("text", "not needed") if answered(body) else ("act", act))
    assert quiet.text == "Flashed it." and len(Api.seen) == 1
    # Words that were there already, or never come, prove nothing.
    for when in ("Row number 3 in the list", "Seats booked"):
        act["done"]["when"] = when
        ask(rig, "flash", lambda body: ("text", "I looked.") if answered(body) else ("act", act))
        assert quiet.text == "I looked." and len(Api.seen) == 2
    ask(rig, "hello", lambda body: ("text", "Hello."))
    assert quiet.text == "Hello."


def test_steps_of_a_message_that_broke_off_do_not_run_twice(rig):
    b, window, quiet, _ = rig
    drain(window)
    Api.pace, Api.cut = 0.01, True
    try:
        ask(rig, "flash", lambda body: ("text", "ok") if answered(body) else
            ("act", {"steps": ["click Flash"]}), timeout=60)
    finally:
        Api.pace, Api.cut = 0.0, False
    window.expect("clicked", "Flash")
    with pytest.raises(AssertionError):
        window.expect("clicked", "Flash", timeout=0.7)
    assert "already started: click Flash" in last(Api.seen[-1])


def test_nothing_runs_early_after_a_question(rig):
    from cky.incoming import Incoming
    b = rig[0]
    b._writing({"type": "message_start"})
    for name in ("ask_approval", "act"):
        b._writing({"type": "content_block_start", "content_block": {"type": "tool_use", "name": f"mcp__pc__{name}"}})
        b._writing({"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": '{"steps": ["click Flash"'}})
        b._writing({"type": "content_block_stop"})
    assert [c.running for c in b._calls] == [None]
    b._drop_calls()
    call = Incoming(b.runner.hands)
    assert not call.feed('{"steps": ["click \\"a') and call.feed('\\"", "ke') and call.feed('y a"], "done": {"when": "x"}}')
    assert call.given == ['click "a"', "key a"]


def test_things_to_remember_are_given_once_and_when_they_change(rig):
    _, _, quiet, _ = rig
    quiet.notes = lambda: "- my manager is Priya"
    try:
        for expected in (True, False):
            ask(rig, "hello", lambda body: ("text", "Hello."))
            assert ("my manager is Priya" in json.dumps(Api.seen[0]["messages"][-1:])) == expected
    finally:
        del quiet.notes
    ask(rig, "hello", lambda body: ("text", "Hello."))
    assert "none any more" in json.dumps(Api.seen[0]["messages"][-1:])


def test_pictures_reach_the_model(rig):
    import subprocess
    from pathlib import Path
    b, _, quiet, _ = rig
    gallery = subprocess.Popen([sys.executable, Path(__file__).with_name("gallery.py"), "moving"], stdout=subprocess.PIPE)
    gallery.stdout.readline()
    try:
        assert b.runner.eye.wait_for("Visitors per month", 10, b.runner.hands.stop)
        time.sleep(1)
        count = lambda body: json.dumps(body["messages"][-1:]).count('"type": "image"')
        ask(rig, "how is the chart", lambda body: ("text", "It peaks.") if answered(body) else ("see", {"area": [600, 120, 1060, 420]}))
        assert count(Api.seen[0]) >= 2 and count(Api.seen[1]) == 1 and quiet.text == "It peaks."
        ask(rig, "watch the ball", lambda body: ("text", "It rolls.") if answered(body) else
            ("see", {"area": [500, 480, 1060, 760], "seconds": 1}))
        assert count(Api.seen[1]) >= 4
        assert not b.sight._active.is_set() and not b.sight._kept
        b.sight.on = False
        ask(rig, "how is the chart", lambda body: ("text", "No.") if answered(body) else ("see", {}))
        assert count(Api.seen[0]) == 0 and "switched off" in last(Api.seen[1])
    finally:
        b.sight.on = True
        gallery.kill()
        gallery.wait()


def test_new_words_for_the_selected_text_end_the_turn(rig):
    b, _, quiet, _ = rig
    ran = []

    def carry_out(step, _):
        ran.append(step)
        step["changed"] = step["was"] == "helo"
        return "On the clipboard."
    b.runner.selection = type("Selection", (), {"carry_out": staticmethod(carry_out)})()
    acts, b.runner.chosen = b.runner.by_model, "helo"
    ask(rig, "fix the spelling", lambda body: ("replace", {"text": "hello", "say": "One typo is gone."}))
    assert quiet.text == "One typo is gone." and len(Api.seen) == 1 and b.runner.by_model == acts + 1
    assert ran == [{"do": "selected", "how": "replace", "was": "helo", "text": "hello", "changed": True, "told": "On the clipboard."}] and b.runner.replaced == ran
    b.runner.chosen = "gone"
    ask(rig, "fix the spelling", lambda body: ("replace", {"text": "hello", "say": "One typo is gone."}))
    assert quiet.text == "On the clipboard."
    replies = iter([("replace", {"text": "hello", "say": "x"}), ("text", "Nothing is selected.")])
    ask(rig, "fix the spelling", lambda body: next(replies))  # not selected for this request
    assert "no selected text" in last(Api.seen[1]) and len(ran) == 2
    b.runner.selection = None
