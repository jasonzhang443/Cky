"""Few lines go to the reader that is quicker on this computer."""
from cky.eye import Quicker


def use(q, now, system, ours):
    which = "ours" if q.ours(now) else "system"
    q.add(which, ours if which == "ours" else system)
    return which


def test_a_quick_system_reader_stays_in_use():
    q = Quicker()
    assert {use(q, t, 0.05, 0.01) for t in range(200)} == {"system"}


def test_a_slow_one_is_only_asked_now_and_then():
    q = Quicker()
    used = [use(q, t, 0.33, 0.012) for t in range(1, 301)]
    assert used[:3] == ["system"] * 3 and used[3:40] == ["ours"] * 37
    assert 3 <= used[40:].count("system") <= 5
    assert str(q) == "system 330 ms (7 times), ours 12 ms (293 times)"


def test_it_comes_back_once_it_is_quick():
    q = Quicker()
    for t in range(1, 60):
        use(q, t, 0.33, 0.012)
    used = [use(q, t, 0.03, 0.012) for t in range(60, 600)]
    assert set(used[-100:]) == {"system"}


def test_ours_is_not_used_where_it_is_no_quicker():
    q = Quicker()
    used = [use(q, t, 0.33, 0.3) for t in range(1, 50)]
    assert used.count("ours") == 2


def test_a_slow_first_time_of_ours_does_not_count():
    q = Quicker()
    for t in range(1, 4):
        q.add("system", 0.33)
    q.add("ours", 0.3)
    assert q.ours(5) and [use(q, t, 0.33, 0.012) for t in range(6, 12)] == ["ours"] * 6
