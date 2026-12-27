"""The text reader that is part of macOS, and what happens when it cannot be used."""
import sys
import time

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="only on a Mac")
WORDS = ["Open settings", "Total $3,499.00", "Row 2", "OK", "8:15 PM", "Send"]


def strip(text, ink, paper):
    image = Image.new("RGB", (170, 24), paper)
    ImageDraw.Draw(image).text((6, 4), text, fill=ink, font=ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 13))
    return np.ascontiguousarray(np.array(image)[:, :, ::-1])


@pytest.fixture(scope="module")
def reader():
    from cky.mac_reader import MacReader
    made = MacReader()
    end = time.monotonic() + 40  # macOS may have to prepare its model first
    while not made.ready and time.monotonic() < end:
        time.sleep(0.05)
    if not made.ready:
        pytest.skip("this Mac does not offer it")
    return made


@pytest.mark.parametrize("ink, paper", [("black", "white"), ("#e8e8e8", "#1e1e1e"), ("#999999", "white"), ("white", "#f0703c")])
def test_it_reads_light_dark_and_pale_text(reader, ink, paper):
    assert reader.read([strip(w, ink, paper) for w in WORDS]) == WORDS


def test_an_empty_strip_has_no_text(reader):
    assert reader.read([np.full((24, 170, 3), 200, np.uint8)]) == [""]


def test_the_other_reader_steps_in_when_it_fails(reader, monkeypatch):
    def broken(crops):
        raise OSError("no")
    with monkeypatch.context() as patch:
        patch.setattr(reader, "_look", broken)
        assert [t.lower() for t in reader.read([strip("Take over", "black", "white")])] == ["take over"]
        assert reader._rest_until > time.monotonic()
    reader._rest_until = 0.0  # and after a rest it is asked again
    assert reader.read([strip("Back again", "black", "white")]) == ["Back again"]
    assert reader._failed == 0


def test_a_reader_that_hangs_does_not_hold_up_the_rest(reader, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(reader, "LIMIT_S", 0.1)
        patch.setattr(reader, "_look", lambda crops: time.sleep(3))
        began = time.monotonic()
        assert [t.lower() for t in reader.read([strip("Still going", "black", "white")])] == ["still going"]
        assert time.monotonic() - began < 2
    reader._rest_until = 0.0
    assert reader.read([strip("Fine again", "black", "white")]) == ["Fine again"]


def test_look_alike_letters_become_latin():
    from cky.mac_reader import latin
    assert latin("\u0410P\u0406 key") == "API key"
    assert latin("Caf\u00e9 \u041c\u043e\u0441\u043a\u0432\u0430") == "Caf\u00e9 \u041c\u043e\u0441\u043a\u0432\u0430"  # a real Cyrillic word stays


@pytest.mark.parametrize("label", ["API key", "APIkey", "OpenAI APl key"])
def test_a_misread_label_still_hides_the_key(label):
    from cky.eye import Item, hide_secrets
    found = hide_secrets([Item("text", label, 90, 100, 60, 16), Item("text", "qz81-LMfa-77Kd", 120, 132, 130, 16)])
    assert "qz81" not in found[1].text
