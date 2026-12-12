"""Independent audit of the four Arm measurements, including every returned block."""

import re
from statistics import median

import numpy as np

from sources import k, kitchen


def decisions(log, out):
    assert log["schema"] == 1 and log["scene"] == "kitchen_mix"
    assert log["first"] == 0 and log["engine"] == "neon-speech" and log["blocks"] == 1000
    rows = log["ticks"]
    assert 1000 <= len(rows) <= 3800 and rows[0][:2] == [0, 0] and rows[-1][0] == 999
    fresh, late = [], []
    last = -1
    peak = np.max(abs(out.reshape(1000, 192)), axis=1)
    for pos, time, lane, warning, value in rows:
        assert all(type(v) is int for v in (pos, time, lane, warning))
        assert 0 <= lane <= 2 and 0 <= warning <= 6 and 0 <= value <= .501188
        assert time > last and pos in (len(fresh), len(fresh) - 1)
        if last >= 0 and time - last > 12000000:
            late.append([pos, time - last])
        last = time
        if pos == len(fresh):
            assert float(peak[pos]) == value
            fresh.append((time, lane, warning))
    assert len(fresh) == 1000
    return fresh, dict(
        held=len(rows) - 1000,
        late=late,
        silent=int((peak == 0).sum()),
        peak=float(peak.max()),
        lanes=[sum(lane == n for _, lane, __ in fresh) for n in range(3)],
        overrides=sum(w > 0 for _, __, w in fresh),
    )


def event(log, fresh):
    signal = log["event"]
    if signal is None:
        return {}
    assert signal["kind"] == "kill"
    ns = signal["ns"]
    rows = log["ticks"]
    assert type(ns) is int and 0 < ns <= rows[-1][1]
    j = next(i for i, r in enumerate(rows) if r[1] >= ns)
    p, t = rows[j - 1][:2]
    q, u = rows[j][:2]
    at = 6 * (p + (q - p) * (ns - t) / (u - t))
    start = next((i for i, (time, lane, _) in enumerate(fresh)
                  if ns <= time <= ns + 42000000 and lane != 2), None)
    back = None if start is None else next(
        (i for i in range(start, 1000) if fresh[i][1] == 2), None)
    use = [] if start is None else fresh[start:back]
    return dict(
        at_ms=at, start=start, back=back,
        backup=sum(lane == 1 for _, lane, __ in use),
        raw=sum(lane == 0 for _, lane, __ in use),
        return_ms=(fresh[back][0] - ns) / 1e6 if back is not None else None,
    )


def probes(lines, role):
    people = {}
    for raw in lines:
        if not raw.startswith("probe_summary "):
            continue
        assert re.fullmatch(r"probe_summary (?:[a-z]+=[a-z0-9]+ ?)+", raw)
        record = dict(p.split("=", 1) for p in raw.split()[1:])
        pid = int(record["pid"])
        assert pid > 1 and pid not in people and record["role"] == role
        assert record["secured"] == "1" and record["uid"] == record["gid"] == "65534"
        assert all(record[key] in {"1", "13"} for key in ("output", "safety", "mprotect"))
        assert all(record[key] == "1" for key in ("priority", "network", "setuid"))
        assert record["controls"] == "2"
        people[pid] = record
    assert people
    return people


def contexts(lines):
    result = {}
    for raw in lines:
        if not raw.startswith("context "):
            continue
        m = re.fullmatch(r"context pid=(\d+) ok=([01]) checkpoint=(\d+) steps=(\d+) elapsed=(\d+)", raw)
        assert m
        pid, ok, checkpoint, steps, elapsed = map(int, m.groups())
        assert pid not in result and pid > 1 and 0 <= steps <= 72 and elapsed > 0
        if ok:
            assert (checkpoint + 1) % 8 == 0 and checkpoint < 1000
        result[pid] = dict(ok=bool(ok), checkpoint=checkpoint, steps=steps, elapsed_ns=elapsed)
    return result


def evaluate(job, pair, proof, body, workers, small, saved):
    voice, mix = pair
    key = k.name(*job)
    assert proof["name"] == key and k.sha(mix.tobytes()) == proof["input"]
    assert k.sha(body) == proof["output"] and len(body) == k.N * 8
    out = np.frombuffer(body, dtype="<f4").reshape(k.N, 2)
    assert np.isfinite(out).all() and abs(out).max() <= .501188
    fresh, stats = decisions(proof["take"], out)
    a, b = proof["before"], proof["after"]
    assert all(type(n) is int and n >= 0 for row in (a, b) for n in row.values())
    for field in ("tx_drops", "trace_lost", "invalid_input"):
        assert a[field] == b[field]
    assert b["source_sessions"] == a["source_sessions"] + 1
    assert 1000 <= b["source_blocks"] - a["source_blocks"] <= 1016
    assert b["blocks"] - a["blocks"] >= len(proof["take"]["ticks"])
    assert a["ai_pid"] in workers and b["ai_pid"] in workers
    assert a["small_pid"] == b["small_pid"] and b["small_pid"] in small
    hit = event(proof["take"], fresh)
    tick = job[2]
    replacement = proof["replacement"]
    if replacement:
        assert tick and hit
        assert a["ai_pid"] == replacement["old"] != replacement["new"] == b["ai_pid"]
        assert b["restarts"] == a["restarts"] + 1
        assert b["action_serial"] == replacement["serial"] == a["action_serial"] + 1
    if not tick:
        assert not hit and not replacement and a["ai_pid"] == b["ai_pid"]
        assert a["action_serial"] == b["action_serial"]
    replay = saved.get(b["ai_pid"]) if replacement else None
    if replay and replay["ok"] and hit.get("back") is not None:
        # The model cannot supply a live block before it has processed this prefix.
        assert hit["back"] >= replay["checkpoint"] + replay["steps"] + 1
    room = kitchen.score(voice, mix)
    processed = kitchen.score(voice, out[64:])
    return dict(name=key, index=job[0], db=job[1], target_ms=tick*6, verified=bool(replacement),
                input=proof["input"], output=proof["output"], context=replay,
                on_time=bool(replacement and abs(hit["at_ms"] - tick*6) <= 60),
                change=(processed-room if None not in (processed, room) else None),
                **stats, **hit)


def stats(nums):
    good = [n for n in nums if n is not None]
    if not good:
        return dict(n=0)
    return dict(n=len(good), lo=min(good), median=median(good), hi=max(good))


def compare(rows):
    by_key = {r["name"]: r for r in rows}
    requests = [r for r in rows if r["target_ms"]]
    losses = {}
    for row in requests:
        steady = by_key.get(k.name(row["index"], row["db"], 0))
        if steady and None not in (row["change"], steady["change"]):
            losses[row["name"]] = row["change"] - steady["change"]
    extra = [losses.get(k.name(i, 0, 400)) for i in k.OTHER]
    logged = [r["context"] for r in requests if r["context"]]
    return dict(
        n=len(rows), requested=len(requests), verified=sum(r["verified"] for r in requests),
        on_time=sum(r["on_time"] for r in requests),
        restored=sum(item["ok"] for item in logged),
        attempted=len(logged), steps=stats([item["steps"] for item in logged]),
        replay_ms=stats([item["elapsed_ns"]/1e6 for item in logged]),
        time_to_main=stats([r.get("return_ms") for r in requests]),
        backup=stats([r.get("backup") for r in requests]),
        raw=sum(r.get("raw", 0) for r in requests),
        zero=sum(r["silent"] for r in rows),
        held=sum(r["held"] for r in rows),
        warning=sum(r["overrides"] for r in rows),
        peak=max(r["peak"] for r in rows),
        late=sum(len(r["late"]) for r in rows),
        longest_late_ms=max((t for r in rows for _, t in r["late"]), default=0)/1e6,
        pairs=losses, additional=stats(extra), all=stats(list(losses.values())),
    )


def summarize(boots):
    cross = []
    for i, j in ((0, 1), (3, 2)):
        old, new = boots[i]["metrics"], boots[j]["metrics"]
        paired = {}
        for reader in k.OTHER:
            key = k.name(reader, 0, 400)
            a, b = old["pairs"].get(key), new["pairs"].get(key)
            if a is not None and b is not None:
                paired[key] = b - a
        measure = stats(list(paired.values()))
        pos = sum(x > 0 for x in paired.values())
        cross.append(dict(control=i+1, feature=j+1, differences=paired, stats=measure, positive=pos,
                          negative=sum(x < 0 for x in paired.values()),
                          pass_pair=len(paired)==12 and pos>=9 and measure["median"]>=1))
    return dict(
        boots=boots, pairs=cross,
        listening=(
            all(p["pass_pair"] for p in cross)
            and all(b["metrics"]["verified"] == 21 and b["metrics"]["zero"] == 0 for b in boots)
            and all(b["metrics"]["time_to_main"]["n"] == 21 and b["metrics"]["time_to_main"]["hi"] < 350
                    for b in boots if b["enabled"])
        ),
    )
