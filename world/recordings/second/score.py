"""Recompute every flag, including expired windows and negative controls, from recorded outputs."""

import argparse
import csv
import io
import json
import statistics
from collections import Counter

import collection as c
import datasets as d
import decision as j
import evidence as e
import numpy as np

OUTPUT = e.FIELD / "summary.json"
TABLE = e.FIELD / "clips.csv"
WEB = c.ROOT / "site/listen/recordings/second.json"
ROUTES = ("rules", "learned", "both")


def timing(ns):
    a = np.asarray(ns, dtype="i8")
    assert a.ndim == 1 and len(a) > 0 and np.min(a) > 0
    return {
        "windows": len(a),
        "p50_ns": int(np.median(a)),
        "p99_ns": int(np.percentile(a, 99)),
        "max_ns": int(max(a)),
        "expired": int((a > d.BUDGET).sum()),
    }


def minimum(*values):
    return min((x for x in values if x is not None), default=None)


def guess(records, n, thresholds):
    flags = {k: j.flags(k, records, n, thresholds) for k in j.KEYS}
    times = j.clocks(len(records))
    locations = {}
    for k, m in flags.items():
        locations[k] = int(times[m][0]) if m.any() else None
    locations["any"] = minimum(*locations.values())
    return flags, locations


def original(mode):
    return {k: (i + 1) * 96 if i >= 0 else None for k, i in mode.items()}


def info(response, energy, n):
    # Rules identify 6 ms blocks. Keep the declared end even for an opening
    # confined to the last partial block. Only audio to the right counts.
    total = energy[n]
    return {
        key: {
            "end_ms": (t / 16 if t is not None else None),
            "energy_left": (1 - energy[min(t, n)] / total if t is not None and total else None),
        }
        for key, t in response.items()
    }


def median(seq):
    v = [x for x in seq if x is not None]
    return statistics.median(v) if v else None


def count(values, key):
    return sum(r[key]["end_ms"] is not None for r in values)


def aggregate(rows):
    summary = {}
    for system in ROUTES:
        outcomes = {}
        for kind, group in [*j.GROUPS.items(), ("other", "other")]:
            key = "any" if kind == "other" else kind
            subset = [
                r
                for r in rows
                if r["group"] == group or (group == "other" and r["group"] not in j.GROUPS.values())
            ]
            values = [r[system] for r in subset]
            by = Counter(r["by"] for r in subset)
            detected = Counter(r["by"] for r in subset if r[system][key]["end_ms"] is not None)
            outcomes[kind] = {
                "files": len(subset),
                "uploaders": len(by),
                "named": count(values, key),
                "siren": count(values, "siren"),
                "horn": count(values, "horn"),
                "any": count(values, "any"),
                "uploaders_with_hit": len(detected),
                "mean_uploader_fraction": sum(detected[u] / n for u, n in by.items()) / len(by),
                "median_ms": median(x[key]["end_ms"] for x in values),
                "median_energy_left": median(x[key]["energy_left"] for x in values),
            }
        summary[system] = outcomes
    others = [r for r in rows if r["group"] not in j.GROUPS.values()]
    summary["added_other"] = [
        r["id"]
        for r in others
        if r["rules"]["any"]["end_ms"] is None and r["both"]["any"]["end_ms"] is not None
    ]
    summary["removed_other"] = [
        r["id"]
        for r in others
        if r["rules"]["any"]["end_ms"] is not None and r["both"]["any"]["end_ms"] is None
    ]
    return summary


def tally(phase, items, windows, receipt, thresholds, examples, rows):
    output = []
    for meta, times, n, energy, records in e.file_records(phase, items, windows, receipt):
        for k, chunk in enumerate(records):
            flags, learned = guess(chunk, n, thresholds)
            default = original(times[k])
            baseline = original(times[1 if k else 2])
            both = {name: minimum(t, learned[name]) for name, t in default.items()}
            entry = {
                "phase": phase,
                "id": meta["id"],
                "by": meta["by"],
                "group": meta["group"],
                "level": "quiet" if k else "normal",
                "frames": n,
                "windows": len(chunk),
                "expired": int((chunk["ns"] > d.BUDGET).sum()),
                "after_end": int((j.clocks(len(chunk)) >= n).sum()),
                "rules": info(baseline, energy, n),
                "learned": info(learned, energy, n),
                "both": info(both, energy, n),
            }
            output.append(entry)
            if phase == "eval" and meta["id"] in c.fs.EXAMPLES:
                events = []
                for i, t in enumerate(j.clocks(len(chunk))):
                    values = [float(np.max(chunk["scores"][i, j.columns(kind)])) for kind in j.KEYS]
                    flag = int(flags["siren"][i]) + 2 * int(flags["horn"][i])
                    reason = 2 if t >= n else (1 if chunk["ns"][i] > d.BUDGET else 0)
                    assert not reason or not flag
                    events.append([int(t // 16), *[round(v, 6) for v in values], flag, reason])
                examples.setdefault(str(meta["id"]), []).append(
                    {"frames": n, "events": events, "result": entry["learned"]}
                )
    rows.extend(output)
    return {
        level: aggregate([x for x in output if x["level"] == level]) for level in ["normal", "quiet"]
    }


def flatten(records):
    file = io.StringIO()
    writer = None
    for r in records:
        row = {key: v for key, v in r.items() if key not in ROUTES}
        for system in ROUTES:
            for flag, fields in r[system].items():
                for key, value in fields.items():
                    row[f"{system}_{flag}_{key}"] = value
        # Aggregate identities are also available as URLs in both lists.
        # Avoid inserting arbitrary uploader names in spreadsheet expressions.
        if row["by"].lstrip().startswith(("=", "-", "+", "@")):
            row["by"] = "'" + row["by"]
        if writer is None:
            writer = csv.DictWriter(file, fieldnames=list(row), lineterminator="\n")
            writer.writeheader()
        writer.writerow(row)
    return file.getvalue().encode()


def generated(items, windows, receipt, thresholds):
    onset = json.loads(items["generated/onsets.json"])
    assert len(onset) == len(windows) == 500
    results = {}
    actual = list(csv.DictReader((d.FIELD / "982451/alarm_route.csv").open()))
    for jx, (meta, chunk, old) in enumerate(zip(onset, windows, actual, strict=True)):
        n = 96 * 1667
        assert receipt["catalog"][jx] == [jx + 1, n]
        k = meta["kind"]
        assert k == old["kind"] and meta["name"] == old["room"]
        assert k == ["wail", "yelp", "hilo", "T3", "T4"][jx // 100] and 6400 <= meta["onset"] < 14080
        flags, _ = guess(chunk, n, thresholds)
        t = j.clocks(len(chunk))
        positive = flags["siren"]
        r = results.setdefault(k, {"files": 0, "siren": 0, "horn": 0, "before": 0, "any_flag": 0})
        r["files"] += 1
        r["siren"] += int(np.any(t[positive] >= meta["onset"]))
        r["horn"] += int(flags["horn"].any())
        r["before"] += int(np.any(t[positive | flags["horn"]] < meta["onset"]))
        r["any_flag"] += int(np.any(positive | flags["horn"]))
    return results


def negative(windows, receipt, thresholds):
    assert len(windows) == 1 and receipt["catalog"] == [[1, 16000 * 3600]]
    chunk = windows[0]
    flags, _ = guess(chunk, 16000 * 3600, thresholds)
    decisions = j.clocks(len(chunk))[flags["siren"] | flags["horn"]]
    starts = []
    last = -1
    for t in decisions:
        if t > last:
            starts.append(int(t // 16))
        last = t + 2 * 16000
    return {
        "detections": len(decisions),
        "episodes": len(starts),
        "start_ms": starts,
        "sirens": int(flags["siren"].sum()),
        "horns": int(flags["horn"].sum()),
        "baseline": c.read(d.HOUR)["false_alarms_per_hour"],
    }


def evaluate(items):
    lock = c.read(j.TARGET)
    rows = []
    examples = {}
    thresholds = lock["thresholds"]
    times = []
    results = {}
    runs = {}
    phase_receipts = []
    authors = []
    for phase in e.run.PHASES:
        windows, receipt = e.readouts(items, phase)
        phase_receipts.append(receipt)
        t = np.concatenate([x["ns"] for x in windows])
        runs[phase] = dict(load_ns=receipt["load_ns"], **timing(t))
        if phase == "reference":
            results["parity"] = receipt["comparison"]
            continue
        times.append(t)
        if phase in e.CLIPS:
            authors.append({x["by"] for x in c.subset(phase)})
            results[phase] = tally(phase, items, windows, receipt, thresholds, examples, rows)
        elif phase == "hour":
            results[phase] = negative(windows, receipt, thresholds)
        elif phase == "generated":
            results[phase] = generated(items, windows, receipt, thresholds)
    assert len(set.union(*authors)) == sum(map(len, authors))
    assert len(rows) == 2010 and set(examples) == set(map(str, c.fs.EXAMPLES))
    assert all(len(v) == 2 for v in examples.values())
    assert len({r["deployment"]["app"] for r in phase_receipts}) == 1
    assert all(results["tune"][level]["learned"]["other"]["any"] == 0 for level in ("normal", "quiet"))
    total = timing(np.concatenate(times))
    check = results["check"]["normal"]
    criteria = {name: check["both"][name]["named"] > check["rules"][name]["named"] for name in j.KEYS}
    criteria.update(
        other=len(check["added_other"]) <= 1,
        hour=results["hour"]["episodes"] <= 1,
        compute=total["p99_ns"] <= d.BUDGET,
    )
    results.update(
        timing=total,
        runs=runs,
        criteria=criteria,
        promising=all(criteria.values()),
        thresholds=thresholds,
        worker=json.loads(items["worker.json"]),
    )
    compact = {
        "schema": 1,
        "examples": examples,
        "summary": {p: results[p] for p in ("check", "eval")},
        "thresholds": thresholds,
        "criteria": criteria,
        "promising": results["promising"],
        "timing": total,
        "episodes": results["hour"]["episodes"],
    }
    return results, compact, flatten(rows)


def publish_or_check(publish):
    if publish:
        c.save(e.ARCHIVE, e.bundle())
    payload = e.load()
    report, web, table = evaluate(payload)
    report["archive_sha256"] = c.fs.sha(e.ARCHIVE.read_bytes())
    report["clips_sha256"] = c.fs.sha(table)
    for path, raw in [
        (OUTPUT, c.fs.dump(report).encode()),
        (WEB, json.dumps(web, separators=(",", ":"), allow_nan=False).encode() + b"\n"),
        (TABLE, table),
    ]:
        if publish:
            c.save(path, raw)
        assert path.read_bytes() == raw, path
    for phase in e.CLIPS:
        for k in ("normal", "quiet"):
            a = report[phase][k]
            print(
                phase,
                k,
                *[
                    (v, [a[method][v]["named"] for method in ROUTES])
                    for v in ("siren", "horn", "other")
                ],
                "new",
                len(a["added_other"]),
            )
    print(report["hour"])
    print(report["generated"])
    print(report["timing"], report["criteria"])
    print("Replayed 1,005 clips at both levels, 500 generated events and one negative hour.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--publish", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = p.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions.")
    publish_or_check(args.publish)
