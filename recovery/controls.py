"""Artificial records only. Exercise scoring with known errors. Never publish fixtures."""

import copy

import numpy as np

from evidence import JOBS, SIZE, delta, pack, unpack
from inspect_take import contexts, decisions, event, evaluate, probes, summarize
from sources import k


def reject(call):
    try:
        call()
    except (AssertionError, ValueError, KeyError):
        return
    raise AssertionError("Invalid evidence was accepted")


def samples():
    seed = np.random.default_rng(72117)
    audio = seed.uniform(-.45, .45, size=(k.N, 2)).astype("<f4")
    peak = np.max(abs(audio.reshape(1000, 192)), axis=1)
    line = seed.uniform(-.4, .4, size=(k.N, 2)).astype("<f4")
    mix = (line + audio) * .5
    rows = [[i, i * 6000000 + (12000000 if i >= 460 else 0),
             1 if 400 <= i < 422 else 2, 1 if i == 600 else 0, float(peak[i])] for i in range(1000)]
    rows.insert(460, [459, 459 * 6000000 + 2000000, 2, 0, .125])
    at = 399 * 6000000 + 1000000
    take = dict(schema=1, scene="kitchen_mix", engine="neon-speech", blocks=1000, first=0,
                ticks=rows, event=dict(kind="kill", ns=at))
    a = dict(tx_drops=0, trace_lost=0, invalid_input=0, source_sessions=0, source_blocks=0,
             ai_pid=18, small_pid=37, blocks=0, restarts=0, action_serial=0)
    b = dict(a, ai_pid=26, blocks=1002, source_sessions=1, source_blocks=1001, restarts=1,
             action_serial=1)
    record = dict(name=k.name(1, 0, 400), input=k.sha(mix.tobytes()), output=k.sha(audio.tobytes()),
                  take=take, before=a, after=b, replacement=dict(old=18, new=26, serial=1))
    checked = "probe_summary pid=18 role=big secured=1 uid=65534 gid=65534 " + \
              "output=13 safety=13 mprotect=13 priority=1 network=1 setuid=1 controls=2"
    big = probes([checked, checked.replace("pid=18", "pid=26")], "big")
    small = probes([checked.replace("pid=18 role=big", "pid=37 role=small")], "small")
    reject(lambda: probes([checked.replace("secured=1", "secured=0")], "big"))
    log = "context pid=26 ok=1 checkpoint=399 steps=21 elapsed=23456700"
    context = contexts([log])
    reject(lambda: contexts([log, log]))
    reject(lambda: contexts([log.replace("steps=21", "steps=80")]))

    def measure(item):
        return evaluate((1, 0, 400), (line, mix), item, audio.tobytes(), big, small, context)

    r = measure(record)
    assert r["verified"] and r["on_time"] and r["at_ms"] == 2395
    assert r["return_ms"] == 137 and r["backup"] == 22 and r["raw"] == 0
    assert r["held"] == 1 and r["late"] == [[460, 16000000]] and r["overrides"] == 1
    assert r["context"]["ok"]
    for field, change in (("input", "bad"), ("output", "bad")):
        reject(lambda: measure(dict(record, **{field: change})))
    for key, value in ((0, 938), (1, -15), (2, 3), (3, 7), (4, .505)):
        edited = copy.deepcopy(record)
        edited["take"]["ticks"][601][key] = value
        reject(lambda: measure(edited))
    fresh, _ = decisions(take, audio)
    assert event(dict(take, event=None), fresh) == {}
    delayed = fresh[:399] + [(t, 1, w) for t, _, w in fresh[399:]]
    assert event(take, delayed)["return_ms"] is None
    no_signal = dict(record, replacement=None, take=dict(take, event=None))
    assert not measure(no_signal)["verified"]


def archive():
    bodies = {key: bytes([i]) * SIZE for i, key in enumerate(JOBS)}
    assert unpack(pack({"fake": True}, bodies)) == ({"fake": True}, bodies)
    reject(lambda: delta(bytes(100), bytes(SIZE)))


def rules():
    def boot(enabled):
        changes = {k.name(i, 0, 400): (0.0 if enabled else -1.2) for i in k.OTHER}
        return dict(enabled=enabled, metrics=dict(verified=21, zero=0, pairs=changes,
                                                  time_to_main=dict(n=21, hi=349.9)))
    group = [boot(n) for n in (False, True, True, False)]
    assert summarize(group)["listening"]
    for field, bad in (("verified", 20), ("zero", 1), ("time_to_main", {"hi": 350, "n": 21})):
        short = copy.deepcopy(group)
        short[1]["metrics"][field] = bad
        assert not summarize(short)["listening"]
    for n in range(4):
        group[2]["metrics"]["pairs"][k.name(k.OTHER[n], 0, 400)] = -2
    assert not summarize(group)["listening"]


if __name__ == "__main__":
    samples()
    archive()
    rules()
    print("PASS test signals, exact timing, missed return, altered proof, recovery limits and lossless archive.")
