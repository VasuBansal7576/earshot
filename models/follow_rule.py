"""Decide whether any of the after-turn candidates matches the first speaker."""


def original(scores, ref=0):
    a, b = [x[ref] for x in scores[:2]]
    if a is None or b is None or max(a, b) < 0.5 or abs(a - b) < 0.16:
        return None
    return int(b > a)


MATCH_MIN = 0.48
REJECT_OTHER = 0.18
REJECT_TIE = 0.10


def choose(scores):
    # Last two candidates are the residual and direct spatial signals.
    return native([scores[i][k] for i in (2, 3) for k in (1, 2)])


def native(s):
    if any(v is None for v in s):
        return None
    k = 0 if s[0] >= s[2] else 2
    if s[k] < MATCH_MIN or s[k] - s[k + 1] < REJECT_OTHER or s[k] - s[2 - k] < REJECT_TIE:
        return None
    return 2 if k == 0 else 3
