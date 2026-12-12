"""Why did a room with the generated siren removed still trip the detector?"""

import argparse
import gzip
import io
import json
import subprocess
from itertools import groupby
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import passing as p
import soundfile as sf

c = p.c
ROOT = c.ROOT
SITE = ROOT / "site"
INDEX = SITE / "listen/openings.json"
ARCHIVE = p.sub.PUBLIC / "openings.zip"
PLAN = ROOT / "direction/OPENINGS.md"
FILES = [
    "web/openings.cjs",
    "site/listen/dsp.js",
    "site/listen/subset.js",
    "site/listen/earshot.wasm",
    "direction/OPENINGS.md",
]


def selected():
    ledger = p.sub.cases()
    measured = p.demo.results.lines(p.study.CAPTURES)
    assert len(measured) == len(ledger) == 57
    rows = []
    for row, name in zip(measured, ledger, strict=True):
        assert name == row["scene"]
        if not any(t["warnings"] for t in row["takes"]):
            continue
        _, recipe = ledger[name]
        sources = [item for item in recipe["scene"]["sources"] if item["stem_file"] != p.sub.REMOVED]
        assert 1 <= len(sources) <= 10
        names = ["mix_binaural.wav", p.sub.REMOVED, *[s["stem_file"] for s in sources]]
        files = {k: SITE / "audio/openings" / name / Path(k).name for k in names}
        assert len(set(files.values())) == len(files)
        rows.append((row, recipe, sources, files))
    assert any(row["scene"] == "scene_0078_cafe" for row, *_ in rows)
    return rows


def trace_key(t):
    return f"{t['scene'].split('/')[-1]}-{t['arm']}.jsonl.gz"


def export():
    raw = io.BytesIO()
    with ZipFile(raw, "w", compression=ZIP_STORED) as out:
        for row, recipe, _, files in selected():
            for name, dest in files.items():
                wav = (c.WORLD / row["scene"] / name).read_bytes()
                assert c.digest(wav) == recipe["wav_sha256"][name]
                dest.parent.mkdir(parents=True, exist_ok=True)
                c.write_once(dest, wav)
            for t in row["takes"]:
                recording = (c.finished(t["scene"], t["arm"]) / "trace.jsonl.gz").read_bytes()
                assert c.digest(recording) == t["trace"]
                out.writestr(ZipInfo(trace_key(t)), recording)
    c.write_once(ARCHIVE, raw.getvalue())


def guest(t, raw):
    assert c.digest(raw) == t["trace"]
    logs = [json.loads(line) for line in gzip.decompress(raw).splitlines()]
    assert len(logs) == 1000 + t["held"]
    codes = []
    for j, r in enumerate(logs):
        assert r["id"] == t["first_id"] + j and r["session"] == t["session"]
        assert r["host_repeat"] in (0, 1) and 0 <= r["safety"] <= 6
        assert r["seq"] == len(codes) - r["host_repeat"] >= 0
        if not r["host_repeat"]:
            codes.append(r["safety"])
    assert len(codes) == 1000 and sum(0 < x < 6 for x in codes) == t["warnings"]
    assert codes.count(6) == t["missing"]
    return codes


def expand(segments):
    codes = []
    for end, value in segments:
        assert 0 <= value <= 5 and len(codes) < end <= 1000
        codes.extend([value] * (end - len(codes)))
    assert len(codes) == 1000
    return codes


def runs(codes):
    i = 0
    out = []
    for label, g in groupby(codes):
        i += len(list(g))
        out.append([i, label])
    return out


def results(record, archive):
    row, recipe, sources, files = record
    pcm = {}
    assets = {}
    for name, path in files.items():
        raw = path.read_bytes()
        assert c.digest(raw) == recipe["wav_sha256"][name]
        assets[Path(name).stem] = {
            "path": path.relative_to(SITE).as_posix(),
            "bytes": len(raw),
            "sha256": c.digest(raw),
        }
        x, rate = sf.read(io.BytesIO(raw), dtype="float32")
        assert x.shape == (96000, 2) and rate == 16000 and sf.info(io.BytesIO(raw)).subtype == "PCM_16"
        pcm[name] = x
    whole = pcm["mix_binaural.wav"] - pcm[p.sub.REMOVED]
    assert c.digest(whole) == row["input"]
    tracks = [pcm[s["stem_file"]] for s in sources]
    residual = float(abs(whole - sum(tracks)).max() * 32768)
    assert residual == row["residual_steps"] <= len(tracks) + 1
    trials = json.loads(
        subprocess.check_output(
            ["node", "web/openings.cjs"],
            cwd=ROOT,
            input=b"".join(a.astype("<f4", copy=False).tobytes() for a in (whole, *tracks)),
            timeout=200,
        )
    )
    all_mask = 2 ** len(tracks) - 1
    assert len(trials) == all_mask + 1
    for i, t in enumerate(trials):
        assert t["mask"] == i
        assert t["differences"] == sum(
            a != b for a, b in zip(expand(t["sum"]), expand(t["kept"]), strict=True)
        )
    expected = expand(trials[-1]["kept"])
    readings = {}
    for t in row["takes"]:
        codes = guest(t, archive.read(trace_key(t)))
        readings[t["arm"]] = {
            "codes": runs(codes),
            "holds": t["held"],
            "missing": t["missing"],
            "different": sum(a != b for a, b in zip(codes, expected, strict=True)),
        }
    active = next(t for t in row["takes"] if t["warnings"])
    reference = readings[active["arm"]]["codes"]
    signal = next(v for _, v in reference if 0 < v < 6)

    def consistent(trial):
        return all(any(code == signal for _, code in trial[key]) for key in ("sum", "kept"))

    matches = [t["mask"] for t in trials if consistent(t)]
    fewest = min((m.bit_count() for m in matches), default=None)
    smallest = [m for m in matches if m.bit_count() == fewest]
    omitted = [
        {"id": s["id"], "mask": all_mask ^ (1 << i), "same": consistent(trials[all_mask ^ (1 << i)])}
        for i, s in enumerate(sources)
    ]
    assert all(s["id"] == Path(s["stem_file"]).stem for s in sources)
    return {
        "name": row["scene"],
        "id": row["index"],
        "sources": [s["id"] for s in sources],
        "assets": assets,
        "residual_steps": residual,
        "guest": readings,
        "first_arm": active["arm"],
        "signal": signal,
        "smallest": smallest,
        "without": omitted,
        "tests": trials,
    }


def report():
    todo = selected()
    members = {trace_key(t) for r, *_ in todo for t in r["takes"]}
    with ZipFile(ARCHIVE) as z:
        assert set(z.namelist()) == members and len(members) == len(z.namelist()) == 4 * len(todo)
        assert all(0 < i.file_size < 2_000_000 for i in z.infolist())
        rooms = [results(r, z) for r in todo]
    for item in rooms:
        print(
            item["name"],
            item["signal"],
            "smallest",
            item["smallest"],
            item["sources"],
            "disagreements",
            sum(t["differences"] for t in item["tests"]),
            "guest",
            sum(t["different"] for t in item["guest"].values()),
            "same without",
            [t["id"] for t in item["without"] if t["same"]],
        )
    return {
        "rooms": rooms,
        "tests": sum(2 * len(i["tests"]) for i in rooms),
        "archive": c.digest(ARCHIVE.read_bytes()),
        "files": {f: c.digest((ROOT / f).read_bytes()) for f in FILES},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    if not __debug__:
        parser.error("Enable integrity checks")
    publish = parser.parse_args().publish
    if publish:
        export()
        c.write_once(INDEX, report())
    assert c.read(INDEX) == report()
    print("Matched the published subsets and every affected QNX trace.")
