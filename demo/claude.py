"""A stand-in for Claude, for filming without an account: it gives the answers written down for a scene.

Everything else is real: the app, Anthropic's Agent SDK, Claude Code, the screen text and pictures that go out, and the
steps that come back. Say in the caption of a film that Claude's part was scripted.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serve(answers: list, port: int, ready):
    """Gives nothing before ready() is true. answers: (seconds to think, "text" or the name of a tool, the text or what the tool is given), used in turn."""
    left = iter(answers)

    class Api(BaseHTTPRequestHandler):
        def log_message(self, *_):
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
            think, kind, value = next(left, (0, "text", "")) if ready() else (0, "text", "")
            time.sleep(think)
            if kind == "text":
                block, whole, piece = {"type": "text", "text": ""}, value, lambda s: {"type": "text_delta", "text": s}
            else:
                block = {"type": "tool_use", "id": f"toolu_{time.time_ns()}", "name": f"mcp__pc__{kind}", "input": {}}
                whole, piece = json.dumps(value), lambda s: {"type": "input_json_delta", "partial_json": s}
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.event({"type": "message_start", "message": {
                "id": f"msg_{time.time_ns()}", "type": "message", "role": "assistant", "model": body["model"], "content": [],
                "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 9, "output_tokens": 1}}})
            self.event({"type": "content_block_start", "index": 0, "content_block": block})
            for i in range(0, len(whole), 5):
                self.event({"type": "content_block_delta", "index": 0, "delta": piece(whole[i:i + 5])})
                time.sleep(0.02)
            self.event({"type": "content_block_stop", "index": 0})
            self.event({"type": "message_delta", "delta": {"stop_reason": "end_turn" if kind == "text" else "tool_use", "stop_sequence": None},
                        "usage": {"output_tokens": 9}})
            self.event({"type": "message_stop"})

        def event(self, e):
            self.wfile.write(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())
            self.wfile.flush()

    server = ThreadingHTTPServer(("127.0.0.1", port), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
