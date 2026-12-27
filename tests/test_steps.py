import json

import pytest

from cky.steps import parse_step, parse_steps


@pytest.mark.parametrize("line,want", [
    ("click 12", {"do": "click", "target": 12}),
    ("click Save as", {"do": "click", "target": "Save as"}),
    ("double @640, 380", {"do": "click", "count": 2, "x": 640, "y": 380}),
    ("click 7 holding ctrl+shift", {"do": "click", "target": 7, "hold": "ctrl+shift"}),
    ("drag 3 -> @10,20", {"do": "drag", "target": 3, "to_x": 10, "to_y": 20}),
    ("scroll down 8 at Inbox", {"do": "scroll", "direction": "down", "amount": 8, "target": "Inbox"}),
    ("scroll up", {"do": "scroll", "direction": "up", "amount": 5}),
    ("type  two spaces x3\nline 2 ", {"do": "type", "text": " two spaces x3\nline 2 "}),
    ("key ctrl++ x3", {"do": "key", "keys": "ctrl++", "times": 3}),
    ("open https://example.com/a b", {"do": "open", "target": "https://example.com/a b"}),
    ("wait_for Order placed within 20", {"do": "wait_for", "target": "Order placed", "seconds": 20}),
    ("wait 1.5", {"do": "wait", "seconds": 1.5}),
])
def test_reads_steps(line, want):
    assert parse_step(line) == want


@pytest.mark.parametrize("line", ["", "click", "press enter", "scroll sideways", "wait soon", "type", "key ctrl s"])
def test_refuses_what_it_cannot_read(line):
    with pytest.raises(ValueError):
        parse_steps(["click 1", line])


def test_is_much_shorter_than_json():
    lines = ["click Full name", "type Ada Lovelace", "key tab", "type ada@example.com", "click Continue",
             "click Confirm seats", "wait_for Seats confirmed"]
    old = [{k: v for k, v in s.items() if (k, v) not in (("times", 1), ("seconds", 10))} for s in parse_steps(lines)]
    before, after = len(json.dumps(old)), len(json.dumps(lines))
    print("characters", before, "->", after)
    assert after < 0.65 * before
