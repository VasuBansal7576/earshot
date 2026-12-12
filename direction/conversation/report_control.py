"""Recompute the paired comparisons from public originals, inputs and first completed takes."""

import argparse
import csv
import io
import json

import cases as c
import numpy as np
import results as r
import score_control as score
import subtract as sub

SUMMARY = sub.PUBLIC / "summary.json"
CAPTURES = sub.PUBLIC / "captures.jsonl"
SCORES = sub.PUBLIC / "scores.csv"
PAIRS = sub.PUBLIC / "paired.csv"
METHODS = ("combined", "front")
GROUPS = ("all", *c.TARGET)


def table_bytes(keys, rows):
    file = io.StringIO()
    writer = csv.DictWriter(file, fieldnames=keys, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return file.getvalue().encode()


def collect():
    rows = []
    scores = []
    for name, (scene, ledger) in sub.cases().items():
        x, inputs = sub.input_pair(name)
        reconstructed, expected = sub.subtract(scene, ledger)
        assert np.array_equal(x, reconstructed) and inputs == expected
        record = c.read(sub.ROOT / name / "room.json")
        assert all(record[k] == v for k, v in expected.items())
        for take in record["takes"]:
            folder = c.finished(sub.tag(name), take["arm"])
            assert c.read(folder / "capture.json") == take
            assert c.digest((folder / "trace.jsonl.gz").read_bytes()) == take["trace"]
        rows.append(record)
        scores.extend(c.read(sub.ROOT / name / f"score-{arm}.json") for arm in c.ALL)
    return r.package(rows), table_bytes(r.FIELDS, scores)


def previous(selected):
    rows = {}
    with c.SCORES.open() as f:
        for entry in csv.DictReader(f):
            name = entry["scene"]
            if name in selected:
                rows.setdefault(name, {})[entry["arm"]] = float(entry["haspi"])
    assert list(rows) == list(selected) and all(list(v) == list(c.ALL) for v in rows.values())
    return rows


def check_identity(identity):
    recorded = r.check()["identity"]
    assert identity["plan"] == c.digest(sub.PLAN.read_bytes())
    assert identity["helper"] == recorded["helper"]
    controller = c.digest((c.ROOT / "phone/index.html").read_bytes())
    assert identity["guest"] == {**recorded["guest"], "controller": controller}
    return identity["guest"]["app"]


def validate(guest, receipts, values):
    selected = sub.cases()
    old = previous(selected)
    engine = check_identity(guest)
    assert len(receipts) == 57 and len(values) == 285
    inputs = set()
    result = []
    observations = []
    method = score.identity()
    for i, (name, row) in enumerate(zip(selected, receipts, strict=True)):
        ref, ledger = selected[name]
        assert row["scene"] == name and row["original"] == ref["input"]
        assert all(row[k] == ref[k] for k in ("index", "recipe", "dry"))
        assert row["frames"] == c.FRAMES and 0 < row["peak"] <= 1
        assert row["siren"] == ledger["wav_sha256"][sub.REMOVED]
        assert row["source_count"] == len(ledger["scene"]["sources"])
        assert 0 <= row["residual_steps"] <= row["source_count"]
        x = row["input"]
        assert r.sha(x) and x != ref["input"] and x not in inputs
        inputs.add(x)
        info = row["processing"]
        r.processing(info, guest["helper"])
        assert info["room"] == x
        signals = {"room": x}
        for arm, take in zip(c.order(row["index"]), row["takes"], strict=True):
            r.recording(take, {"scene": sub.tag(name), "input": x}, arm, engine, info)
            signals[arm] = take["pcm"]
            observations.append(take)
        change = {"scene": name, "recipe": ref["recipe"]}
        for arm, entry in zip(c.ALL, values[5 * i : 5 * i + 5], strict=True):
            assert tuple(entry) == r.FIELDS
            assert entry["scene"] == name and entry["recipe"] == row["recipe"]
            assert entry["profile"] == "moderate" and entry["arm"] == arm
            assert int(entry["window"]) == c.WINDOW and int(entry["delay"]) == (
                0 if arm == "room" else c.DELAY
            )
            assert entry["reference"] == ref["dry"] and entry["signal"] == signals[arm]
            assert r.sha(entry["trimmed"]) and entry["scorer"] == method
            assert int(entry["seed"]) == c.seed(name)
            change[arm + "_with"] = old[name][arm]
            new = float(entry["haspi"])
            assert 0 <= new <= 1
            change[arm + "_without"] = new
        for mod in METHODS:
            for state in ("with", "without"):
                change[mod + "_vs_speech_" + state] = (
                    change[mod + "_" + state] - change["speech_" + state]
                )
            change[mod + "_difference"] = (
                change[mod + "_vs_speech_without"] - change[mod + "_vs_speech_with"]
            )
        result.append(change)
    assert len({item["trace"] for item in observations}) == 228
    assert sorted(t["session"] for t in observations) == sorted({t["session"] for t in observations})
    return result, observations


def compare(table):
    stats = {}
    for state in ("with", "without"):
        rows = [dict(scene=row["scene"], **{k: row[k + "_" + state] for k in c.ALL}) for row in table]
        stats[state] = r.group(rows)
        stats[state]["front_minus_speech"] = r.paired(rows, "speech", "front")
    stats["paired_changes"] = {
        m: r.paired(table, m + "_vs_speech_with", m + "_vs_speech_without") for m in METHODS
    }
    for m, d in stats["paired_changes"].items():
        assert np.isclose(d["mean"], np.mean([row[m + "_difference"] for row in table]))
        assert d["higher"] + d["lower"] + d["tied"] == len(table)
    return stats


def summarize(guest, captures, scores):
    receipts = [json.loads(line) for line in captures.splitlines()]
    values = list(csv.DictReader(io.StringIO(scores.decode())))
    table, takes = validate(guest, receipts, values)
    groups = {g: compare([row for row in table if g == "all" or row["recipe"] == g]) for g in GROUPS}
    assert groups["all"]["with"] == {
        **c.read(c.SUMMARY)["primary"],
        "front_minus_speech": groups["all"]["with"]["front_minus_speech"],
    }
    stats = {
        key: sum(t[key] for t in takes) for key in ("held", "late", "warnings", "missing", "zeros")
    }
    stats.update(
        completed=len(takes),
        excluded=sum(len(t["interrupted"]) for t in takes),
        peak=max(t["peak"] for t in takes),
        worst_interval_ms=max(t["max_interval_ns"] for t in takes) / 1e6,
        ladder={
            a: np.sum([row["ladder"] for row in takes if row["arm"] == a], axis=0).tolist()
            for a in c.ARMS
        },
    )
    file = table_bytes(list(table[0]), table)
    return file, {
        "identity": guest,
        "original_sha256": c.digest(c.SUMMARY.read_bytes()),
        "source_ledger": c.digest(sub.RECIPE.read_bytes()),
        "scores_sha256": c.digest(scores),
        "captures_sha256": c.digest(captures),
        "pairs_sha256": c.digest(file),
        "residual_steps": max(row["residual_steps"] for row in receipts),
        "highest_input_peak": max(row["peak"] for row in receipts),
        "audio": stats,
        "preparation_ms": r.percentile_ms(receipts),
        "groups": groups,
    }


def check():
    saved = c.read(SUMMARY)
    pairs, results = summarize(saved["identity"], CAPTURES.read_bytes(), SCORES.read_bytes())
    assert pairs == PAIRS.read_bytes() and saved == results
    return saved


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--publish", action="store_true")
    if not __debug__:
        cli.error("Enable assertions")
    if cli.parse_args().publish:
        captures, scores = collect()
        pairs, result = summarize(c.read(sub.ROOT / "identity.json"), captures, scores)
        for path, data in [(SCORES, scores), (CAPTURES, captures), (PAIRS, pairs), (SUMMARY, result)]:
            c.write_once(path, data)
    data = check()
    for group, record in data["groups"].items():
        for label, key in (("combined", "combined_minus"), ("front", "front_minus_speech")):
            for name in ["with", "without", "paired change"]:
                row = record["paired_changes"][label] if name == "paired change" else record[name][key]
                if label == "combined" and name != "paired change":
                    row = row["speech"]
                print(
                    group, label, name, row["higher"], row["lower"], round(row["mean"], 6), row["ci95"]
                )
    print(data["audio"])
    print("Verified 57 paired scenes, 228 fresh QNX takes and all 285 new scores.")
