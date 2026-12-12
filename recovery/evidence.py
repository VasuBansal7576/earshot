"""Preserve every take and recompute outcomes from the lossless returns."""

import argparse
import io
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np

from sources import ROOT, ALL, ORDER, PILOT, PUBLIC, FLAG, k, fingerprint, originals
from inspect_take import compare, contexts, evaluate, probes, summarize

NATIVE = ROOT / "docs/evidence/field/native/2-neon.json"
INDEX = PUBLIC / "summary.json"
SIZE = k.N * 8
JOBS = {k.name(*job): job for job in ALL}


def read(path):
    return json.loads(path.read_bytes())


def load_run(path, pilot):
    record = read(path / "run.json")
    assert record["kind"] == ("pilot" if pilot else "paired")
    assert record["sources"] == fingerprint()
    assert record["native"] == read(NATIVE)["run"]["files"]
    return record


def from_disk(top, i, pilot):
    base = top / str(i)
    keys = [k.name(*job) for job in (PILOT if pilot else ALL)]
    boots = []
    for attempt in sorted(base.glob("boot-*")):
        if not (attempt / "start.json").is_file():
            assert (attempt / "interrupted.json").is_file()
            boots.append({"name": attempt.name, "error": read(attempt / "interrupted.json")})
            continue
        boot = dict(name=attempt.name, start=read(attempt / "start.json"))
        for name in ("worker", "backup"):
            # Leave console, shell and application logs on the test machine.
            lines = (attempt / (name + ".log")).read_text().splitlines()
            boot[name] = [s for s in lines if s.startswith(("probe_summary ", "context "))]
        for field in ("end", "interrupted"):
            if (p := attempt / (field + ".json")).is_file():
                boot[field] = read(p)
        boots.append(boot)
    old = []
    for path in sorted(base.glob("incomplete-*")):
        assert not (path / "take.json").exists()
        old.append(dict(name=path.name, files={p.name: k.sha(p.read_bytes()) for p in path.iterdir()}))
    meta = dict(run=load_run(top, pilot), index=i, boots=boots, complete=read(base / "complete.json"),
                incomplete=old, takes={key: read(base / key / "take.json") for key in keys})
    return meta, {key: (base / key / "output.f32").read_bytes() for key in keys}


def audit(meta, tracks, pairs, i, pilot):
    identity = read(NATIVE)["run"]
    enabled = True if pilot else ORDER[i - 1]
    assert meta["index"] == i and meta["complete"]["feature"] is enabled
    assert meta["run"]["kind"] == ("pilot" if pilot else "paired")
    assert meta["run"]["sources"] == fingerprint() and meta["run"]["native"] == identity["files"]
    assert meta["complete"]["final"] == meta["boots"][-1]["name"]
    binary = meta["run"]["binaries"]
    assert set(binary) == {"lib/libai_context.so", "earshot-supervisor", "earshot-ai-big"}
    assert all(re.fullmatch("[a-f0-9]{64}", digest) for digest in binary.values())
    files = identity["files"] | binary | {FLAG: k.sha(b"1" if enabled else b"0")}
    jobs = PILOT if pilot else ALL
    names = [k.name(*j) for j in jobs]
    assert names == list(meta["takes"]) and set(names) == set(tracks)
    proof = []
    for boot in meta["boots"]:
        if "error" in boot:
            continue
        start = boot["start"]
        assert start["enabled"] is enabled and start["files"] == files
        guest = dict(start["boot"])
        assert guest.pop("pid") > 1 and guest == identity["identity"]
        big, small = probes(boot["worker"], "big"), probes(boot["backup"], "small")
        recovery = contexts(boot["worker"])
        assert set(recovery) <= set(big) and (enabled or not recovery)
        s = start["start"]
        assert s["blocks"] == s["source_blocks"] == s["action_serial"] == 0
        assert not s["streaming"] and s["engine"] == "neon-speech"
        assert start["probes"] == {"big": big[s["ai_pid"]], "small": small[s["small_pid"]]}
        proof.append((names.index(start["first"]), big, small, recovery))
    final = meta["boots"][-1]["end"]
    assert final["files"] == files and final["cpu_s"] > 0 and final["wall_s"] > 0
    assert final["probes"] == {"big": big[final["end"]["ai_pid"]], "small": small[final["end"]["small_pid"]]}
    records = []
    previous = None
    position = -1
    for j, key in enumerate(names):
        while position + 1 < len(proof) and proof[position + 1][0] <= j:
            position += 1
            previous = None
        assert position >= 0
        _, big, small, saved = proof[position]
        item = meta["takes"][key]
        if previous is not None:
            assert previous == item["before"]
        previous = item["after"]
        records.append(evaluate(JOBS[key], pairs[key], item, tracks[key], big, small, saved))
    for field in ("blocks", "source_blocks", "ai_pid", "action_serial", "small_pid"):
        assert previous[field] == final["end"][field]
    return dict(boot=i, enabled=enabled, records=records, metrics=compare(records),
                interrupted_boots=len(meta["boots"])-1, incomplete=len(meta["incomplete"]),
                final_wall_s=final["wall_s"], final_cpu_s=final["cpu_s"])


def delta(data, ref):
    # Symmetric bytewise XOR against the same input without a restart.
    assert len(data) == len(ref) == SIZE
    return np.bitwise_xor(np.frombuffer(data, "u1"), np.frombuffer(ref, "u1")).tobytes()


def member(key):
    i, d, t = JOBS[key]
    return key + (".xor" if t else ".f32"), (k.name(i, d, 0) if t else None)


def pack(meta, tracks):
    blob = io.BytesIO()
    with ZipFile(blob, "w") as z:
        def add(name, body):
            z.writestr(ZipInfo(name), body, compress_type=ZIP_DEFLATED, compresslevel=4)
        add("run.json", k.as_json(meta))
        for key, body in tracks.items():
            name, ref = member(key)
            add(name, delta(body, tracks[ref]) if ref else body)
    return blob.getvalue()


def unpack(blob):
    with ZipFile(io.BytesIO(blob)) as z:
        files = {"run.json"} | {member(key)[0] for key in JOBS}
        assert files == set(z.namelist()) and len(files) == len(z.namelist())
        assert all(0 < item.file_size <= (5000000 if item.filename == "run.json" else SIZE)
                   for item in z.infolist())
        meta = json.loads(z.read("run.json"))
        tracks = {}
        for key in JOBS:
            name, ref = member(key)
            raw = z.read(name)
            tracks[key] = delta(raw, z.read(ref + ".f32")) if ref else raw
    return meta, tracks


def run(source=None, publish=False, pilot=False):
    pairs = originals()
    boots = []
    for i in range(1, 2 if pilot else 5):
        path = PUBLIC / f"boot-{i}.zip"
        if source:
            meta, tracks = from_disk(source, i, pilot)
            if not pilot:
                raw = pack(meta, tracks)
                assert unpack(raw) == (meta, tracks)
        else:
            raw = path.read_bytes()
            meta, tracks = unpack(raw)
        if i == 1:
            reference = meta["run"]
        assert meta["run"] == reference
        boot = audit(meta, tracks, pairs, i, pilot)
        if not pilot:
            boot["archive"] = k.sha(raw)
            if publish:
                k.put(path, raw)
        boots.append(boot)
        print(i, "with recovery" if boot["enabled"] else "without",
              {k: v for k, v in boot["metrics"].items() if k != "pairs"})
    if not pilot:
        summary = summarize(boots)
        if publish:
            k.put(INDEX, k.as_json(summary))
        if not source or publish:
            assert read(INDEX) == summary
        print("Paired improvements", [p["stats"] | {"higher": p["positive"]} for p in summary["pairs"]])
        print("Listening criterion", summary["listening"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertion checks")
    p = argparse.ArgumentParser(description=__doc__)
    args = p.add_mutually_exclusive_group(required=True)
    args.add_argument("--pilot", type=Path)
    args.add_argument("--inspect", type=Path)
    args.add_argument("--publish", type=Path)
    args.add_argument("--check", action="store_true")
    opts = p.parse_args()
    run(opts.pilot or opts.inspect or opts.publish, bool(opts.publish), bool(opts.pilot))
