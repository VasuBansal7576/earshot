"""Reconstruct the paired browser test from the worker records, without model weights."""

import argparse
import copy
import hashlib
import json
import math
import re
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
TRIAL = ROOT / "core/out/voice-speed"
FIELD = ROOT / "docs/evidence/field"
OLD = FIELD / "browser_models.json"
PUBLIC = FIELD / "voice_speed.json"
DEPLOYED = ROOT / "site/listen/voice.wasm"
SOURCES = (
    "web/voice_speed/PROTOCOL.md",
    "web/voice_speed/build.sh",
    "web/voice_speed/packed.c",
    "web/voice.c",
    "models/agc.h",
    "models/c_infer/earshot.h",
    "models/c_infer/earshot.c",
    "models/c_infer/native_cells.h",
    "models/c_infer/wasm_cells.h",
    "tests/voice_wasm.cjs",
    "tests/voice_speed.cjs",
    "site/listen/separator.js",
    "site/listen/models/manifest.json",
    "site/listen/models/small.layout",
    "site/listen/models/big.layout",
    "site/listen/models/fourier.dft",
    "site/listen/kitchen.wav",
    "site/listen/controller/in.wav",
    "docs/evidence/field/browser_models.json",
)
ENGINES = ("webkit", "firefox", "chrome")
SIZES = ("small", "big")
WASM = {
    "A": {
        "bytes": 31906,
        "memory": 5308416,
        "sha256": "a152294262247077c51042cd013d32f5715e2d91b8852f29896e97275e7c11f1",
    },
    "B": {
        "bytes": 33855,
        "memory": 6094848,
        "sha256": "e0782ed9231b79fd052ab92d17191aacf8e47335828aceaa46a88dcbc7d5e455",
    },
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def fingerprint():
    return {k: sha((ROOT / k).read_bytes()) for k in SOURCES}


def worker():
    cells = (ROOT / "tests/voice_speed.cjs").read_text()
    segment = cells[cells.index("function worker(){") : cells.index("\nconst workerSource=")]
    return sha((ROOT / "site/listen/separator.js").read_bytes() + ("\n(" + segment + ")();").encode())


def rooms():
    out = []
    for i, sec in enumerate((0, 0, 12, 24)):
        wav = (ROOT / "site/listen" / ("controller/in.wav" if i else "kitchen.wav")).read_bytes()
        assert wav[:4] == b"RIFF" and wav[8:16] == b"WAVEfmt "
        assert wav[20:28].hex() == "03000200803e0000" and wav[34:36] == b" \0"
        start = wav.index(b"data") + 8 + sec * 16000 * 8
        block = wav[start : start + 96000 * 8]
        assert len(block) == 96000 * 8
        out.append(sha(block))
    assert len(set(out)) == 4
    return out


def positive(n):
    return type(n) in (int, float) and math.isfinite(n) and n > 0


def verify_refs(refs):
    original = json.loads(OLD.read_bytes())
    assert set(refs) == set(WASM)
    assert original["wasm_sha256"] == WASM["A"]["sha256"]
    for key, ref in refs.items():
        assert set(ref) == {"host", "runtime", "wasm_sha256", *SIZES}
        assert ref["wasm_sha256"] == WASM[key]["sha256"]
        assert ref["host"] == "arm64" and ref["runtime"] == refs["A"]["runtime"]
        for name in SIZES:
            d = ref[name]
            assert d == refs["A"][name]
            assert d["blocks"] == 2000
            for claim in ("estimate_sha256", "audio_sha256"):
                assert re.fullmatch("[0-9a-f]{64}", d[claim])
            base = {k: v for k, v in original[name].items() if k != "raw_step_ms"}
            assert base == {k: v for k, v in d.items() if k not in ("estimate_sha256", "audio_sha256")}
            for kind in ("qnx", "pytorch", "restored"):
                assert 0 <= d[kind]["max_abs"] <= 1e-4 and d[kind]["snr_db"] >= 60


def order():
    for pair, small in enumerate(("AB", "BA", "BA", "AB")):
        for half in range(2):
            yield pair, "small", small[half]
            yield pair, "big", small[1 - half]


def decision(timings, extra):
    results = {}
    for name in SIZES:
        pairs = []
        for pair in range(4):
            runs = timings[name, pair]
            a, b = [runs[c]["run_ms"] for c in "AB"]
            pairs.append({"pair": pair, "order": "".join(runs), "A_ms": a, "B_ms": b, "ratio": b / a})
        saves = 100 * (1 - median([r["ratio"] for r in pairs]))
        wins = sum(r["ratio"] < 1 for r in pairs)
        results[name] = {
            "pairs": pairs,
            "wins": wins,
            "median_reduction_percent": round(saves, 4),
            "load_median_ms": {
                c: round(median(timings[name, i][c]["load_ms"] for i in range(4)), 4) for c in "AB"
            },
            "qualifies": wins >= 3 and saves >= 5,
        }
    adopt = extra <= 1024 * 1024 and all(row["qualifies"] for row in results.values())
    return {"choose": "B" if adopt else "A", "extra_bytes": extra, "models": results}


def analyze(refs, sessions):
    verify_refs(refs)
    assert set(sessions) == set(ENGINES)
    inputs = rooms()
    outputs = {}
    measured = {}
    script = worker()
    for engine in ENGINES:
        begin, *steps, end = sessions[engine]
        assert len(steps) == 16
        assert begin["engine"] == engine and begin["version"] and begin["platform"] == "darwin"
        assert begin["arch"] == "arm64" and begin["cpu"] == sessions["chrome"][0]["cpu"]
        assert begin["modules"] == WASM and begin["worker"] == script
        assert end["unexpected"] == []
        start = datetime.fromisoformat(begin["started"])
        finish = datetime.fromisoformat(end["finished"])
        assert start < finish
        total = 0
        for r, (pair, name, build) in zip(steps, order(), strict=True):
            assert (r["pair"], r["name"], r["build"]) == (pair, name, build)
            assert r["wasm"] == WASM[build]["sha256"] and r["source"] == inputs[pair]
            assert r["checkpoint"] == refs[build][name]["model_sha256"] and r["frames"] == 96000
            assert re.fullmatch("[0-9a-f]{64}", r["output"])
            assert outputs.setdefault((pair, name), r["output"]) == r["output"]
            if engine == "chrome":
                assert positive(r["load_ms"]) and positive(r["run_ms"])
                total += r["load_ms"] + r["run_ms"]
                measured.setdefault((name, pair), {})[build] = r
            else:
                assert "load_ms" not in r and "run_ms" not in r
        assert finish - start >= timedelta(milliseconds=total)
    assert len(set(outputs.values())) == 8
    return decision(measured, WASM["B"]["memory"] - WASM["A"]["memory"])


def collect(engines):
    refs = {c: json.loads((TRIAL / (c + "-ref.json")).read_bytes()) for c in "AB"}
    sessions = {
        k: [json.loads(s) for s in (TRIAL / (k + ".jsonl")).read_bytes().splitlines()] for k in engines
    }
    return refs, sessions


def controls(refs, sessions):
    # The synthetic timing values exercise the threshold and never enter the record.
    mock = copy.deepcopy(sessions)
    mock["chrome"] = copy.deepcopy(mock["webkit"])
    mock["chrome"][0]["engine"] = "chrome"
    for r in mock["chrome"][1:-1]:
        r.update(load_ms=1, run_ms=95 if r["build"] == "B" else 100)
    assert analyze(refs, mock)["choose"] == "B"
    for attr, wrong in (
        ("frames", 96001),
        ("source", "0" * 64),
        ("output", "0" * 64),
        ("name", "unknown"),
        ("build", "B"),
        ("load_ms", 0),
        ("run_ms", float("inf")),
        ("checkpoint", "0" * 64),
    ):
        edit = copy.deepcopy(mock)
        edit["chrome"][1][attr] = wrong
        try:
            analyze(refs, edit)
        except AssertionError:
            continue
        raise ValueError("Accepted altered " + attr)
    mock["chrome"][3]["run_ms"] = 100
    assert analyze(refs, mock)["choose"] == "B"
    mock["chrome"][5]["run_ms"] = 100
    assert analyze(refs, mock)["choose"] == "A"
    print("Parity and rejection controls passed. No measured speed decision.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group(required=True)
    for arg in ("controls", "inspect", "publish", "check"):
        g.add_argument("--" + arg, action="store_true")
    o = ap.parse_args()
    if o.controls:
        controls(*collect(ENGINES[:2]))
        return
    if o.check:
        record = json.loads(PUBLIC.read_bytes())
        refs, sessions = record["reference"], record["sessions"]
    else:
        refs, sessions = collect(ENGINES)
    summary = analyze(refs, sessions)
    data = {"sources": fingerprint(), "reference": refs, "sessions": sessions, "result": summary}
    print(json.dumps(summary, indent=2))
    if o.inspect:
        return
    assert sha(DEPLOYED.read_bytes()) == WASM[summary["choose"]]["sha256"], (
        "Page contains the wrong binary"
    )
    saved = json.dumps(data, allow_nan=False, indent=2) + "\n"
    if o.publish:
        with PUBLIC.open("x") as f:
            f.write(saved)
    else:
        assert PUBLIC.read_text() == saved
        print("Replayed four paired scenes per model and 48 worker receipts across three engines.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Keep validation enabled")
    main()
