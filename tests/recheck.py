"""Recompute all 18 outcomes of the independent build from an allowlist of public measurements."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "qnx"))
import pinned_downloads
import qualify as q

D = ROOT / "docs/evidence/recheck"
FIELD = q.FIELD
LOCAL = FIELD / "local"
PUBLIC = D / "measures.zip"
SUMMARY = D / "summary.json"
SELECTION = Path("models/qnx_ort/production/selection.json")
ONE_SHOT = "bank_parity benchmark build clarity denials fit_curves hearing load output parity plms profile_captures reference_guest safety_timing worker_checks negative-982451"
PAIRED = "balanced balanced_hybrid balanced_live guided hybrid mlp separation 982451/alarm_route 982451-unity/alarm_route"
LONG = "attempts.jsonl boot.json endurance.json faults.csv late.json signals.jsonl timing.json transitions.json returns.ns.gz playout.json buffers.json gate.jsonl"
MEMBERS = {
    *(str(LOCAL / name) for name in LONG.split()),
    *(str(FIELD / (n + ".json")) for n in ONE_SHOT.split()),
    *(str(FIELD / (n + "." + ext)) for n in PAIRED.split() for ext in ("csv", "json")),
    *(str(FIELD / n) for n in ["scores.csv", "profiles.csv", "units.log", "warnings.log"]),
    "site/listen/local/events.json",
    "site/listen/local/ticks.u32",
    "inputs.json",
    "world/out/input_proof.json",
    pinned_downloads.RECEIPT,
    str(SELECTION),
}
# These sources are used to interpret the recorded data in a new temporary directory.
# Never execute scripts from the measurements ZIP. Keep all adjudication code at release files.
REPLAY = {
    "bridge/earshot_world.py",
    "bridge/studio.py",
    "qnx/acceptance.py",
    "qnx/dev_ports.py",
    "qnx/stop_appliance.py",
    "tests/gate.py",
    "tests/evidence.py",
    "tests/detector_identity.py",
    "tests/fit_evidence.py",
    "tests/playout.cjs",
    "tests/reserve.cjs",
    "tests/return_clock.cjs",
    "site/listen/pcm-worklet.js",
    "qnx/verify_endurance.py",
    "qnx/trial_paths.py",
    "qnx/build_record.py",
    "qnx/qualification.sh",
    "qnx/hearing_trial.py",
    "hearing/score_field.py",
    "hearing/score_qnx.py",
    "qnx/prepare.sh",
    "world/bootstrap.py",
    "world/recipes.py",
    "world/source_manifest.json",
    "world/scenes.py",
    "world/spatial.py",
    "world/sources.py",
    "world/synth.py",
    "qnx/pinned_downloads.py",
    "qnx/qualify.py",
    "qnx/local_soak.py",
    "qnx/timeline.py",
    "qnx/endurance.py",
    "docs/evidence/field/alarm_plan.json",
}
MIB = 1024**2


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def pack(root, archive):
    if root.parent != ROOT / "out" or not re.fullmatch(r"recheck-\d{8}T\d{6}Z", root.name):
        raise ValueError("Expected a dated make qualify output inside out")
    if (root / FIELD / "primary.txt").read_text().strip() != "local":
        raise ValueError("Use a fresh qualification only")
    if any((root / "infra/state" / f"{key}.pid").exists() for key in ["development", "appliance"]):
        raise ValueError("Wait for the disposable guests to exit")
    with ZipFile(archive, "x") as z:
        for name in sorted(MEMBERS):
            src = root / name
            if src.resolve() != src or not src.is_file() or not 0 < src.stat().st_size < 9 * MIB:
                raise ValueError(f"Missing, redirected or oversized measurement {name}")
            data = src.read_bytes()
            if not name.endswith(("ticks.u32", ".gz")):
                txt = data.decode()
                if re.search(
                    r"/Users/|/private/|/home/|PRIVATE KEY|BEGIN CERTIFICATE|@(?:[A-Za-z\d]+\.)+[A-Za-z]{2,}",
                    txt,
                ):
                    raise ValueError(f"Inspect for private material in {name}")
            z.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=7)


def check_layout(infos):
    names = {i.filename for i in infos}
    if names != MEMBERS or len(infos) != len(MEMBERS):
        raise ValueError("Expected only the published measurement paths")
    if sum(i.file_size for i in infos) > 32 * MIB or any(
        not 0 < i.file_size < 9 * MIB or i.compress_type != ZIP_DEFLATED for i in infos
    ):
        raise ValueError("Unexpected member sizes or compression")


def extract(path, stage):
    with ZipFile(path) as z:
        check_layout(z.infolist())
        # Use our own fixed filenames and regular files, never ZIP attributes or archive paths.
        for name in sorted(MEMBERS):
            if name == "inputs.json":
                continue
            p = stage / name
            p.parent.mkdir(exist_ok=True, parents=True)
            with p.open("xb") as out:
                out.write(z.read(name))
        return json.loads(z.read("inputs.json"))


def report(stage, inputs, archive):
    new = read(stage / "inputs.json")
    if (
        not inputs
        or any(not isinstance(x, str) or not re.fullmatch(r"[0-9a-f]{64}", x) for x in inputs.values())
        or any(Path(k).is_absolute() or ".." in Path(k).parts for k in inputs)
    ):
        raise ValueError("Invalid build input inventory")
    for name in REPLAY:
        if name not in new or inputs.get(name) != new[name]:
            raise ValueError(f"Interpreter for recorded results differs: {name}")
    run = read(stage / LOCAL / "endurance.json")
    build = read(stage / FIELD / "build.json")
    old = read(ROOT / FIELD / "build.json")
    outcomes = rows(stage / LOCAL / "gate.jsonl")
    assert len(outcomes) == 18 and all(r["result"] in ("PASS", "FAIL") for r in outcomes)
    assert run["trial"] == "local" and run["blocks"] == 1000000
    assert build["source"] == old["source"] and set(build["deployed"]) == set(old["deployed"])
    assert build["utc"] > old["utc"] and build["verified_guests"] == old["verified_guests"]
    assert build["deployed"]["index.html"] == inputs["phone/index.html"]
    boot = read(stage / LOCAL / "boot.json")
    captures = read(stage / FIELD / "profile_captures.json")
    room_hashes = read(stage / "world/out/input_proof.json")
    assert room_hashes == read(stage / "world/source_manifest.json")["room_hashes"]
    assert captures["packet_window"] == 10 and len(captures["records"]) == 81
    assert all(row["packet_window"] == 10 for row in captures["records"] + captures["excluded"])
    assert boot["trial"] == "local" and boot["ifs_sha256"] == build["appliance_ifs"]
    for source in ("soak", "quiet"):
        previous = read(ROOT / FIELD / source / "endurance.json")
        assert run["host_delivery"]["timing_sha256"] != previous["host_delivery"]["timing_sha256"]
        assert run["guest_action_log_sha256"] != previous["guest_action_log_sha256"]
    discrepancies = sorted(k for k, v in build["deployed"].items() if old["deployed"][k] != v)
    buffers = read(stage / LOCAL / "buffers.json")
    assert buffers["clock_sha256"] == run["host_delivery"]["timing_sha256"]
    deep = buffers["full"]["deep"]
    return {
        "archive_sha256": sha(archive),
        "downloads": pinned_downloads.check(read(stage / pinned_downloads.RECEIPT)),
        "entries": len(MEMBERS),
        "inputs": len(inputs),
        "guest_files": len(build["deployed"]),
        "guest_files_with_new_digest": discrepancies,
        "measured_build": build["utc"],
        "guest": build["verified_guests"]["appliance"],
        "scorecard": [{k: r[k] for k in ["id", "title", "result", "detail"]} for r in outcomes],
        "boot_seconds": boot["cold_boot_to_first_nonzero_s"],
        "verified_audio": room_hashes,
        "hearing_packets_in_flight": captures["packet_window"],
        "excluded_hearing_takes": len(captures["excluded"]),
        "benchmark": read(stage / FIELD / "benchmark.json"),
        "recording": {
            k: run[k]
            for k in (
                "blocks",
                "seq_errors",
                "kills",
                "hangs",
                "zero_pcm",
                "host_repeats",
                "intervals_over_12ms",
                "kill_windows_over_12ms",
                "finish_interval_ms_p50_p99_max",
                "ladder",
            )
        },
        "playback": buffers,
        "met_recording_goal": deep["interruptions"] == deep["discarded_frames"] == 0,
    }


def audit(path):
    with TemporaryDirectory() as tmp:
        dest = Path(tmp).resolve() / "trial"
        q.stage(dest)
        inputs = extract(path, dest)
        if (dest / SELECTION).read_bytes() != (ROOT / SELECTION).read_bytes():
            raise ValueError("Different model selection")
        commands = [
            [sys.executable, "-B", "tests/gate.py", "--check", "--trial", "local"],
            ["node", "tests/playout.cjs", "--archive", LOCAL / "returns.ns.gz", "--check"],
            ["node", "tests/reserve.cjs", "--recheck"],
        ]
        env = {**os.environ, "EARSHOT_TRIAL": "local"}
        env.pop("EARSHOT_RECHECK", None)
        for command in commands:
            subprocess.run(command, cwd=dest, env=env, check=True)
        return report(dest, inputs, path)


def commit(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Preserved existing qualification in {path.name}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(data)


def controls():
    declared = {p.as_posix() for p in map(Path, MEMBERS)}
    assert len(declared) == len(MEMBERS) and all(
        p.endswith((".json", ".csv", ".jsonl", ".log", ".u32", ".gz")) for p in declared
    )
    infos = [ZipInfo(n) for n in declared]
    for i in infos:
        i.compress_type = ZIP_DEFLATED
        i.file_size = 1
    check_layout(infos)
    for bad in (
        infos[:-1],
        infos + [infos[0]],
        infos[:-1] + [ZipInfo("../ab")],
        infos[:-1] + [ZipInfo("tests/gate.py")],
    ):
        try:
            check_layout(bad)
        except ValueError:
            continue
        raise AssertionError("Extra, repeated, incomplete or unsafe measurement accepted")
    infos[0].file_size = 10 * MIB
    try:
        check_layout(infos)
    except ValueError:
        print("PASS isolated archive layout and mutation controls", len(declared), "members")
        return
    raise AssertionError("Oversized measurement accepted")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--publish", type=Path)
    group.add_argument("--check", action="store_true")
    group.add_argument("--controls", action="store_true")
    a = p.parse_args()
    if not __debug__:
        p.error("Run with assertions enabled")
    controls()
    if a.controls:
        return
    if a.publish:
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "measurements.zip"
            pack(a.publish.resolve(), out)
            data = audit(out)
            commit(PUBLIC, out.read_bytes())
            commit(
                SUMMARY,
                (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode(),
            )
    else:
        data = audit(PUBLIC)
        assert read(SUMMARY) == data
    print("Verified independently built QNX trial, all 18 results and 4 buffer choices.")


if __name__ == "__main__":
    main()
