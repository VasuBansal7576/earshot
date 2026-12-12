"""Recheck skipped and unmodified inputs directly from four public QNX archives."""

import argparse
import io
import json
import re
import sys
from pathlib import Path
from statistics import median
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from sources import ROOT, ORDER, k, originals, fingerprint
from evidence import delta, read, SIZE
from inspect_take import decisions, evaluate, probes, stats

PUBLIC = ROOT / "docs/evidence/field/gaps"
INDEX = PUBLIC / "summary.json"
ROLES = ("big", "small")
EXTRA = ["PROTOCOL.md", "variant.py", "fill.h", "controls.c", "run.py", "build.sh"]


def jobs(pilot):
    keys = [(14, -6, 0), (14, 0, 0)] + ([] if pilot else [(i, 0, 0) for i in k.OTHER])
    return [(q, gap) for i, q in enumerate(keys) for gap in ([True, False] if i % 2 else [False, True])]


def track(job):
    slot, inject = job
    return k.name(*slot) + (".xor" if inject else ".f32")


def evidence(folder, i, pilot):
    base = folder / str(i)
    boots = []
    for path in sorted(base.glob("boot-*")):
        item = {"name": path.name}
        for name in ("start", "end", "interrupted"):
            if (f := path / (name + ".json")).exists():
                item[name] = read(f)
        for role in ROLES:
            log = path / (role + ".log")
            if log.is_file():
                item[role] = [x for x in log.read_text().splitlines()
                              if x.startswith(("probe_summary ", "shortgap "))]
        boots.append(item)
    takes = []
    tracks = {}
    for j, job in enumerate(jobs(pilot), 1):
        path = base / f"take-{j:02d}"
        takes.append(read(path / "take.json"))
        tracks[track(job)] = (path / "output.f32").read_bytes()
    old = []
    for p in sorted(base.glob("interrupted-*")):
        assert not (p / "take.json").exists()
        old.append({f.name: k.sha(f.read_bytes()) for f in p.iterdir()})
    return dict(run=read(folder / "run.json"), index=i, boots=boots, incomplete=old,
                complete=read(base / "complete.json"), takes=takes), tracks


def pack(meta, tracks):
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        def add(name, buf):
            archive.writestr(ZipInfo(name), buf, compress_type=ZIP_DEFLATED, compresslevel=4)

        add("run.json", k.as_json(meta))
        for name, data in tracks.items():
            reference = name.replace(".xor", ".f32")
            add(name, delta(data, tracks[reference]) if reference != name else data)
    return output.getvalue()


def open_archive(raw, pilot=False):
    with ZipFile(io.BytesIO(raw)) as archive:
        assert archive.namelist() == ["run.json"] + [track(job) for job in jobs(pilot)]
        assert all(0 < x.file_size <= (5000000 if x.filename == "run.json" else SIZE)
                   for x in archive.infolist())
        tracks = {}
        for job in jobs(pilot):
            name = track(job)
            buf = archive.read(name)
            tracks[name] = delta(buf, archive.read(name.replace(".xor", ".f32"))) if job[1] else buf
        return json.loads(archive.read("run.json")), tracks


def worker_log(lines, enable):
    responses = {}
    for row in lines:
        if not row.startswith("shortgap "):
            continue
        assert re.fullmatch(r"shortgap (?:[a-z]+=[0-9]+ ?)+", row)
        report = {k: int(v) for k, v in (s.split("=") for s in row.split()[1:])}
        assert set(report) == set("stream session enabled inject mask ok failed steps reset planned at".split())
        assert report["enabled"] == enable and 997 <= report["at"] <= 1015
        assert report["stream"] not in responses and report["session"] > 0
        assert report["mask"] < 4 and report["planned"] <= report["ok"]
        if not enable:
            assert not (report["planned"] or report["ok"] or report["steps"] or report["failed"])
        responses[report["stream"]] = report
    return responses


def first_run(lanes, condition, start=199):
    stop = next((i for i in range(start, len(lanes)) if not condition(lanes[i])), len(lanes))
    return stop - start


def verify(meta, tracks, pairs, index, pilot):
    run = meta["run"]
    base = read(ROOT / "docs/evidence/field/native/2-neon.json")["run"]
    enabled = True if pilot else ORDER[index-1]
    assert meta["index"] == index and meta["complete"]["feature"] is enabled
    assert run["kind"] == ("pilot" if pilot else "paired") and run["native"] == base["files"]
    assert run["sources"] == fingerprint() | {
        p.relative_to(ROOT).as_posix(): k.sha(p.read_bytes()) for p in [HERE / n for n in EXTRA]
    }
    assert all(re.fullmatch("[a-f0-9]{64}", run[key]) for key in ("binary", "clean"))
    assert run["binary"] != run["clean"]
    assert meta["complete"]["final"] == meta["boots"][-1]["name"]
    runs = []
    for boot in meta["boots"]:
        if "start" not in boot:
            assert "interrupted" in boot
            continue
        before = boot["start"]
        first = before["first"]
        flags = bytes((48 + enabled, first))
        files = run["native"] | {"models/big/gaps": k.sha(flags)}
        files.update({"earshot-ai-" + role: run["binary"] for role in ROLES})
        assert before["files"] == files and before["enabled"] is enabled
        who = dict(before["boot"])
        assert who.pop("pid") > 1 and who == base["identity"]
        s = before["start"]
        assert not s["streaming"] and s["engine"] == "neon-speech" and s["high_res_timer"] == 1
        assert s["blocks"] == s["source_blocks"] == s["action_serial"] == 0
        people = {role: probes(boot[role], role) for role in ROLES}
        assert list(people["big"]) == [s["ai_pid"]]
        assert list(people["small"]) == [s["small_pid"]]
        assert before["probes"] == {role: next(iter(people[role].values())) for role in ROLES}
        logs = {role: worker_log(boot[role], enabled) for role in ROLES}
        assert first >= 0 and (not runs or runs[-1][0] <= first)
        runs.append((first, people, logs))
    last = meta["boots"][-1]["end"]
    assert last["files"] == files and last["probes"] == before["probes"]
    assert last["wall_s"] > 0 and last["cpu_s"] > 0
    expected = jobs(pilot)
    assert len(expected) == len(meta["takes"]) == len(tracks)
    records = []
    cursor = -1
    for t, (job, proof) in enumerate(zip(expected, meta["takes"])):
        while cursor + 1 < len(runs) and runs[cursor+1][0] <= t:
            cursor += 1
            previous = None
        assert cursor >= 0
        _, people, logs = runs[cursor]
        slot, gap = job
        label = k.name(*slot)
        assert proof["name"] == label and proof["gap"] is gap
        raw = tracks[track(job)]
        row = evaluate(slot, pairs[label], proof, raw, people["big"], people["small"], {})
        assert row["change"] is not None
        if previous is not None:
            assert previous == proof["before"]
        else:
            assert proof["before"]["source_sessions"] == proof["before"]["source_blocks"] == 0
        previous = proof["after"]
        assert previous["restarts"] == previous["action_serial"] == 0
        workers = {key: logs[key].get(t+1) for key in ROLES}
        for w in workers.values():
            if w:
                assert w["inject"] == gap and (gap or w["mask"] == 0)
                assert w["planned"] <= gap
        confirmed = all(w and w["mask"] == (3 if gap else 0) for w in workers.values())
        audio = np.frombuffer(raw, "<f4").reshape(-1, 2)
        lane = [item[1] for item in decisions(proof["take"], audio)[0]]
        records.append(dict(
            name=label, gap=gap, change=row["change"], lanes=row["lanes"], confirmed=confirmed,
            nonmain=first_run(lane, lambda x: x != 2), raw=first_run(lane, lambda x: x == 0),
            at=lane[196:216], silent=row["silent"], peak=row["peak"], late=row["late"],
            held=row["held"], warning=row["overrides"], worker=workers, sha256=k.sha(raw),
        ))
    for field in ("blocks", "source_blocks", "ai_pid", "small_pid", "action_serial"):
        assert last["end"][field] == previous[field]
    missed = {x["name"]: x for x in records if x["gap"]}
    steady = {x["name"]: x for x in records if not x["gap"]}
    assert len(missed) == len(steady) == len(records) // 2
    loss = {name: a["change"] - steady[name]["change"] for name, a in missed.items()}
    other = {name: z for name, z in loss.items() if not name.startswith("r14-")}
    counts = {}
    for cond, rows in (("missed", list(missed.values())), ("steady", list(steady.values()))):
        def total(key):
            return sum(a[key] for a in rows)
        activity = {}
        for role in ROLES:
            logs = [a["worker"][role] for a in rows if a["worker"][role]]
            activity[role] = dict(n=len(logs), **{
                key: sum(w[key] for w in logs) for key in ("ok", "steps", "reset", "failed", "planned")
            })
        counts[cond] = dict(
            n=len(rows), confirmed=total("confirmed"), nonmain=stats([a["nonmain"] for a in rows]),
            raw=stats([a["raw"] for a in rows]), silent=total("silent"), held=total("held"),
            peak=max(a["peak"] for a in rows), late=len([x for a in rows for x in a["late"]]),
            worst_late_ms=max([ns for a in rows for _, ns in a["late"]] or [0])/1e6,
            warning=total("warning"), activity=activity,
        )
    return dict(boot=index, enabled=enabled, incomplete=len(meta["incomplete"]),
                interrupted=len(meta["boots"])-1, records=records, against_control=loss,
                additional=stats(list(other.values())), **counts)


def contrast(a, b):
    assert not a["enabled"] and b["enabled"]
    gain = {name: b["against_control"][name] - v for name, v in a["against_control"].items()}
    other = [v for name, v in gain.items() if not name.startswith("r14-")]
    assert len(other) == 12
    positive = sum(v > 0 for v in other)
    shorter = a["missed"]["nonmain"]["median"] - b["missed"]["nonmain"]["median"]
    return dict(reset=a["boot"], fill=b["boot"], differences=gain, positive=positive,
                stats=stats(other), fewer_blocks=shorter,
                passed=positive >= 9 and median(other) >= 1 and shorter >= 2)


def controls():
    assert [g for _, g in jobs(True)] == [False, True, True, False]
    assert first_run([2, 0, 0, 1, 2], lambda x: x != 2, 1) == 3
    assert first_run([2, 1, 1], lambda x: x == 0, 1) == 0
    assert first_run([0, 0, 0], lambda x: x == 0, 1) == 2
    report = "shortgap stream=1 session=1 enabled=1 inject=1 mask=3 ok=1 failed=0 steps=2 reset=0 planned=1 at=997"
    assert worker_log([report], True)[1]["planned"] == 1
    for lines in ([report, report], [report.replace("mask=3", "mask=4")], [report.replace("=997", "=0")]):
        try:
            worker_log(lines, True)
        except AssertionError:
            continue
        raise AssertionError("Accepted broken metadata")
    print("PASS boundary, missing lanes and worker log controls.")


def study(source, publish, pilot):
    pairs = originals()
    boots = []
    blobs = {}
    identity = None
    for index in range(1, 2 if pilot else 5):
        path = PUBLIC / f"boot-{index}.zip"
        if source:
            meta, tracks = evidence(source, index, pilot)
            raw = pack(meta, tracks)
            assert open_archive(raw, pilot) == (meta, tracks)
        else:
            raw = path.read_bytes()
            meta, tracks = open_archive(raw)
        if identity is None:
            identity = meta["run"]
        assert identity == meta["run"]
        row = verify(meta, tracks, pairs, index, pilot)
        row.update(archive=k.sha(raw))
        boots.append(row)
        blobs[path] = raw
        m = row["missed"]
        print(index, "fill" if row["enabled"] else "reset", m["confirmed"], "confirmed",
              "non-main", m["nonmain"], "raw", m["raw"], "dB", row["additional"])
        print("Controlled gaps", m["activity"], "other", row["steady"]["activity"])
    if pilot:
        return
    changes = [contrast(boots[0], boots[1]), contrast(boots[3], boots[2])]
    offer = all(t["passed"] for t in changes) and all(
        b["missed"]["confirmed"] == 14 and b["missed"]["silent"] == b["steady"]["silent"] == 0
        for b in boots
    )
    result = dict(boots=boots, pairs=changes, offer=offer)
    if publish:
        for path, raw in blobs.items():
            k.put(path, raw)
        k.put(INDEX, k.as_json(result))
    if publish or source is None:
        assert read(INDEX) == result
    for t in changes:
        print("Paired change", t["positive"], "/12", t["stats"], t["fewer_blocks"], "fewer blocks")
    print("Consider for a follow-up test:", offer)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    arg = parser.add_mutually_exclusive_group(required=True)
    arg.add_argument("--pilot", type=Path)
    arg.add_argument("--inspect", type=Path)
    arg.add_argument("--publish", type=Path)
    arg.add_argument("--check", action="store_true")
    opt = parser.parse_args()
    if not __debug__:
        parser.error("Keep assertions enabled")
    controls()
    study(opt.pilot or opt.inspect or opt.publish, bool(opt.publish), bool(opt.pilot))
