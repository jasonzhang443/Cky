"""A picture without our own windows is only relied on after it has shown the same as an ordinary one."""
import numpy as np
import pytest

from cky.eye import Eye

AREA = {"left": 0, "top": 0, "width": 200, "height": 100}


class Screen:
    """Takes ordinary pictures, in which our own drawing can be seen."""
    ours = False

    def __init__(self):
        self.page = np.random.default_rng(3).integers(0, 255, (100, 200, 4), np.uint8)

    def grab(self, area):
        shot = self.page.copy()
        if self.ours:
            shot[10:40, 10:40] = 200
        return shot


@pytest.fixture
def eye():
    eye = Eye()
    eye.screen, eye.TRY_S = Screen(), 0
    eye.others = lambda area: eye.screen.page.copy()
    eye.drawn = lambda: eye.screen.ours
    return eye


def test_our_pointer_is_left_out_once_both_ways_agree(eye):
    eye._shot(eye.screen, AREA)
    assert eye._trust and eye.trust_note.startswith("used")
    eye.screen.ours = True
    assert (eye._shot(eye.screen, AREA) == eye.screen.page).all()


def test_the_ordinary_way_is_used_while_nothing_of_ours_shows(eye):
    eye._shot(eye.screen, AREA)
    eye.others = lambda area: pytest.fail("not needed")
    eye._shot(eye.screen, AREA)


def broken(area):
    raise OSError("no")


@pytest.mark.parametrize("others", [lambda a: None, broken, lambda a: np.zeros((100, 200, 4), np.uint8), lambda a: np.zeros((50, 100, 4), np.uint8)])
def test_anything_else_is_never_relied_on(eye, others):
    eye.others = others
    for _ in range(eye.TRIES + 1):
        assert (eye._shot(eye.screen, AREA) == eye.screen.page).all()
    assert eye._trust is False and eye.trust_note.startswith("not used")
    eye.screen.ours = True
    assert eye._shot(eye.screen, AREA)[20, 20, 0] == 200


def test_it_is_not_judged_while_something_of_ours_shows(eye):
    eye.screen.ours = True
    eye._shot(eye.screen, AREA)
    assert eye._trust is None


def test_what_goes_wrong_later_ends_it(eye):
    eye._shot(eye.screen, AREA)
    eye.screen.ours, eye.others = True, broken
    assert eye._shot(eye.screen, AREA)[20, 20, 0] == 200 and eye._trust is False


def test_our_bar_does_not_count_as_a_difference(eye):
    eye.ignore = lambda: [(10, 10, 30, 30)]
    eye.screen.ours, eye.drawn = True, lambda: False
    eye._shot(eye.screen, AREA)
    assert eye._trust


def test_what_comes_up_while_the_picture_is_taken_is_left_out_too(eye):
    eye._shot(eye.screen, AREA)
    take = eye.screen.grab

    def grab(area):
        eye.screen.ours = True  # a number tag or the pointer, at the worst moment
        return take(area)
    eye.screen.grab = grab
    assert (eye._shot(eye.screen, AREA) == eye.screen.page).all() and eye.left_out == 1 and not eye.left_in


def test_a_way_that_shows_the_numbers_after_all_is_no_longer_used(eye):
    eye._shot(eye.screen, AREA)
    assert eye._trust
    boxes = [(10, 10, 12, 10), (40, 10, 12, 10), (70, 10, 12, 10)]
    eye.tags = lambda: (boxes, (250, 10, 250))
    eye.drawn, eye._frame, eye._frame_area = lambda: True, np.zeros((100, 200, 4), np.uint8), AREA

    def leaks(area):
        shot = np.zeros((100, 200, 4), np.uint8)
        for x, y, w, h in boxes:
            shot[y:y + h, x:x + w, :3] = (250, 10, 250)
        return shot
    eye.others = leaks
    for _ in range(eye.LEAKS):
        shot = eye._shot(eye.screen, AREA)
        eye._without_tags(shot, AREA)
        assert not shot[:, :, :3].any(), "the numbers are taken out in any case"
    assert eye._trust is False and "3 of 3 numbers" in eye.trust_note
