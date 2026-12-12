"""Known correlated signals catch alignment, reference order and leakage errors."""

import math
import sys
from copy import deepcopy
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "qnx"))
from fader_math import DELAY, LENGTH, ORDERS, TRIM, N, fit, moments, summary


def invalid(fn, *values):
    try:
        fn(*values)
    except (AssertionError, ValueError):
        return
    raise AssertionError("Bad statistics accepted")


def check():
    assert len(ORDERS) == len(set(ORDERS)) == 6 and TRIM == 8000 and LENGTH == 71904
    rng = np.random.default_rng(43012000)
    t, background, side = rng.normal(0, 0.02, (3, N))
    r = background + t * 0.6
    x = np.stack([t + r + side, t + r - side], axis=1)
    outputs = {}
    for value in ORDERS[0]:
        wet = t * (10 ** (value / 20)) + r + 0.04
        y = np.stack([wet + side, wet - side], axis=1)
        y = np.roll(y, DELAY, axis=0)
        # Start-up samples must not influence the estimated slopes.
        y[: TRIM + DELAY] = 0.7
        outputs[value] = y
    raw = moments(x, t, outputs)
    s = fit(raw)
    for k in ["-6", "0", "6"]:
        assert math.isclose(s[k]["target"], 10 ** (int(k) / 20), abs_tol=1e-8)
        assert math.isclose(s[k]["rest"], 1, abs_tol=1e-8)
        assert s[k]["residual_energy"] < 1e-9
    report = summary([s] * 5)
    for k in ["-6", "6"]:
        assert report[k]["right_direction"] == report[k]["within_2db"] == 5
        assert abs(report[k]["median_db"] - int(k)) < 1e-8
        assert report[k]["median_abs_rest_db"] < 1e-8
    assert report["negative_target"] == report["negative_rest"] == 0
    # A global gain raises BOTH sources. Inverting one return must also be visible.
    loud = {k: np.roll(x * (10 ** (k / 20)) * (-1 if k == 6 else 1), DELAY, axis=0) for k in outputs}
    report = summary([fit(moments(x, t, loud))])
    assert report["negative_target"] == report["negative_rest"] == 1
    assert abs(report["6"]["median_abs_rest_db"] - 6) < 1e-8
    invalid(moments, x[1:], t, outputs)
    invalid(fit, moments(x, x.mean(axis=1) / 2, outputs))
    invalid(fit, moments(x, t, {0: outputs[0]}))
    damaged = deepcopy(raw)
    damaged["returns"]["6"]["output2"] = 0
    invalid(fit, damaged)
    damaged = deepcopy(raw)
    damaged["target2"] = math.nan
    invalid(fit, damaged)
    print("PASS known ±6 dB moves, leakage, phase reversal, alignment and invalid controls")


if __name__ == "__main__":
    check()
