"""Changing the app's own look by asking for it."""
import itertools
import json
import time

import pytest

from cky import look as looks
from cky.look import COLORS, LIMITS, Look, Looks, contrast, parse, restyled, skin

L = Look()


@pytest.mark.parametrize("said, change", [
    ("make Cky bigger", {"scale": 1.2}),
    ("Make sky smaller.", {"scale": .833}),
    ("make Kai bigger", {"scale": 1.2}),
    ("Hey Kai, make yourself smaller", {"scale": .833}),
    ("make claudive a lot bigger please", {"scale": 1.5}),
    ("can you make yourself a little bit smaller", {"scale": .909}),
    ("make yourself as big as possible", {"scale": 2.0}),
    ("make yourself twice as big", {"scale": 2.0}),
    ("make yourself 50% bigger", {"scale": 1.5}),
    ("set your size to 80 percent", {"scale": .8}),
    ("shrink yourself", {"scale": .833}),
    ("Cky, get bigger", {"scale": 1.2}),
    ("Cky, bigger", {"scale": 1.2}),
    ("change your text to this and that", {"words": {"hint": "this and that"}}),
    ("change your text to “What next, boss?”", {"words": {"hint": "What next, boss?"}}),
    ("make your text say Hello there!", {"words": {"hint": "Hello there!"}}),
    ("change your listening text to All ears", {"words": {"listening": "All ears"}}),
    ("change the text in Cky to hello", {"words": {"hint": "hello"}}),
    ("make your text bigger", {"text_size": 1.2}),
    ("change your text color to white", {"text": "#ffffff"}),
    ("make your pointer blue", {"pointer": COLORS["blue"]}),
    ("make your cursor bigger", {"pointer_scale": 1.2}),
    ("make the cursor bigger", {"pointer_scale": 1.2}),
    ("make your cursor an arrow", {"pointer_shape": "arrow"}),
    ("make the cursor a flat dot", {"pointer_shape": "circle", "pointer_texture": "smooth"}),
    ("change your cursor's shape to a heart", {"pointer_shape": "heart"}),
    ("change the shape of your pointer to a ring", {"pointer_shape": "ring"}),
    ("turn your cursor into a star", {"pointer_shape": "star"}),
    ("Cky, make your mouse a diamond", {"pointer_shape": "diamond"}),
    ("use a drop as your cursor", {"pointer_shape": "drop"}),
    ("make your cursor orange and purple", {"pointer": COLORS["orange"], "pointer_highlight": COLORS["purple"]}),
    ("make your cursor a big blue star with pink highlights", {"pointer": COLORS["blue"], "pointer_highlight": COLORS["pink"], "pointer_shape": "star", "pointer_scale": 1.2}),
    ("give your cursor stripes", {"pointer_texture": "stripes"}),
    ("make your cursor more textured", {"pointer_texture": "feather"}),
    ("make the cursor's outline white", {"pointer_edge": "#ffffff"}),
    ("change your click effect to sparks", {"pointer_click": "burst"}),
    ("turn off your click effect", {"pointer_click": "none"}),
    ("make your cursor bigger and make yourself smaller", {"pointer_scale": 1.2, "scale": .833}),
    ("make yourself ten times more see-through", {"opacity": .1}),
    ("make yourself completely transparent", {"opacity": .07}),
    ("make yourself 90% transparent", {"opacity": .1}),
    ("set your opacity to 20%", {"opacity": .2}),
    ("set your transparency to 80 percent", {"opacity": .2}),
    ("make your background more transparent", {"opacity": .6}),
    ("change your background to navy blue", {"background": COLORS["navy"]}),
    ("make your highlights green", {"highlight": COLORS["green"]}),
    ("make yourself teal", {"accent": COLORS["teal"]}),
    ("change your color to #12ab9f", {"accent": "#12ab9f"}),
    ("Cky, dark mode", {"theme": "dark"}),
    ("make yourself see-through", {"opacity": .5}),
    ("make yourself wider", {"width": 516.0}),
    ("make your corners square", {"corners": .1}),
    ("make yourself compact", {"compact": True}),
    ("move yourself to the bottom left", {"place": "bottom left"}),
    ("Cky, move to the left", {"place": "top left"}),
    ("put yourself in the bottom center", {"place": "bottom center"}),
    ("turn off your animations", {"motion": False}),
    ("make yourself smaller and blue", {"scale": .833, "accent": COLORS["blue"]}),
    ("make yourself bigger and move to the bottom left", {"scale": 1.2, "place": "bottom left"}),
    ("change your text to \"Hi, you\" and make yourself green", {"words": {"hint": "Hi, you"}, "accent": COLORS["green"]}),
])
def test_plain_requests_change_the_look(said, change):
    assert parse(said, L) == restyled(L, change)


@pytest.mark.parametrize("said", [
    "make it bigger", "make the text bigger", "change the text to hello", "make the title blue", "bigger",
    "make the font bigger", "change the background to blue", "make my cursor bigger", "move it to the left",
    "move the window to the left", "make a new folder", "make the picture smaller and save it", "dark mode",
    "turn on dark mode", "change the color to red", "change ready to done", "say hello instead of hi",
    "open Chrome", "make me a sandwich", "change your text to hello and open Chrome", "make yourself useful",
    "make yourself bigger and open Chrome", "write an email to sky", "go to the top", "scroll down", "undo that",
    "make my mouse a star", "change my cursor to blue", "move the cursor to the top left", "put the cursor at the end of the line",
    "click on the star", "draw a star", "give me a star", "when I say star, make your cursor a star", "add dots to the slide",
    "make the arrow bigger", "make the cursor bigger and open Chrome", "remove the outline", "make the logo transparent",
    "set the opacity to 20%", "change the cursor", "always make your cursor blue",
    "change your password to hello", "make your bed", "change it back", "set the volume to 50%",
])
def test_anything_else_is_left_alone(said):
    try:
        assert parse(said, L) is None
    finally:
        assert not looks.undoes(said, False) and not looks.resets(said, False)


def test_after_one_change_the_next_can_be_short():
    for said in ("bigger", "make it bigger", "even bigger", "a bit bigger", "make it blue", "change the text to hello", "make the pointer red"):
        assert parse(said, L, recent=True) not in (None, L), said
    for said in ("open Chrome", "scroll down", "copy that", "go back to work", "type hello", "find the cheapest flight"):
        assert parse(said, L, recent=True) is None, said


def test_it_means_the_part_changed_last(tmp_path):
    a = Looks(tmp_path / "look.json")
    a.said("make your cursor blue")
    for said, name, value in (("bigger", "pointer_scale", 1.2), ("make it a heart", "pointer_shape", "heart"), ("with stripes", "pointer_texture", "stripes"),
                              ("make the outline black", "pointer_edge", COLORS["black"]), ("make yourself bigger", "scale", 1.2), ("bigger", "scale", 1.44)):
        assert a.said(said, True) and getattr(a.now, name) == value, said
    assert a.now.pointer_scale == 1.2
    assert a.said("open star", True) is None and a.said("find a heart", True) is None
    a.said("reset your cursor")
    assert a.now == restyled(L, {"scale": 1.44})


def test_a_dragged_place_is_kept_until_another_is_asked_for(tmp_path):
    a = Looks(tmp_path / "look.json")
    a.moved(-1200, 90)
    assert Looks(a.path).now.spot == "-1200,90"
    a.said("make yourself bigger")
    a.said("undo that", True)
    assert a.now.spot == "-1200,90"
    assert a.said("move yourself to the top right") == "Moved to the top right." and a.now == L


def test_every_look_stays_readable():
    shades = ["", *COLORS.values()]
    for paper, ink, accent, dark in itertools.product(shades, shades[::3], shades[1::2], (True, False)):
        s = skin(Look(background=paper, text=ink, accent=accent), dark)
        assert min(contrast(c, on) for c in (s.ink, s.quiet) for on in (s.paper, s.raised)) >= 4.4, (paper, ink)
        assert contrast(s.accent, s.paper) >= 3 and contrast(s.on_accent, s.accent) >= 4.4
        assert contrast(s.paper, s.ink) >= 4.4  # Stop: the bar's colors the other way round


def test_limits_and_wrong_values():
    huge = restyled(L, {"scale": 99, "opacity": 0, "pointer_scale": "x100", "width": -5})
    assert (huge.scale, huge.opacity, huge.pointer_scale, huge.width) == (2.0, .07, 2.5, 320)
    for bad in ({"scale": "big"}, {"scale": float("nan")}, {"accent": "blurple"}, {"words": {"stop": "Go"}}, {"words": {"approve": "No"}},
                {"words": {"hint": "x" * 61}}, {"stop": "Go"}, {"place": "Paris"}, {"font": "No Such Font"}, {"compact": 1}):
        with pytest.raises(ValueError):
            restyled(L, bad)


def test_kept_for_next_time_and_undone(tmp_path):
    path, seen = tmp_path / "look.json", []
    a = Looks(path, seen.append)
    assert "120%" in a.said("make yourself bigger") and a.said("make it blue", True) and len(seen) == 2
    assert Looks(path).now == a.now
    assert a.said("undo that", True) and a.now == restyled(L, {"scale": 1.2}) == Looks(path).now
    assert a.said("reset yourself") and a.now == L
    assert a.said("undo your look") and a.now.scale == 1.2
    assert json.loads(a.restyle({"scale": "x1.5", "words": {"ready": "Go"}}))["words"]["ready"] == "Go" and a.now.scale == 1.8


def test_a_damaged_file_costs_only_the_bad_values(tmp_path):
    (tmp_path / "look.json").write_text('{"scale": "??", "accent": 5, "place": "bottom left", "words": [1], "nope": 1}')
    assert Looks(tmp_path / "look.json").now == restyled(L, {"place": "bottom left"})
    for junk in ("", "[]", "3", "{"):
        (tmp_path / "look.json").write_text(junk)
        assert Looks(tmp_path / "look.json").now == L


def test_understanding_takes_no_time():
    started = time.perf_counter()
    for _ in range(200):
        parse("make yourself a lot bigger and move to the bottom left", L)
        parse("find the cheapest flight from London to Tokyo in May and put it in my calendar", L)
    assert (time.perf_counter() - started) / 400 < 0.005
