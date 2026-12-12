"""Decide whether any of the after-turn candidates matches the first speaker."""


def original(scores, ref=0):
    a, b = [x[ref] for x in scores[:2]]
    if a is None or b is None or max(a, b) < 0.5 or abs(a - b) < 0.16:
        return None
    return int(b > a)


def choose(scores):
    return original(scores, 1)
