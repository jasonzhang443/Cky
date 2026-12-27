"""How a hand moves a pointer: a slightly bent path that speeds up, slows down and settles on the target."""
import math
import random


def seconds(distance: float) -> float:
    """Farther takes longer, but not in proportion, as with a real hand. Capped, so that it never holds up the work."""
    return 0.0 if distance < 2 else min(0.42, 0.09 + 0.045 * math.log2(1 + distance / 8))


def path(start, end, rng=random) -> list[tuple[float, float]]:
    """Points at equal moments (120 a second) from start to end. The last one is exactly end."""
    (x0, y0), (x1, y1) = start, end
    dx, dy = x1 - x0, y1 - y0
    far = math.hypot(dx, dy)
    steps = round(seconds(far) * 120)
    if steps < 2:
        return [(x1, y1)]
    # Two control points pushed to the same side bend the path into an arc, never a straight line.
    bend = rng.choice((-1, 1)) * rng.uniform(0.06, 0.14) * min(far, 700)
    across = (-dy / far * bend, dx / far * bend)
    a, b = rng.uniform(0.2, 0.35), rng.uniform(0.65, 0.85)
    c1 = (x0 + dx * a + across[0], y0 + dy * a + across[1])
    c2 = (x0 + dx * b + across[0] * 0.6, y0 + dy * b + across[1] * 0.6)
    out = []
    for n in range(1, steps + 1):
        t = (n / steps) ** 0.8  # a hand is fastest before half way and takes its time at the end
        s = t * t * t * (10 - 15 * t + 6 * t * t)
        r = 1 - s
        out.append(tuple(r * r * r * p0 + 3 * r * r * s * p1 + 3 * r * s * s * p2 + s * s * s * p3
                         for p0, p1, p2, p3 in ((x0, c1[0], c2[0], x1), (y0, c1[1], c2[1], y1))))
    out[-1] = (x1, y1)
    return out
