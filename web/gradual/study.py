"""Reproduce the recording-start experiment from verified host and browser clocks."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[2]
FIELD = ROOT / "docs/evidence/field"
EARLY = FIELD / "reserve.json"
PUBLIC = FIELD / "gradual.json"
ARM = FIELD / "native/long"
LIVE = FIELD / "listening"
FRESH = ROOT / "docs/evidence/recheck"
HOST = ("soak", "quiet", "fresh", "arm")
TRIALS = (*HOST, "chrome")
CLOCK = "docs/evidence/field/local/returns.ns.gz"
SOURCE = (
    "site/listen/pcm-worklet.js",
    "web/gradual/extension.js",
    "docs/GRADUAL.md",
    "tests/gradual.cjs",
    "tests/playout.cjs",
    "tests/return_clock.cjs",
    "web/gradual/study.py",
)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def replay(path, browser=False):
    return json.loads(
        subprocess.check_output(
            ["node", "tests/gradual.cjs", "--browser" if browser else "--host", path], cwd=ROOT
        )
    )


def clock(name, tmp):
    if name in ("soak", "quiet"):
        return FIELD / name / "returns.ns.gz", read(EARLY)[name]
    if name == "arm":
        return ARM / "returns.ns.gz", read(ARM / "buffers.json")
    if name == "chrome":
        file = LIVE / "stream.json.gz"
        assert sha(file) == read(LIVE / "summary.json")["archive_sha256"]
        return file, None
    assert name == "fresh"
    summary = read(FRESH / "summary.json")
    package = FRESH / "measures.zip"
    assert sha(package) == summary["archive_sha256"]
    with ZipFile(package) as z:
        assert z.namelist().count(CLOCK) == 1
        info = z.getinfo(CLOCK)
        assert info.compress_type == ZIP_DEFLATED and 0 < info.file_size < 9 * 1024**2
        f = tmp / "local-clock.gz"
        with f.open("xb") as out:
            out.write(z.read(CLOCK))
    return f, summary["playback"]


def verify(result, old):
    assert result["worklet"] == sha(ROOT / SOURCE[0])
    assert result["variant"] == sha(ROOT / SOURCE[1])
    assert result["blocks"] == 1_000_000
    if old:
        assert result["clock"] == old["clock_sha256"]
    for duration, blocks in (("first", 5000), ("full", 1_000_000)):
        values = result[duration]
        assert list(values) == ["short", "reserve", "deep", "gradual"]
        for key, entry in values.items():
            assert 0 <= entry["at_rate_bound_s"] <= 9 * blocks / 1000
            assert (entry["first_dry_callback_ms"] is None) == (entry["interruptions"] == 0)
            assert 0 <= entry["longest_wait_ms"] <= entry["waiting_ms"]
            assert (
                entry["consumed_frames"] + entry["discarded_frames"] + 16 * entry["last_queue_ms"]
                == blocks * 96
            )
            if old and key != "gradual":
                reference = old["first_30s" if duration == "first" else "full"][key]
                assert all(k == "blocks" and v == blocks or entry[k] == v for k, v in reference.items())
    a = result["full"]
    g, d = a["gradual"], a["deep"]
    assert result["criteria"] == {
        "start": abs(g["startup_ms"] - a["short"]["startup_ms"]) <= 16,
        "complete": not (g["overflow"] or g["discarded_frames"]),
        "interruptions": g["interruptions"] <= d["interruptions"],
        "waiting": g["waiting_ms"] <= d["waiting_ms"],
        "median": g["queue_p01_p50_p95_p99_max_ms"][1] <= d["queue_p01_p50_p95_p99_max_ms"][1] + 16,
    }


def evaluate(name):
    with TemporaryDirectory() as tmp:
        src, old = clock(name, Path(tmp))
        result = replay(src, name == "chrome")
        assert result["archive"] == sha(src)
    verify(result, old)
    g = result["full"]["gradual"]
    print(
        name,
        "startup",
        g["startup_ms"],
        "first dry callback",
        g["first_dry_callback_ms"],
        "stops",
        g["interruptions"],
        "waiting",
        g["waiting_ms"],
        "criteria",
        result["criteria"],
        flush=True,
    )
    return result


def main():
    if not __debug__:
        raise ValueError("Enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--publish", action="store_true")
    group.add_argument("--check", action="store_true")
    group.add_argument("--inspect", choices=TRIALS, nargs="+")
    args = p.parse_args()
    subprocess.run(["node", "tests/gradual.cjs", "--controls"], check=True, cwd=ROOT)
    rows = {k: evaluate(k) for k in (args.inspect or TRIALS)}
    if args.inspect:
        return
    assert len({rows[n]["archive"] for n in TRIALS}) == 5
    result = {
        "sources": {n: sha(ROOT / n) for n in SOURCE},
        "trials": rows,
        "offer": all(all(rows[name]["criteria"].values()) for name in ("fresh", "arm")),
    }
    if args.publish and not PUBLIC.exists():
        with PUBLIC.open("x") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
    assert read(PUBLIC) == result
    print("All five million-block clocks replayed. Both new host clocks pass:", result["offer"])


if __name__ == "__main__":
    main()
