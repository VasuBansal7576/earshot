"""Install the measured Arm worker on an ephemeral copy and run the standard fault schedule."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from measure import (
    DATA,
    EVIDENCE,
    RECORD,
    ROOT,
    SSH,
    audio_network,
    cpu_seconds,
    digest,
    fingerprint,
    isolated,
    read,
    remote,
    replace_speech,
    save,
    stats,
    verify_guest,
)
from trial_paths import TRIALS, arm_experiment

sys.path.insert(0, str(ROOT / "tests"))
from evidence import CEILING, check_soak, lines

HERE = Path(__file__).resolve().parent
PUBLIC = EVIDENCE / "long"
FILES = {
    "attempts.jsonl",
    "endurance.json",
    "faults.csv",
    "late.json",
    "signals.jsonl",
    "timing.json",
    "transitions.json",
    "identity.json",
    "playout.json",
    "returns.ns.gz",
    "buffers.json",
}
TIMELINE = {"events.json", "ticks.u32"}
FIELDS = [
    "engine",
    "ai_pid",
    "ai_ready_pid",
    "small_pid",
    "small_ready_pid",
    "action_serial",
    "high_res_timer",
    "profile",
    "preset",
    "tracks",
    "blocks",
    "source_blocks",
    "streaming",
]


def signature():
    return dict(
        fingerprint(),
        **{
            str(p.relative_to(ROOT)): digest(p)
            for p in (
                HERE / "ENDURANCE.md",
                ROOT / "qnx/endurance.py",
                ROOT / "qnx/complete_trials.py",
                ROOT / "qnx/fault_session.py",
                ROOT / "qnx/verify_endurance.py",
                ROOT / "qnx/trial_paths.py",
                ROOT / "site/listen/pcm-worklet.js",
            )
        },
    )


def paired():
    before = read(EVIDENCE / "2-neon.json")["run"]
    after = read(EVIDENCE / "3-neon.json")["run"]
    assert before["files"] == after["files"]
    assert before["identity"] == after["identity"]
    assert fingerprint() == read(EVIDENCE / "steps.json")["source"]
    return before


def environment(trial):
    return {**os.environ, "EARSHOT_TRIAL": "arm", "EARSHOT_ARM_CASE": trial.base.name}


def state():
    s = stats()
    assert s["engine"] == "neon-speech" and s["high_res_timer"] and not s["streaming"]
    assert s["ai_ready_pid"] == s["ai_pid"] > 1 and s["small_ready_pid"] == s["small_pid"] > 1
    assert s["preset"] == "cafe" and s["profile"] == "normal" and not s["tracks"]
    return {k: s[k] for k in FIELDS}


def probes(s):
    result = {}
    for role, field, suffix in (("big", "ai_pid", ""), ("small", "small_pid", "-small")):
        source = remote(f"cat logs/earshot-supervisor{suffix}.log").decode()
        matching = [
            line for line in source.splitlines() if line.startswith(f"probe_summary pid={s[field]} ")
        ]
        assert matching and "controls=2" in matching[-1]
        values = dict(pair.split("=", 1) for pair in matching[-1].split()[1:])
        assert (
            values["role"] == role
            and values["secured"] == "1"
            and values["uid"] == values["gid"] == "65534"
        )
        result[role] = values
    return result


def experiment():
    short = paired()
    trial = arm_experiment(datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ-arm"))
    trial.base.mkdir(parents=True, exist_ok=False)
    print(trial.base, flush=True)
    with isolated(trial.base, "B") as identity:
        assert SSH[2] == "2233" and identity["stock"] and identity["spin_us"] == 1000
        assert stats()["blocks"] == 0
        remote("sh stop.sh")
        installed = replace_speech()
        if installed != short["files"]:
            raise ValueError(
                "These are not the speech binaries in the completed crossover. Check the local build."
            )
        expected = read(RECORD)["deployed"] | installed
        assert verify_guest(SSH, expected) == identity["guest"]
        (trial.base / "boot.log").write_bytes(remote("sh start.sh"))
        remote(
            "echo off >/dev/earshot/tracks && echo cafe >/dev/earshot/preset && echo normal >/dev/earshot/fit"
        )
        with audio_network(appliance=True):
            before = state()
            assert before["blocks"] == before["source_blocks"] == before["action_serial"] == 0
            checks = probes(before)
            delay = int(remote("sysctl -n net.inet.tcp.delacktime"))
            assert delay == 1
            cpu = cpu_seconds(identity["pid"])
            begin = time.monotonic()
            try:
                subprocess.run(
                    [sys.executable, "-u", "qnx/endurance.py"],
                    cwd=ROOT,
                    check=True,
                    env=environment(trial),
                )
            finally:
                duration = time.monotonic() - begin
                cpu = cpu_seconds(identity["pid"]) - cpu
                if trial.captures.is_dir():
                    (trial.captures / "chaos.jsonl").write_bytes(remote("cat logs/earshot-chaos.log"))
            after = state()
            installed_at_end = verify_guest(SSH, expected)
        assert installed_at_end == identity["guest"]
        save(
            trial.evidence / "identity.json",
            {
                "build": {k: v for k, v in identity.items() if k != "pid"},
                "before": before,
                "after": after,
                "sources": signature(),
                "files": installed,
                "verified": len(expected),
                "guest_delacktime_ms": delay,
                "probes": checks,
                "end_probes": probes(after),
                "duration_s": duration,
                "emulator_cpu_s": cpu,
            },
        )
    return trial


def verify(trial):
    if not (trial.captures / "chaos.jsonl").is_file():
        raise ValueError("Cannot verify without the original guest signal log")
    subprocess.run(
        [sys.executable, "qnx/verify_endurance.py"], cwd=ROOT, check=True, env=environment(trial)
    )
    d = trial.evidence
    csv = trial.captures / "timing.csv"
    for target, args in (
        (
            "playout.json",
            ["tests/playout.cjs", "--timing", csv, "1000000", "--save", d / "returns.ns.gz"],
        ),
        ("buffers.json", ["tests/reserve.cjs", "--qualification", csv]),
    ):
        with (d / target).open("wb") as output:
            subprocess.run(["node", *args], cwd=ROOT, check=True, stdout=output)
    outcome = check(d, trial.timeline)
    save(trial.base / "review.json", outcome)
    print(json.dumps(outcome, indent=2))
    print("Measurements", trial.base, flush=True)


def check_identity(ident, short):
    build = short["identity"] | {"spin_us": 1000, "profile": "B"}
    assert ident["build"] == build
    assert build["stock"] and not build["requested"] and build["build_sha256"] == digest(RECORD)
    assert ident["files"] == short["files"] and ident["verified"] == short["verified"]
    assert ident["sources"] == signature()
    assert ident["guest_delacktime_ms"] == 1
    assert 0 < ident["emulator_cpu_s"] < 6 * ident["duration_s"]
    before, after = ident["before"], ident["after"]
    assert before["blocks"] == before["source_blocks"] == before["action_serial"] == 0
    for state, probes_key in ((before, "probes"), (after, "end_probes")):
        assert state["engine"] == "neon-speech" and state["high_res_timer"] and not state["streaming"]
        assert state["preset"] == "cafe" and state["profile"] == "normal" and not state["tracks"]
        for role, pid, ready in (
            ("big", "ai_pid", "ai_ready_pid"),
            ("small", "small_pid", "small_ready_pid"),
        ):
            probe = ident[probes_key][role]
            assert state[pid] == state[ready] == int(probe["pid"]) > 1
            assert (
                probe["role"] == role
                and probe["secured"] == "1"
                and probe["uid"] == probe["gid"] == "65534"
            )
            assert all(int(probe[k]) == 13 for k in ("output", "safety", "mprotect"))
            assert all(int(probe[k]) == 1 for k in ("priority", "network", "setuid"))
            assert probe["controls"] == "2"


def check(d, timeline):
    ident = read(d / "identity.json")
    check_identity(ident, paired())
    before, after = ident["before"], ident["after"]
    r = check_soak(d, timeline)
    assert r["trial"] == "arm" and r["wfi_spin_us"] == 1000
    assert r["blocks"] == after["source_blocks"] == r["counters"]["source_blocks"]
    assert r["trace_rows"] == after["blocks"] == r["blocks"] + r["host_repeats"]
    baseline = TRIALS["quiet"].evidence
    quiet = read(baseline / "endurance.json")
    for key in ("reference_pcm_sha256", "sent_pcm_sha256", "frames", "reference", "source_loops"):
        assert quiet["pcm"][key] == r["pcm"][key]
    # The desired holds and fault order are fixed. Wall time, guest sequence
    # numbers and the number of confirmation retries can differ.
    attempts = lines(d / "attempts.jsonl")
    planned = lines(baseline / "attempts.jsonl")[:2200]
    assert len(attempts) == 2200 + r["retries"] and len(planned) == 2200
    for a, b in zip(attempts, planned):
        assert all(a[k] == b[k] for k in ("i", "action", "requested_s"))
    assert after["small_pid"] == before["small_pid"]
    assert after["action_serial"] >= r["verified_actions"]
    assert r["kill_pid_matches"] == r["kills"] and r["guest_kills_confirmed"] >= r["kills"]
    assert r["zero_pcm"] == r["pcm"]["all_zero"]
    continuous = not (
        r["seq_errors"]
        or r["nonfinite"]
        or r["zero_pcm"]
        or any(r["counters"][k] for k in ("tx_drops", "invalid_input", "silent_blocks", "trace_lost"))
    )
    criteria = {
        "continuous": continuous and r["blocks"] == 1000000 and r["pcm"]["identical_input"],
        "peak": r["peak"] <= CEILING,
        "replacements": r["kills"] >= 1000,
        "pauses": r["hangs"] >= 1000,
        "restart_windows_on_time": not r["kill_windows_over_12ms"] and r["max_output_gap_blocks"] <= 1,
        "all_intervals_on_time": not r["intervals_over_12ms"],
        "warning_monitor": not r["monitor_unavailable_blocks"]
        and r["siren_requests"] == r["siren_windows_active"] >= 60,
        "injections": r["actions"]["cpu_storm"] >= 20 and r["actions"]["loud_attack"] >= 120,
    }
    subprocess.run(
        ["node", "tests/playout.cjs", "--archive", d / "returns.ns.gz", "--check"], check=True, cwd=ROOT
    )
    subprocess.run(["node", "tests/reserve.cjs", "--arm", d], check=True, cwd=ROOT)
    return {
        "criteria": criteria,
        "mean_cores": ident["emulator_cpu_s"] / ident["duration_s"],
        "digests": {
            path.name: digest(path)
            for path in [
                *(d / name for name in sorted(FILES)),
                *(timeline / name for name in sorted(TIMELINE)),
            ]
        },
    }


def publish(trial):
    recorded = read(trial.base / "review.json")
    if PUBLIC.exists():
        raise FileExistsError(f"Preserving the first complete trial in {PUBLIC}")
    with tempfile.TemporaryDirectory(dir=EVIDENCE) as temp:
        path = Path(temp) / "long"
        path.mkdir()
        for directory, members in ((trial.evidence, FILES), (trial.timeline, TIMELINE)):
            for name in sorted(members):
                shutil.copyfile(directory / name, path / name)
        assert recorded == check(path, path)
        save(path / "review.json", recorded)
        path.rename(PUBLIC)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", action="store_true")
    group.add_argument("--verify", help="Reanalyze the named local Arm trial without QNX")
    group.add_argument("--publish", help="Archive only the named trial's reviewed timing evidence")
    group.add_argument("--check", action="store_true")
    group.add_argument("--controls", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Assertions are required")
    if args.check:
        assert {f.name for f in PUBLIC.iterdir()} == FILES | TIMELINE | {"review.json"}
        assert read(PUBLIC / "review.json") == check(PUBLIC, PUBLIC)
        print("PASS one million optional Arm returns, event reconciliation and all four queues")
    elif args.controls:
        assert "arm" not in TRIALS
        for unsafe in ("", "../quiet", "20", "20261212T120000.000010Z-arm/..", "field"):
            try:
                arm_experiment(unsafe)
            except ValueError:
                continue
            raise AssertionError(unsafe)
        t = arm_experiment("20261212T120000.000010Z-arm")
        for dest in (t.evidence, t.captures, t.timeline):
            assert dest.is_relative_to(DATA)
        print("PASS Arm run paths, original scorecard isolation")
    elif args.run:
        verify(experiment())
    else:
        trial = arm_experiment(args.verify or args.publish)
        if args.verify:
            verify(trial)
        else:
            publish(trial)


if __name__ == "__main__":
    main()
