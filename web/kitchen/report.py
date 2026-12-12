"""Independent reconstruction of the mixtures, source positions, scores and QNX routes."""

import argparse
import io
import json
import re
import statistics
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np
import study as s

N = s.N
BUNDLE = s.PUBLIC / "comparison.zip"
CATALOG = s.SITE / "catalog.json"
SUMMARY = s.PUBLIC / "summary.json"


def mixture(line, bed, level):
    # After stereo downmix these are multiples of 2^-16. The sum of their squares fits
    # in 53 bits, so vectorized and sequential reductions are identical.
    assert line.shape == bed.shape == (N, 2)
    x = line.mean(axis=1, dtype=float)
    assert np.var(x) >= 1e-7 and level in s.LEVELS
    rms = lambda y: float(np.sqrt(np.square(y, dtype=float).mean()))
    y = bed.astype(float) + (x * (rms(bed) / rms(x) * 10 ** (level / 20)))[:, None]
    y *= min(1.0, 0.5 / float(np.max(abs(y))))
    return y.astype("<f4")


def score(x, y):
    ref = x[: N - 64].mean(axis=1, dtype=float)
    est = y[: N - 64].mean(axis=1, dtype=float)
    ref -= ref.mean()
    est -= est.mean()
    projected = ref * (np.sum(est * ref) / np.sum(ref * ref))
    noise = est - projected
    a, b = np.sum(projected**2), np.sum(noise**2)
    return float(10 * np.log10(a / b)) if a > 0 and b > 0 else None


def analyze(take, pcm):
    assert take["schema"] == 1 and take["scene"] == "kitchen_mix" and take["engine"] == "onnxruntime"
    assert take["first"] == 0 and take["blocks"] == 1000
    ticks = take["ticks"]
    assert 1000 <= len(ticks) <= 3800 and ticks[0][:2] == [0, 0] and ticks[-1][0] == 999
    assert pcm.shape == (N, 2) and abs(pcm).max() <= 0.501188
    times = []
    fresh = []
    late = []
    previous = -1
    for row in ticks:
        pos, t, lane, warning, peak = row
        assert all(type(x) is int for x in row[:4]) and 0 <= lane <= 2 and 0 <= warning <= 6
        assert previous <= pos <= previous + 1 and 0 <= peak <= 0.501188
        if times:
            assert times[-1] < t
            if t - times[-1] > 12000000:
                late.append({"pos": pos, "ns": t - times[-1]})
        times.append(t)
        if pos > previous:
            fresh.append(row)
            previous = pos
    assert np.array_equal(np.max(abs(pcm.reshape(1000, 192)), axis=1), [r[4] for r in fresh])
    at = start = back = None
    small = raw = 0
    if (event := take["event"]) is not None:
        assert event["kind"] == "kill" and type(event["ns"]) is int and 0 < event["ns"] <= times[-1]
        ns = event["ns"]
        j = int(np.searchsorted(times, ns))
        a, b = ticks[j - 1], ticks[j]
        at = (a[0] + (b[0] - a[0]) * (ns - a[1]) / (b[1] - a[1])) * 6
        start = next((p for p, t, k, _, _ in fresh if ns <= t <= ns + 42000000 and k != 2), None)
        if start is not None:
            back = next((r[0] for r in fresh[start:] if r[2] == 2), None)
            small = sum(r[2] == 1 for r in fresh[start:back])
            raw = sum(r[2] == 0 for r in fresh[start:back])
    return {
        "lanes": [sum(r[2] == n for r in fresh) for n in range(3)],
        "late": late,
        "holds": len(times) - 1000,
        "overrides": sum(r[3] > 0 for r in fresh),
        "max": int(np.diff(times).max()),
        "silent": sum(r[4] == 0 for r in fresh),
        "at": at,
        "start": start,
        "back": back,
        "small": small,
        "raw": raw,
    }


def inputs():
    small = {"line-14.wav", "bed.wav"}
    rest = {"before.wav", "target.wav", *(f"line-{i}.wav" for i in s.OTHER)}
    return small, rest


def outputs(i, d, t):
    key = s.name(i, d, t)
    return key + ".wav", key + ".json"


def layout():
    small, rest = inputs()
    rest.add("run.json")
    for job in s.slots():
        (small if job[0] == 14 else rest).update(outputs(*job))
    return small, rest


def gather():
    def read(file):
        return json.loads(file.read_bytes())

    start = read(s.WORK / "start.json")
    assert start == read(s.WORK / "finish.json")
    assert start["files"] == s.identity()
    data = {k: (s.INPUT / k).read_bytes() for k in set.union(*inputs())}
    retries = {}
    for job in s.slots():
        key = s.name(*job)
        d = s.WORK / key
        receipt = read(d / "completed.json")
        assert re.fullmatch("attempt-[a-zA-Z0-9]{6}", receipt["directory"])
        directory = d / receipt["directory"]
        assert directory.resolve() == directory
        retries[key] = []
        for attempt in sorted(d.glob("attempt-*")):
            if attempt == directory:
                continue
            assert not (attempt / "trial.json").exists()
            retries[key].append(
                {
                    "attempt": attempt.name,
                    "last_files": {
                        f.name: s.sha(f.read_bytes()) for f in attempt.iterdir() if f.is_file()
                    },
                }
            )
        index, level, tick = job
        assert read(directory / "job.json") == {
            "name": key,
            "index": index,
            "level": level,
            "tick": tick,
        }
        trial = read(directory / "trial.json")
        trial["chrome"] = receipt["chrome"]
        trial["input_sha256"] = s.sha((directory / "input.f32").read_bytes())
        wav, log = outputs(*job)
        x = np.frombuffer((directory / "output.f32").read_bytes(), dtype="<f4").reshape(N, 2)
        data[wav] = s.wave(x)
        data[log] = s.as_json(trial)
    data["run.json"] = s.as_json(dict(**start, interruptions={k: v for k, v in retries.items() if v}))
    return data


def audit(data):
    site, rest = layout()
    assert set(data) == site | rest
    ledger = s.ledger()
    for i, row in ledger.items():
        assert s.sha(data[f"line-{i}.wav"]) == row["wav_sha256"][row["scene"]["target_dry_stem"]]
    hashes = ledger[14]["wav_sha256"]
    assert s.sha(data["before.wav"]) == hashes["mix_binaural.wav"]
    assert s.sha(data["target.wav"]) == hashes["stems/target_speech.wav"]
    original, target, bed = map(s.pcm, (data[k] for k in ("before.wav", "target.wav", "bed.wav")))
    assert np.array_equal(original - target, bed) and np.array_equal(bed + target, original)
    start = json.loads(data["run.json"])
    assert start["files"] == s.identity()
    assert start["guest"] == {
        "guest": "QNX 8.0.0 QEMU_virt",
        "count": 123,
        "app": start["files"]["docs/evidence/field/build.json"],
        "controller": start["files"]["phone/index.html"],
    }
    results = []
    pairs = {}
    for i, d, tick in s.slots():
        key = s.name(i, d, tick)
        wav, log = outputs(i, d, tick)
        trial = json.loads(data[log])
        out = s.pcm(data[wav])
        assert data[wav] == s.wave(out)
        line = s.pcm(data[f"line-{i}.wav"])
        room = mixture(line, bed, d)
        assert trial["input_sha256"] == s.sha(room.tobytes()), key
        m = analyze(trial["take"], out)
        assert m == trial["metrics"], key
        a, b = score(line, room), score(line, out[64:])
        delta = b - a if a is not None and b is not None else None
        for computed, shown in zip(
            (a, b, delta), [trial[k] for k in ("before", "after", "delta")], strict=True
        ):
            assert computed == shown or (
                computed is not None and shown is not None and abs(computed - shown) < 1e-7
            )
        r = trial["replacement"]
        if not tick:
            assert not r and m["at"] is None
        if r:
            assert r["serial"] >= 1 and min(r["old"], r["new"]) > 1 and r["old"] != r["new"]
        verified = bool(tick and r and m["at"] is not None)
        assert trial["verified"] is verified
        result = dict(
            name=key,
            index=i,
            voice_db=d,
            target_ms=tick * 6,
            chrome=trial["chrome"],
            verified=verified,
            on_target=verified and abs(m["at"] - tick * 6) <= 60,
            before=a,
            after=b,
            delta=delta,
            **m,
        )
        results.append(result)
        if i != 14:
            pairs.setdefault(i, {})[tick] = delta
    changes = [
        {
            "index": i,
            "steady": pair[0],
            "restart": pair[400],
            "difference": pair[400] - pair[0] if None not in pair.values() else None,
        }
        for i, pair in pairs.items()
    ]

    def center(key):
        vals = [row[key] for row in changes if row[key] is not None]
        return {
            "count": len(vals),
            "median": statistics.median(vals) if vals else None,
            "higher": sum(x > 0 for x in vals),
            "lower": sum(x < 0 for x in vals),
        }

    summary = {
        "runs": len(results),
        "packets": len(results) * 1000,
        "requests": sum(bool(r["target_ms"]) for r in results),
        "replacements": sum(r["verified"] for r in results),
        "within_60ms": sum(r["on_target"] for r in results),
        "held": sum(r["holds"] for r in results),
        "late": sum(len(r["late"]) for r in results),
        "longest_ms": max(r["max"] for r in results) / 1e6,
        "overrides": sum(r["overrides"] for r in results),
        "zero": sum(r["silent"] for r in results),
        "interruptions": start["interruptions"],
        "comparisons": {key: center(key) for key in ("steady", "restart", "difference")},
        "paired": changes,
        "trials": results,
        "files": {k: s.sha(data[k]) for k in sorted(data)},
    }
    catalog = {
        k: {"path": "audio/kitchen/" + k, "bytes": len(data[k]), "sha256": summary["files"][k]}
        for k in sorted(site)
    }
    return summary, catalog


def archive(data):
    raw = io.BytesIO()
    with ZipFile(raw, "w") as z:
        for k in sorted(layout()[1]):
            z.writestr(ZipInfo(k), data[k], compress_type=ZIP_DEFLATED, compresslevel=4)
    return raw.getvalue()


def check():
    site, rest = layout()
    data = {k: (s.SITE / k).read_bytes() for k in site}
    with ZipFile(BUNDLE) as z:
        assert set(z.namelist()) == rest and len(z.namelist()) == len(rest)
        assert all(0 < r.file_size < 1_500_000 for r in z.infolist())
        data.update({k: z.read(k) for k in rest})
    summary, catalog = audit(data)
    summary["archive_sha256"] = s.sha(BUNDLE.read_bytes())
    assert summary == json.loads(SUMMARY.read_bytes()) and catalog == json.loads(CATALOG.read_bytes())
    print(
        "Kitchen signals verified",
        {k: v for k, v in summary.items() if k not in ("files", "trials", "paired")},
    )


def controls():
    x = np.zeros((N, 2), dtype="<f4")
    for i in range(1000):
        x[i * 96, 0] = 0.125
    ticks = [[j, 6000000 * j, 2, 0, 0.125] for j in range(1000)]
    t = {
        "schema": 1,
        "scene": "kitchen_mix",
        "engine": "onnxruntime",
        "first": 0,
        "blocks": 1000,
        "ticks": ticks,
        "event": {"kind": "kill", "ns": 1199500000},
    }
    for j in range(200, 223):
        ticks[j][2] = 1
    ticks[210][2] = 0
    ticks[320][1] += 3000000
    a = analyze(t, x)
    assert a["back"] == 223 and a["small"] == 22 and a["raw"] == 1 and a["at"] == 1199.5
    for index, value in [(0, -1), (1, 0), (2, 4), (3, 7), (4, 0.25)]:
        actual = ticks[66][index]
        ticks[66][index] = value
        try:
            analyze(t, x)
        except AssertionError:
            pass
        else:
            raise AssertionError("Accepted a changed clock, lane, warning or PCM peak")
        ticks[66][index] = actual
    assert len(layout()[0]) == 26 and len(layout()[1]) == 63 and len(list(s.slots())) == 36
    assert s.OTHER == tuple(s.ledger())[1:]
    print("Verified 36 slots, paired order, clock, decision and sample controls.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["controls", "publish", "check"])
    mode = p.parse_args().mode
    if not __debug__:
        p.error("Enable integrity checks.")
    controls()
    if mode == "publish":
        data = gather()
        summary, catalog = audit(data)
        raw = archive(data)
        summary["archive_sha256"] = s.sha(raw)
        for k in sorted(layout()[0]):
            s.put(s.SITE / k, data[k])
        s.put(CATALOG, s.as_json(catalog))
        s.put(BUNDLE, raw)
        s.put(SUMMARY, s.as_json(summary))
    if mode != "controls":
        check()
