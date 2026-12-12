"""Read the bounded vCPU recorder and intersect spans with actual QNX gaps."""

import hashlib
import itertools
import struct
from collections import Counter

REGIONS = ("other", "timer", "wake_lock", "hypervisor", "exit_lock")
CAPACITY = 131072
HEADER = struct.Struct("<20Q")
POINT = struct.Struct("<4Q")
INTERVAL = 12_000_000
ASSIGN = 3_000_000


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def number(x):
    if type(x) is not int or not 0 <= x < 2**64:
        raise ValueError("Invalid counter")
    return x


def unpack(raw):
    if len(raw) != HEADER.size + CAPACITY * POINT.size:
        raise ValueError("Wrong recorder length")
    head = HEADER.unpack_from(raw)
    if not 0 <= head[2] <= CAPACITY:
        raise ValueError("Clock recorder overflow")
    end = HEADER.size + POINT.size * head[2]
    if raw[end:].strip(b"\0"):
        raise ValueError("Events after the declared end of the log")
    points = [list(r) for r in POINT.iter_unpack(raw[HEADER.size : end])]
    record = {"header": list(head), "spans": points, "raw_sha256": digest(raw)}
    validate(record)
    return record


def validate(record):
    h = [number(x) for x in record["header"]]
    points = record["spans"]
    assert len(h) == 20 and h[:4] == [1, CAPACITY, len(points), 0] and len(points) <= CAPACITY
    numer, denom, _, floor, first, last = h[4:10]
    assert 0 < numer <= 2**32 and 0 < denom <= 2**32 and first < last
    assert floor == (2_000_000 * denom + numer - 1) // numer
    counts, totals = h[10:15], h[15:20]
    assert min(counts) > 0 and min(totals) > 0 and sum(totals) == last - first
    remaining = counts.copy()
    times = totals.copy()
    buf = bytearray(HEADER.size + CAPACITY * POINT.size)
    HEADER.pack_into(buf, 0, *h)
    previous = first
    for i, point in enumerate(points):
        lo, hi, phase, wanted = [number(v) for v in point]
        assert previous <= lo < hi <= last and hi - lo >= floor and phase < len(REGIONS)
        assert phase == 1 or wanted == 0
        previous = hi
        remaining[phase] -= 1
        times[phase] -= hi - lo
        POINT.pack_into(buf, HEADER.size + i * POINT.size, *point)
    for n, t in zip(remaining, times, strict=True):
        assert n >= 0 and 0 <= t <= n * (floor - 1)
    assert digest(buf) == record["raw_sha256"]


def ns(ticks, numer, denom):
    return (ticks * numer + denom // 2) // denom


def calibration(record, brackets):
    """Check the counter scale and bracket absolute QNX cycles from the host."""
    validate(record)
    numer, denom, base, _, first, last = record["header"][4:10]
    assert len(brackets) == 2
    bounds = []
    anchors = []
    last_host = -1
    for pair in brackets:
        start, end = number(pair["start"]), number(pair["end"])
        clock = pair["guest"]
        lo, hi, reading, hz = [number(clock[k]) for k in ("lo", "hi", "ns", "hz")]
        assert hz * numer == 1_000_000_000 * denom
        assert last_host < start <= lo + base <= hi + base <= end and first < lo <= hi < last
        last_host = end
        assert ns(hi - lo, numer, denom) <= 50_000
        # Outward rounding keeps the full counter bracket.
        bounds.append((reading - (hi * numer + denom - 1) // denom, reading - lo * numer // denom))
        anchors.append(reading - ns(hi + lo, numer, 2 * denom))
    assert abs(anchors[1] - anchors[0]) <= 100_000
    return {
        "origin_ns": anchors[0],
        "drift_ns": anchors[1] - anchors[0],
        "lower_ns": min(x for x, _ in bounds),
        "upper_ns": max(y for _, y in bounds),
    }


def overlaps(record, windows, origin):
    """The largest single overlap wins. Ties favor the earliest region."""
    num, den = record["header"][4:6]
    table = []
    for i, (a, b, region, wanted) in enumerate(record["spans"]):
        start, end = ns(a, num, den) + origin, ns(b, num, den) + origin
        if region == 1:
            start += wanted
        if end > start:
            table.append((start, end, REGIONS[region], i))
    results = []
    cursor = 0
    prior = None
    for left, right in windows:
        assert right - left > INTERVAL and (prior is None or left >= prior)
        prior = right
        while cursor < len(table) and table[cursor][1] <= left:
            cursor += 1
        longest = 0
        label = "unassigned"
        index = None
        i = cursor
        while i < len(table) and table[i][0] < right:
            start, end, name, ref = table[i]
            overlap = min(end, right) - max(start, left)
            if overlap > longest:
                longest = overlap
                index = ref
                if longest >= ASSIGN:
                    label = name
            i += 1
        results.append({"region": label, "span": index, "overlap_ns": longest})
    return results


def join(record, clocks, values):
    """Bind every late interval to both clocks and show sensitivity to clock error."""
    cal = calibration(record, clocks)
    assert (
        len(values) > 1
        and clocks[0]["guest"]["ns"] < values[0] < values[-1] < clocks[-1]["guest"]["ns"]
    )
    windows = []
    ticks = []
    for tick, (left, right) in enumerate(itertools.pairwise(values), 1):
        assert right > left
        if right - left > INTERVAL:
            windows.append((left, right))
            ticks.append(tick)
    results = overlaps(record, windows, cal["origin_ns"])
    low = overlaps(record, windows, cal["lower_ns"])
    high = overlaps(record, windows, cal["upper_ns"])
    for j, (tick, window, r, a, b) in enumerate(zip(ticks, windows, results, low, high, strict=True)):
        r.update(
            tick=tick,
            from_ns=window[0],
            until_ns=window[1],
            changes=len({(x["span"], x["region"]) for x in (r, a, b)}) > 1,
            lower=a,
            upper=b,
        )
    return {
        "clocks": cal,
        "gaps": results,
        "counts": dict(Counter(x["region"] for x in results)),
        "sensitive": sum(x["changes"] for x in results),
    }
