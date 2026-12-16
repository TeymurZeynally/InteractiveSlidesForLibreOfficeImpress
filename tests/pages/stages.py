"""What stages.html draws, for the tests that look at its pictures. Places are in pixels of its 800x450 page."""

WIDTH, HEIGHT = 800, 450
COLOURS = [(220, 40, 40), (240, 200, 0), (0, 180, 220), (120, 60, 200)]
STEP = 2.0  # seconds
STILL = (0, 128, 0)
SQUARE, STILL_AT, CORNER = (300, 100), (100, 100), (780, 430)
BACK = (80, 420)


def slider(t):
    """Where the thumb of the slider stands for the moment `t`."""
    return 40 + 10 + t / (len(COLOURS) - 1) * 700, 380


def colour(t):
    """Colour of the square at the moment `t`."""
    i = min(int(t), len(COLOURS) - 1)
    k, a, b = t - i, COLOURS[i], COLOURS[min(i + 1, len(COLOURS) - 1)]
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


def near(a, b, limit=10):
    return all(abs(x - y) <= limit for x, y in zip(a, b))


def between(c, a, b, margin=20):
    """`c` lies on the way from `a` to `b` and far from both ends."""
    return not near(c, a, margin) and not near(c, b, margin) and all(min(x, y) - 8 <= z <= max(x, y) + 8 for x, y, z in zip(a, b, c))
