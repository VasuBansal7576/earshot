"""Compact guest score archive. Audit uses numpy and the existing FSD50K evidence only."""

import io
import json
import struct
import zipfile

import collection as c
import datasets as d
import decision
import numpy as np
import report as rules
import run
import weights

FIELD = d.FIELD / "second"
ARCHIVE = FIELD / "windows.zip"
CLIPS = ("tune", "check", "eval")
SHARED = [
    "worker.json",
    "reference/upstream.json",
    "reference/host.json",
    "reference/conversion.json",
    "reference/truth.f32",
    "reference/subset.bin",
    "generated/onsets.json",
]
FILES = SHARED + [
    f"{phase}/{name}" for phase in run.PHASES for name in ["receipt.json", "decisions.bin"]
]
FILES += [f"{phase}/{name}" for phase in ("tune", "check") for name in ("baseline.bin", "inputs.json")]
EXTRA = [f"{phase}/energy.json" for phase in CLIPS]


def base_timing(codes):
    return {
        "siren": codes.find(1),
        "horn": codes.find(4),
        "any": next((i for i, v in enumerate(codes) if v), -1),
    }


def earlier(phase, items):
    if phase == "eval":
        guest, signals, stream, _ = rules.unpack(rules.TAPE.read_bytes())
        assert guest["probe"] == items["baseline"]
        raw = b"EAR1" + stream.getvalue()
    else:
        signals = json.loads(items[phase + "/inputs.json"])
        raw = items[phase + "/baseline.bin"]
        assert raw[:4] == b"EAR1"
        stream = io.BytesIO(raw[4:])
    receipt = json.loads(items[phase + "/receipt.json"])
    assert receipt["rules"] == c.fs.sha(raw)
    output = []
    rows = c.subset(phase)
    for row, entry in zip(rows, signals["clips"], strict=True):
        assert entry["id"] == row["id"] and 0 < entry["frames"] <= 16000 * 31
        assert len(entry["pcm_sha256"]) == len(entry["original_sha256"]) == 64
        codes = [rules.trial(stream, entry, i)[0] for i in range(3)]
        assert all(4 not in x for x in codes[:2])
        output.append((entry, [base_timing(x) for x in codes]))
    assert not stream.read(1)
    return output


def points(entry, times):
    n = entry["frames"]
    baseline = [(j + 1) * 96 for mode in times for j in mode.values() if j >= 0]
    samples = d.STEP * np.arange(1, n // d.STEP + 1) + d.ALLOW
    return np.unique(np.clip(np.r_[np.asarray([0, n, *baseline], dtype="i8"), samples], 0, n))


def energy(phase, items):
    path = c.fs.OUT if phase == "eval" else c.OUT / phase
    output = []
    with (path / "inputs.bin").open("rb") as pcm:
        for entry, times in earlier(phase, items):
            sid, n = struct.unpack("<II", pcm.read(8))
            assert (sid, n) == (entry["id"], entry["frames"])
            chunk = pcm.read(2 * n)
            assert c.fs.sha(chunk) == entry["pcm_sha256"]
            raw = np.frombuffer(chunk, dtype="<i2").astype("i8")
            cumulative = np.r_[0, np.cumsum(raw * raw)]
            assert cumulative[-1] == entry["sum_squares"]
            output.append(cumulative[points(entry, times)].tolist())
        assert not pcm.read(1)
    return output


def add(buffer, items):
    with zipfile.ZipFile(buffer, "w") as package:
        for name in FILES + EXTRA:
            info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            package.writestr(info, items[name])


def bundle():
    payload = {name: (c.OUT / name).read_bytes() for name in FILES}
    payload["baseline"] = c.read(c.fs.OUT / "probe.json")
    for phase in CLIPS:
        payload[phase + "/energy.json"] = json.dumps(
            energy(phase, payload), separators=(",", ":")
        ).encode()
    out = io.BytesIO()
    add(out, payload)
    return out.getvalue()


def load(path=ARCHIVE):
    with zipfile.ZipFile(path) as package:
        if (
            package.namelist() != FILES + EXTRA
            or sum(i.file_size for i in package.infolist()) > 64 * 1024**2
        ):
            raise ValueError("Invalid file inventory")
        items = {key: package.read(key) for key in package.namelist()}
    guest, _, _, _ = rules.unpack(rules.TAPE.read_bytes())
    worker = json.loads(items["worker.json"])
    items["baseline"] = guest["probe"]
    assert worker["baseline"] == c.fs.sha(c.fs.dump(guest["probe"]).encode())
    assert worker["files"] == {name: c.fs.sha((c.HERE / name).read_bytes()) for name in run.SOURCE}
    assert worker["role"] == guest["role"]
    assert worker["ort_startup_sha256"] == run.PREAMBLE
    assert worker["model"]["weights_sha256"] == weights.FILES["yamnet.h5"][1]
    assert worker["model"]["map_sha256"] == weights.FILES["classes.csv"][1]
    assert worker["model"]["source"] == weights.REV
    assert len(worker["model"]["sha256"]) == len(worker["program"]) == 64
    return items


def readouts(items, phase):
    record = json.loads(items[phase + "/receipt.json"])
    raw = items[phase + "/decisions.bin"]
    assert c.fs.sha(raw) == record["received"]
    assert record["phase"] == phase and record["worker"] == c.fs.sha(items["worker.json"])
    deployment = record["deployment"]
    assert deployment["app"] == c.fs.sha((d.FIELD / "build.json").read_bytes())
    assert deployment["guest"] == "QNX 8.0.0 QEMU_virt"
    assert deployment["count"] == len(c.read(d.FIELD / "build.json")["deployed"])
    assert record["load_ns"] > 0 and len(record["source"]) == 64
    full = phase == "reference"
    if phase not in ("tune", "reference"):
        assert record["thresholds"] == c.fs.sha(decision.TARGET.read_bytes())
    files = record["catalog"]
    windows = list(run.parse(raw, files, 521 if full else 7))
    assert record["windows"] == sum(map(len, windows))
    assert all(x[0] > 0 and x[1] > 0 for x in files)
    if phase == "tune":
        assert decision.choose(
            windows, files, raw, c.fs.sha((c.HERE / "decision.py").read_bytes())
        ) == c.read(decision.TARGET)
    if full:
        assert files == [[i, len(w)] for i, w in enumerate(d.controls(), 1)]
        assert record["source"] == c.fs.sha(d.reference_input())
        truth = items["reference/truth.f32"]
        upstream = json.loads(items["reference/upstream.json"])
        assert upstream["reference"] == weights.REV and upstream["scores"] == c.fs.sha(truth)
        assert upstream["count"] == record["windows"] == 80
        expected = np.frombuffer(truth, dtype="<f4").reshape(-1, 521)
        all_scores = np.concatenate(windows)["scores"]
        compare = run.ref.diff(expected, all_scores)
        assert compare == record["comparison"]
        host = json.loads(items["reference/host.json"])
        exported = json.loads(items["reference/conversion.json"])
        for v in (compare, host["scores"], exported["scores"]):
            run.ref.require(v, exported["bands"])
        subset = items["reference/subset.bin"]
        assert c.fs.sha(subset) == record["mapping_sha256"]
        detail = np.concatenate(list(run.parse(subset, files)))["scores"]
        assert np.array_equal(detail, all_scores[:, list(weights.SIREN + weights.HORN)])
    return windows, record


def file_records(phase, items, windows, record):
    checks = earlier(phase, items)
    remaining = json.loads(items[phase + "/energy.json"])
    assert len(windows) == len(checks) * 2
    for i, (info, raw, sums) in enumerate(zip(c.subset(phase), checks, remaining, strict=True)):
        entry, base = raw
        n = entry["frames"]
        sid = info["id"]
        assert record["catalog"][2 * i : 2 * i + 2] == [[2 * sid, n], [2 * sid + 1, n]]
        p = points(entry, base)
        assert sums[0] == 0 and sums[-1] == entry["sum_squares"] and len(sums) == len(p)
        assert np.all(np.diff(sums) >= 0) and np.all(np.diff(sums) <= 8192**2 * np.diff(p))
        energy = dict(zip(p.tolist(), sums, strict=True))
        if phase == "eval" and sid in c.fs.EXAMPLES:
            clip = (rules.SITE / f"{sid}.pcm").read_bytes()
            assert c.fs.sha(clip) == entry["pcm_sha256"]
            full = np.frombuffer(clip, dtype="<i2").astype("i8")
            assert np.r_[0, np.cumsum(full * full)][p].tolist() == sums
        yield info, base, n, energy, windows[2 * i : 2 * i + 2]
