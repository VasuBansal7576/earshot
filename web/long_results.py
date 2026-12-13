"""Prepare the long playback reader from independently checked archives. No guest access."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
FIELD = ROOT / "docs/evidence/field"
REBUILD = ROOT / "docs/evidence/recheck"
BROWSER = FIELD / "listening"
ARM = FIELD / "native/long"
DEST = ROOT / "site/listen/endurance.json"
PLAYERS = ("default", "short", "reserve", "deep")
N = 1_000_000


def read(path):
    return json.loads(path.read_bytes())


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def sections(tape, live):
    """Attribute each change to the group where its periodic report reached Chrome."""
    monitors = tape["browser"]["monitors"]
    previous = {key: {"under": 0, "gapFrames": 0} for key in PLAYERS}
    rows = []
    blocks = live["blocks"]
    assert blocks % 5000 == 0
    assert len(tape["batches"]) == blocks // 5000 + 1
    for i, r in enumerate(tape["batches"]):
        guard = i == blocks // 5000
        assert r["start"] == 5000 * i
        assert len(r["deltas"]) == r["size"] == (live["after_guard_blocks"] if guard else 5000)
        assert all(type(x) is int and x >= 0 for x in r["deltas"])
        changes = []
        for key in PLAYERS:
            before = previous[key]
            reports = r["history"][key]
            last = monitors[key]["end"] if guard else reports[-1] if reports else before
            delta = [last[f] - before[f] for f in ("under", "gapFrames")]
            assert min(delta) >= 0
            changes.append(delta)
            previous[key] = last
        rows.append(
            {"maxUs": max(r["deltas"]), "over": sum(x > 12000 for x in r["deltas"]), "players": changes}
        )
    assert sum(r["over"] for r in rows[:-1]) == live["browser_long_intervals"]
    assert max(r["maxUs"] for r in rows[:-1]) / 1000 == live["browser_interval_ms_p50_p99_max"][2]
    for i, key in enumerate(PLAYERS):
        assert sum(r["players"][i][0] for r in rows) == live["monitors"][key]["stops"]
        assert sum(r["players"][i][1] for r in rows) / 16 == live["monitors"][key]["waiting_ms"]
    return rows


def card(base, new):
    original = [json.loads(line) for line in (FIELD / "gate.jsonl").read_bytes().splitlines()]
    assert len(original) == len(new["scorecard"]) == 18
    assert sum(x["result"] == "PASS" for x in original) == 15
    outcomes = []
    for i, (a, b) in enumerate(zip(original, new["scorecard"], strict=True), 1):
        assert a["id"] == b["id"] == i and a["title"] == b["title"]
        assert {a["result"], b["result"]} <= {"PASS", "FAIL"}
        outcomes.append(
            {
                "id": i,
                "title": a["title"],
                "results": [a["result"], b["result"]],
                "details": [a["detail"], b["detail"]],
            }
        )
    boot = read(FIELD / "quiet/boot.json")["cold_boot_to_first_nonzero_s"]
    benchmark = read(FIELD / "benchmark.json")
    assert all(
        row[k]["blocks"] == 100_000 for row in [benchmark, new["benchmark"]] for k in ("big", "small")
    )
    assert base["trial"] == "local" and base["blocks"] == N
    assert all(v == base[k] for k, v in new["recording"].items())
    return {
        "rows": outcomes,
        "boot": [boot, new["boot_seconds"]],
        "bench": [[r[k]["p99_ms"] for k in ("big", "small")] for r in [benchmark, new["benchmark"]]],
        "files": new["guest_files"],
        "changes": new["guest_files_with_new_digest"],
        "downloads": new["downloads"],
        "built": new["measured_build"],
    }


def stats(run, label, record):
    host = run["host_delivery"]
    assert run["trial"] == ("field" if label == "soak" else label)
    assert run["blocks"] == host["blocks"] == N
    assert host["timing_sha256"] == record["clock"]
    assert run["intervals_over_12ms"] >= run["kill_windows_over_12ms"] >= 0
    return {
        "zero": run["zero_pcm"],
        "order": run["seq_errors"],
        "repeats": run["host_repeats"],
        "kills": run["kills"],
        "pauses": run["hangs"],
        "late": run["intervals_over_12ms"],
        "restart": run["kill_windows_over_12ms"],
        "worst": run["finish_interval_ms_p50_p99_max"][-1],
        "hostWorst": host["return_interval_p50_p99_max_ms"][-1],
        "hostLate": host["over_12ms"],
    }


def pack():
    assert (FIELD / "primary.txt").read_text().strip() == "quiet"
    new = read(REBUILD / "summary.json")
    measurements = REBUILD / "measures.zip"
    assert sha(measurements) == new["archive_sha256"]
    with ZipFile(measurements) as archive:
        fresh = json.loads(archive.read("docs/evidence/field/local/endurance.json"))
    live = read(BROWSER / "summary.json")
    assert live["blocks"] == N and live["after_guard_blocks"] == 256
    raw = BROWSER / "stream.json.gz"
    assert sha(raw) == live["archive_sha256"]
    with gzip.open(raw) as stream:
        tape = json.load(stream)
    gradual = read(FIELD / "gradual.json")
    replays = gradual["trials"]
    assert replays["chrome"]["archive"] == live["archive_sha256"]
    assert len({record["archive"] for record in replays.values()}) == 5
    assert all(record["blocks"] == N for record in replays.values())
    assert gradual["offer"] == all(all(replays[name]["criteria"].values()) for name in ("fresh", "arm"))
    recordings = {
        "soak": read(FIELD / "soak/endurance.json"),
        "quiet": read(FIELD / "quiet/endurance.json"),
        "fresh": fresh,
        "arm": read(ARM / "endurance.json"),
    }
    assert len({r["guest_action_log_sha256"] for r in recordings.values()}) == 4
    return {
        "live": live,
        "segments": sections(tape, live),
        "card": card(fresh, new),
        "runs": {
            key: stats(run, "local" if key == "fresh" else key, replays[key])
            for key, run in recordings.items()
        },
        "arm": read(ARM / "review.json")["criteria"],
        "replays": {
            name: {key: result[key] for key in ["first", "full", "criteria"]}
            for name, result in replays.items()
        },
        "offer": gradual["offer"],
    }


def controls():
    # A pause spans a group boundary. Report deltas can include waiting in a
    # later group even if the empty queue was first observed in an earlier one.
    def row(stops, frames):
        return {"under": stops, "gapFrames": frames}

    example = {
        "blocks": 10_000,
        "after_guard_blocks": 256,
        "browser_long_intervals": 2,
        "browser_interval_ms_p50_p99_max": [6, 6, 20.001],
        "monitors": {k: {"stops": 1, "waiting_ms": 24} for k in PLAYERS},
    }
    tape = {"browser": {"monitors": {k: {"end": row(1, 384)} for k in PLAYERS}}, "batches": []}
    for i, (n, values, gap) in enumerate(
        [(5000, [row(1, 128)], 20001), (5000, [], 14000), (256, [], 95000)]
    ):
        tape["batches"].append(
            {
                "start": i * 5000,
                "size": n,
                "history": {k: values for k in PLAYERS},
                "deltas": [6000] * (n - 1) + [gap],
            }
        )
    data = sections(tape, example)
    assert [r["players"][0] for r in data] == [[1, 128], [0, 0], [0, 256]]
    assert len(data) == 3 and data[-1]["maxUs"] == 95000
    tape["batches"][1]["deltas"][70] = 18335
    try:
        sections(tape, example)
    except AssertionError:
        print("PASS boundary accounting, delayed reports, guard and missing gap control")
        return
    raise AssertionError("Changed aggregate accepted")


def main():
    if not __debug__:
        raise ValueError("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--publish", "--check", "--controls"):
        group.add_argument(flag, action="store_true")
    args = parser.parse_args()
    controls()
    if args.controls:
        return
    result = pack()
    encoded = (
        json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    ).encode()
    if args.publish and not DEST.exists():
        with DEST.open("xb") as file:
            file.write(encoded)
    assert DEST.read_bytes() == encoded
    print(
        f"PASS {len(result['segments'])} browser groups, four recordings, five replays, two scorecards"
    )


if __name__ == "__main__":
    main()
