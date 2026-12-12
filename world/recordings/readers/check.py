"""Recompute the independent audiobook experiment from the reader batches and example PCM."""

import argparse
import csv
import gzip
import io
import json
import math
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import study as s

r = s.r
TAPE = s.PROOF / "decisions.gz"
TRIALS = s.PROOF / "parts.csv"
INDEX = s.PROOF / "summary.json"
MODES = ("default", "quiet", "horn")
NAMES = ("siren", "three", "four", "horn", "unclassified")


def pack():
    base = s.BASE
    before = r.read(base / "before.json")
    assert before == r.read(base / "after.json")
    plan = s.PLAN.read_bytes()
    assert s.DIGEST(plan) == before["plan"]
    records = []
    cuts = []
    for batch in json.loads(plan)["readers"]:
        directory = base / batch["reader"]
        raw = (directory / "guest.bin").read_bytes()
        s.confirm(raw, batch)
        finished = 0
        interruptions = []
        for d in sorted(directory.glob("attempt-*")):
            assert r.read(d / "request.json") == {
                "payload": batch["payload_sha256"],
                "reader": batch["reader"],
            }
            if (d / "complete.bin").exists():
                assert (d / "complete.bin").read_bytes() == raw
                finished += 1
            else:
                err = d / "failed.json"
                interruptions.append(r.read(err)["error"] if err.is_file() else "Interrupted")
        assert finished == 1
        cuts.append(
            {
                "reader": batch["reader"],
                "bytes": len(raw),
                "response": s.DIGEST(raw),
                "interruptions": interruptions,
            }
        )
        records.append(raw)
    header = (
        json.dumps({"version": 1, "provenance": before, "groups": cuts}, allow_nan=False).encode()
        + b"\n"
    )
    return gzip.compress(header + plan + b"".join(records), compresslevel=6, mtime=0)


def parse(tape):
    assert len(tape) < 5_000_000
    with gzip.GzipFile(fileobj=io.BytesIO(tape)) as f:
        raw = f.read(30_000_001)
    assert len(raw) <= 30_000_000
    header, names, binary = raw.split(b"\n", 2)
    manifest = json.loads(header)
    assert manifest["version"] == 1
    plan = json.loads(names)
    s.validate(plan)
    run = manifest["provenance"]
    assert run["plan"] == s.DIGEST(names + b"\n")
    earlier = r.unpack(r.TAPE.read_bytes())[0]
    assert run["role"] == earlier["role"] and run["probe"] == earlier["probe"]
    assert run["guest"] == dict(earlier["deployment"], controller=plan["files"]["phone/index.html"])
    offset = 0
    rows = []
    for group, b in zip(manifest["groups"], plan["readers"], strict=True):
        assert group["reader"] == b["reader"]
        assert all(re.fullmatch("[A-Za-z0-9_]+", kind) for kind in group["interruptions"])
        size = group["bytes"]
        payload = binary[offset : offset + size]
        offset += size
        assert s.DIGEST(payload) == group["response"]
        source = io.BytesIO(payload)
        assert source.read(4) == b"EAR1"
        for file, part in s.segments(b):
            trials = {}
            for j, mode in enumerate(MODES):
                codes, _, levels = r.trial(source, part, j)
                trials[mode] = (codes, levels)
            rows.append(
                {
                    "split": b["split"],
                    "reader": b["reader"],
                    "file": file["name"],
                    "peak": file["peak"],
                    "part": part,
                    "shots": trials,
                }
            )
        assert not source.read(1)
    assert offset == len(binary) and len(rows) == 5338
    return manifest, rows


def measures(row, mode):
    codes, levels = row["shots"][mode]
    opened = len(codes) - codes.count(0)
    episodes = sum(bool(c and (j == 0 or not codes[j - 1])) for j, c in enumerate(codes))
    assert episodes <= opened
    return dict(
        split=row["split"],
        file=row["file"],
        reader=row["reader"],
        id=row["part"]["id"],
        frame=row["part"]["at"],
        frames=row["part"]["frames"],
        condition=mode,
        blocks=len(codes),
        opened=opened,
        episodes=episodes,
        **{name: codes.count(i + 1) for i, name in enumerate(NAMES)},
        first_block=next((i for i, c in enumerate(codes) if c), None),
        input_energy=levels["input"],
        open_energy=levels["opened"],
        output_energy=levels["output"],
        peak=levels["peak"],
    )


def summary(table):
    total = sum(row["frames"] for row in table)
    hits = [row for row in table if row["opened"]]
    episodes = sum(r["episodes"] for r in hits)
    hours = total / (16000 * 3600)
    activated = lambda key: len({r["file"] for r in table if r[key] > 0})
    return {
        "hours": hours,
        "frames": total,
        "files": len({r["file"] for r in table}),
        "parts": len(table),
        "readers": len({r["reader"] for r in table}),
        "readers_open": len({r["reader"] for r in hits}),
        "open": activated("opened"),
        "episodes": episodes,
        "episodes_per_hour": episodes / hours,
        "blocks": sum(r["blocks"] for r in table),
        "open_blocks": sum(r["opened"] for r in hits),
        "classes": {key: activated(key) for key in NAMES},
        "energy_under_open": math.fsum(r["open_energy"] for r in table)
        / math.fsum(r["input_energy"] for r in table),
        "digital_peak": max(r["peak"] for r in table),
    }


def select(rows):
    chosen = {}
    for split in s.SPLITS:
        group = [row for row in rows if row["split"] == split]
        active = [r for r in group if r["shots"]["default"][0].strip(b"\0")]
        if active:
            choices = [
                (active[0], "first opening"),
                (
                    max(
                        active,
                        key=lambda r: len(r["shots"]["default"][0]) - r["shots"]["default"][0].count(0),
                    ),
                    "most open blocks",
                ),
            ]
        else:
            choices = [(group[0], "first file")]
        horn = next((r for r in group if 4 in r["shots"]["horn"][0]), None)
        if horn:
            choices.append((horn, "first horn label"))
        for row, reason in choices:
            chosen.setdefault(row["part"]["id"], []).append(reason)
    return chosen


def web_examples(rows, install):
    selected = select(rows)
    examples = [r for r in rows if r["part"]["id"] in selected]
    assert 2 <= len(examples) <= 6
    payload = bytearray()
    for sample in examples:
        part = sample["part"]
        path = r.SITE / (str(part["id"]) + ".pcm")
        if install:
            wave, _, peak = s.pcm(s.path_for(sample["split"], sample["file"]))
            assert peak == sample["peak"]
            at = part["at"]
            data = wave[at : at + part["frames"]].tobytes()
            assert s.DIGEST(data) == part["pcm_sha256"]
            s.put(path, data)
        data = path.read_bytes()
        assert s.DIGEST(data) == part["pcm_sha256"] and len(data) == part["frames"] * 2
        x = s.np.frombuffer(data, dtype="<i2").astype("int64")
        assert abs(x).max() <= 8192 and int(x @ x) == part["sum_squares"]
        payload.extend(s.FMT.pack(part["id"], part["frames"]))
        payload.extend(data)
    with TemporaryDirectory() as d:
        name = Path(d) / "data.bin"
        name.write_bytes(payload)
        engine = subprocess.check_output(
            ["node", s.HERE.parent / "replay.cjs", name], cwd=s.ROOT, timeout=120
        )
    stream = io.BytesIO(engine)
    assert stream.read(4) == b"EAR1"
    samples = []
    for row in examples:
        p = row["part"]
        trials = []
        for i, mode in enumerate(MODES):
            guest, levels = row["shots"][mode]
            replay, _, other = r.trial(stream, p, i)
            trials.append(
                dict(
                    guest=r.runs(guest),
                    web=r.runs(replay),
                    **r.describe(guest, replay, levels),
                    guest_energy=levels,
                    web_energy_agrees=all(
                        math.isclose(v, other[k], rel_tol=1e-8, abs_tol=1e-12)
                        for k, v in levels.items()
                    ),
                )
            )
        samples.append(
            {
                "id": p["id"],
                "split": row["split"],
                "reader": row["reader"],
                "name": row["file"],
                "from_frame": p["at"],
                "why": selected[p["id"]],
                "frames": p["frames"],
                "sha256": p["pcm_sha256"],
                "title": "LibriSpeech " + row["file"],
                "by": "Panayotov et al. · CC BY 4.0",
                "original": "https://www.openslr.org/12/",
                "trials": trials,
            }
        )
    assert not stream.read(1)
    return samples


def calculate(tape, install=False):
    receipt, rows = parse(tape)
    table = [measures(row, key) for row in rows for key in MODES]
    measures_csv = io.StringIO()
    writer = csv.DictWriter(measures_csv, list(table[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(table)
    body = measures_csv.getvalue().encode()
    results = {}
    for split, expected in s.EXPECTED.items():
        results[split] = {}
        for mode in MODES:
            subset = [r for r in table if r["split"] == split and r["condition"] == mode]
            totals = summary(subset)
            assert (
                totals["files"] == expected[0]
                and totals["frames"] == expected[1]
                and totals["readers"] == 40
            )
            assert totals["parts"] == expected[0] + expected[2]
            results[split][mode] = totals
    examples = web_examples(rows, install)
    return {
        "receipts": s.DIGEST(tape),
        "rows": s.DIGEST(body),
        "study": receipt["provenance"]["plan"],
        "probe": receipt["provenance"]["probe"]["binary"],
        "interruptions": {
            g["reader"]: g["interruptions"] for g in receipt["groups"] if g["interruptions"]
        },
        "results": results,
        "samples": examples,
    }, body


def controls():
    assert s.parts(1) == [(0, 1)] and s.parts(s.LIMIT) == [(0, s.LIMIT)]
    assert s.parts(s.LIMIT + 1) == [(0, 248000), (248000, 248001)]
    f = {
        "file": "sample",
        "split": "test-clean",
        "reader": "2",
        "part": {"id": 1, "frames": 480, "at": 0},
        "shots": {
            "default": (bytes([1, 2, 0, 5, 0]), {"peak": 0.1, "input": 6, "output": 0.1, "opened": 3})
        },
    }
    row = measures(f, "default")
    assert row["episodes"] == 2 and row["opened"] == 3
    batch = summary([row, row])
    assert batch["files"] == batch["open"] == batch["readers_open"] == 1 and batch["episodes"] == 4
    assert batch["energy_under_open"] == 0.5 and batch["classes"]["three"] == 1
    assert row["unclassified"] == 1 and row["first_block"] == 0
    print("PASS boundary, per-reader rate, file deduplication and episode controls.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--publish", action="store_true")
    p.add_argument("--controls", action="store_true")
    if not __debug__:
        p.error("Keep assertions enabled.")
    opts = p.parse_args()
    controls()
    if opts.controls:
        raise SystemExit()
    if opts.publish:
        raw = pack()
        result, body = calculate(raw, True)
        s.put(TAPE, raw)
        s.put(TRIALS, body)
        s.put(INDEX, result)
    record, body = calculate(TAPE.read_bytes())
    assert record == r.read(INDEX) and body == TRIALS.read_bytes()
    player = s.ROOT / "site/recordings.html"
    html = player.read_text()
    proof = 'data-proof="' + s.DIGEST(INDEX.read_bytes()) + '"'
    if opts.publish and 'data-proof="PENDING"' in html:
        assert html.count('data-proof="PENDING"') == 1
        html = html.replace('data-proof="PENDING"', proof)
        player.write_text(html)
    assert html.count(proof) == 1
    for split, modes in record["results"].items():
        for key, totals in modes.items():
            print(
                split,
                key,
                totals["open"],
                "files",
                totals["readers_open"],
                "readers",
                totals["episodes"],
                "episodes",
                round(totals["episodes_per_hour"], 2),
                "/h",
                totals["classes"],
            )
    print("Reader archive verified. Interrupted attempts", record["interruptions"])
