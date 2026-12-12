"""Measure a named control against a known isolated source in the returned stereo sound."""

import math
from itertools import permutations
from statistics import median

import numpy as np

ORDERS = tuple(permutations((-6, 0, 6)))
RATE = 16000
BLOCKS = 833
N = 96 * BLOCKS
TRIM = RATE // 2
DELAY = 64
LENGTH = N - TRIM - DELAY


def center(x):
    return x - np.mean(x)


def moments(room, reference, outputs):
    """Keep the sufficient statistics for an independent replay of both slopes."""
    x = np.asarray(room, dtype=np.float64)
    t = np.asarray(reference, dtype=np.float64)
    assert x.shape == (N, 2) and t.shape == (N,)
    assert np.isfinite(x).all() and np.isfinite(t).all()
    source = t[TRIM:-DELAY]
    rest = center(x[TRIM:-DELAY].mean(axis=1) - source)
    target = center(source)
    assert target.shape == rest.shape == (LENGTH,)
    table = {
        "samples": LENGTH,
        "target2": float(target @ target),
        "rest2": float(rest @ rest),
        "target_rest": float(target @ rest),
        "returns": {},
    }
    for setting, sound in outputs.items():
        pcm = np.asarray(sound, dtype=np.float64)
        assert pcm.shape == (N, 2) and np.isfinite(pcm).all()
        y = center(pcm[TRIM + DELAY :].mean(axis=1))
        table["returns"][str(setting)] = {
            "output2": float(y @ y),
            "target_output": float(target @ y),
            "rest_output": float(rest @ y),
        }
    return table


def fit(table):
    assert table["samples"] == LENGTH and set(table["returns"]) == {"-6", "0", "6"}
    tt, rr, tr = (table[key] for key in ["target2", "rest2", "target_rest"])
    assert math.isfinite(tt + rr + tr) and tt > 0 and rr > 0
    # A nearly singular problem would give arbitrarily large, unstable slopes.
    det = tt * rr - tr * tr
    if det <= 1e-8 * tt * rr:
        raise ValueError("Cannot distinguish this reference from the rest of the scene")
    out = {}
    for key, row in table["returns"].items():
        yy, ty, ry = (row[k] for k in ["output2", "target_output", "rest_output"])
        assert math.isfinite(yy + ty + ry) and yy >= 0
        a = (rr * ty - tr * ry) / det
        b = (tt * ry - tr * ty) / det
        error = yy - a * ty - b * ry
        if error < -1e-8 * max(1, yy):
            raise ValueError("Invalid joint energy")
        out[key] = {"target": a, "rest": b, "residual_energy": max(0, error)}
    for key in ("-6", "6"):
        for name in ("target", "rest"):
            ratio = max(abs(out[key][name]), 1e-6) / max(abs(out["0"][name]), 1e-6)
            out[key][name + "_db"] = 20 * math.log10(ratio)
    return out


def summary(trials):
    """One paired comparison per independently rendered mixture."""
    result = {
        "pairs": len(trials),
        "negative_target": sum(item[k]["target"] < 0 for item in trials for k in item),
        "negative_rest": sum(item[k]["rest"] < 0 for item in trials for k in item),
    }
    for setting in (-6, 6):
        rows = [item[str(setting)] for item in trials]
        change = [r["target_db"] for r in rows]
        rest = [abs(r["rest_db"]) for r in rows]
        result[str(setting)] = {
            "median_db": median(change),
            "right_direction": sum(x * setting > 0 for x in change),
            "within_2db": sum(abs(x - setting) <= 2 for x in change),
            "median_abs_rest_db": median(rest),
            "max_abs_rest_db": max(rest),
        }
    return result
