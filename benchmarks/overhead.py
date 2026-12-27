"""Time Claude Code adds around the model, using a stand-in API that answers at once. Run: python benchmarks/overhead.py"""
import json
import statistics as st
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parents[1] / "tests")]
import test_brain as t

gen = t.rig.__wrapped__() if hasattr(t.rig, "__wrapped__") else t.rig._get_wrapped_function()()
rig = next(gen)
b, window, quiet, stages = rig
time.sleep(4)
send, loop, act = [], [], []
for n in range(10):
    asked = time.perf_counter()
    t.ask(rig, "click flash", lambda body: ("text", "ok") if "tool_result" in json.dumps(body["messages"][-2:])
          and "click flash" not in json.dumps(body["messages"][-1:]) else ("act", {"steps": ["click Flash"]}))
    send.append((t.Api.times[0] - asked) * 1000)
    if len(t.Api.times) > 1:
        ran = stages.ms["act"][-1]
        act.append(ran)
        loop.append((t.Api.times[1] - t.Api.times[0]) * 1000 - ran)
body = t.Api.seen[0]
print("request reaches API after, ms", [round(x) for x in send], "median", round(st.median(send)))
print("around one act call, ms     ", [round(x) for x in loop], "median", round(st.median(loop or [0])))
print("act itself, ms              ", act, "median", st.median(act or [0]))
print("request keys", {k: (v if len(json.dumps(v)) < 200 else f"{len(json.dumps(v))} chars") for k, v in body.items()})
print("system starts", json.dumps(body.get("system"))[:700])
next(gen, None)  # runs the clean-up after the yield; close() would skip it
