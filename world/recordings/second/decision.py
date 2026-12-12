"""Freeze one decision rule per class using only the development calibration set."""

import argparse
from collections import Counter
from fractions import Fraction

import collection as c
import datasets as d
import numpy as np
import weights

KEYS = ("siren", "horn")
GROUPS = dict(zip(KEYS, list(c.fs.GROUPS)[:2], strict=True))
WIDTH = len(weights.SIREN)
TARGET = c.HERE / "thresholds.json"


def clocks(count):
    return (np.arange(count, dtype=np.int64) + 1) * d.STEP + d.ALLOW


def valid(x, n):
    return (x["ns"] <= d.BUDGET) & (clocks(len(x)) < n)


def columns(kind):
    assert kind in KEYS
    return slice(None, WIDTH) if kind == "siren" else slice(WIDTH, None)


def values(kind, x, n):
    # Compare with exact hundredths. A float32 value just below 0.80 is
    # below 0.80, regardless of how it would look when printed.
    normal = x["scores"][:, columns(kind)].max(axis=1).astype("f8")
    assert np.isfinite(normal).all() and (normal >= 0).all() and (normal <= 1).all()
    single = np.floor(normal * 100).astype("i2")
    single[~valid(x, n)] = -1
    pair = np.full(len(single), -1, dtype="i2")
    pair[1:] = np.minimum(single[1:], single[:-1])
    return single, pair


def flags(kind, x, n, thresholds):
    h = thresholds[kind]["single"]
    p = thresholds[kind]["consecutive"]
    assert isinstance(h, int) and isinstance(p, int) and 1 <= p <= h <= 101
    single, pair = values(kind, x, n)
    return (single >= h) | (pair >= p)


def search(peaks, by, targets):
    """Find the exact optimum without searching 10,201 times per category.

    Zero off-class hits sets an independent lower bound on each threshold.
    At those bounds every eligible positive vote is already present. Moving
    either threshold up can only lose votes. Find the highest single value
    retaining those votes, then the highest feasible pair given that single.
    All uploader weights are strictly positive.
    """
    assert len(targets) == len(peaks) == len(by) and peaks.shape[1:] == (2, 2)
    pos = np.asarray(targets, dtype=bool)
    assert pos.any() and not pos.all()
    minimum = np.maximum(1, peaks[~pos].max(axis=(0, 1)) + 1)
    h0, p0 = map(int, minimum)
    assert p0 <= h0 <= 101
    single, pair = peaks[pos].transpose(2, 0, 1)
    maxima = (single >= h0) | (pair >= p0)
    required = single[maxima & (pair < p0)]
    high = int(required.min(initial=101))
    required = pair[maxima & (single < high)]
    low = min(high, int(required.min(initial=101)))
    assert h0 <= high <= 101 and p0 <= low <= high
    chosen = (peaks[:, :, 0] >= high) | (peaks[:, :, 1] >= low)
    assert not chosen[~pos].any() and np.array_equal(maxima, chosen[pos])
    users = [author for author, positive in zip(by, targets, strict=True) if positive]
    total = Counter(users)
    score = sum(
        Fraction(int(wins.sum()), total[author]) for author, wins in zip(users, maxima, strict=True)
    ) / len(total)
    return {
        "single": high,
        "consecutive": low,
        "minimum_single": h0,
        "minimum_pair": p0,
        "uploader_weight": str(score),
        "hits": maxima.sum(axis=0).tolist(),
        "uploaders": len(total),
        "files": len(users),
        "off_target": len(pos) - len(users),
    }


def choose(records, catalog, data, selection_code):
    rows = c.subset("tune")
    assert len(rows) == 386 and len(records) == len(catalog) == len(rows) * 2
    for j, row in enumerate(rows):
        for level in range(2):
            ix = 2 * j + level
            sid, n = catalog[ix]
            assert sid == 2 * row["id"] + level and n == catalog[2 * j][1] > 0
            assert len(records[ix]) == n // d.STEP
    results = {}
    for key, group in GROUPS.items():
        peaks = [
            tuple(int(v.max(initial=-1)) for v in values(key, x, length))
            for x, (_, length) in zip(records, catalog, strict=True)
        ]
        results[key] = search(
            np.asarray(peaks, dtype="i2").reshape(-1, 2, 2),
            [r["by"] for r in rows],
            [r["group"] == group for r in rows],
        )
    return {
        "protocol": c.fs.sha((c.HERE / "PROTOCOL.md").read_bytes()),
        "dev": c.fs.sha(c.FROZEN.read_bytes()),
        "selection_code": selection_code,
        "tune": c.fs.sha(data),
        "unit": "one hundredth",
        "thresholds": results,
    }


def controls():
    rng = np.random.default_rng(116)
    # An exhaustive comparison against every legal threshold pair, including
    # the two disabled branches. Vary the loud and quiet detections independently.
    h, p = np.tril_indices(101)
    h += 1
    p += 1
    for sample in range(35):
        v = rng.integers(-1, 101, size=(11, 2, 2))
        v[:, :, 1] = np.minimum(v[:, :, 1], v[:, :, 0])
        if sample == 0:
            v.fill(100)
        if sample == 1:
            v.fill(-1)
        target = np.arange(11) < 6
        chosen = search(v, ["a", "a", "b", "b", "b", "c", "m", "n", "o", "p", "q"], target)
        hits = (v[None, :, :, 0] >= h[:, None, None]) | (v[None, :, :, 1] >= p[:, None, None])
        total = hits[:, :6].sum(axis=2)
        ok = ~hits[:, 6:].any(axis=(1, 2))
        score = total @ np.array([3, 3, 2, 2, 2, 6])
        count = total.sum(axis=1)
        order = np.lexsort((p, h, count, score, ok))
        best = order[-1]
        assert chosen["single"] == h[best] and chosen["consecutive"] == p[best]
        assert Fraction(chosen["uploader_weight"]) == Fraction(int(score[best]), 18)
    x = np.zeros(7, dtype=[("ns", "<u8"), ("scores", "<f4", (7,))])
    x["ns"] = 1
    x["scores"][:, 0] = [0.25, 0.25, 0.99, 0.25, 0.25, 0.99, 0.95]
    x["ns"][[0, 2, 4, 5]] = [d.BUDGET, d.BUDGET + 1, d.BUDGET + 1, 5]
    limits = {"siren": {"single": 95, "consecutive": 25}, "horn": {"single": 1, "consecutive": 1}}
    assert flags("siren", x, int(clocks(len(x))[-1]), limits).tolist() == [
        False,
        True,
        False,
        False,
        False,
        True,
        False,
    ]
    assert not flags("horn", x, 100000, limits).any()
    assert not flags("siren", x[:0], 20, limits).any()
    assert not flags("siren", x[:1], d.STEP + d.ALLOW, limits).any()
    assert not flags("siren", x[:2], 2 * d.STEP + d.ALLOW, limits).any()
    print("35 exhaustive optima, causal time, deadline, class and short-file controls passed.")


def freeze():
    import run

    source = c.OUT / "tune"
    receipt = c.read(source / "receipt.json")
    raw = (source / "decisions.bin").read_bytes()
    assert receipt["phase"] == "tune" and receipt["received"] == c.fs.sha(raw)
    assert receipt["worker"] == c.fs.sha(run.SEAL.read_bytes())
    catalog = receipt["catalog"]
    records = list(run.parse(raw, catalog))
    proposal = choose(records, catalog, raw, c.fs.sha((c.HERE / "decision.py").read_bytes()))
    c.lock(TARGET, proposal)
    print(c.fs.dump(proposal))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions.")
    controls()
    if args.freeze:
        freeze()
