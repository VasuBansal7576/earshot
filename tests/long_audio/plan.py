"""Frozen room and perturbations. No guest access."""

import hashlib
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NATIVE = ROOT / "models/c_infer/accelerate"
FIELD = ROOT / "docs/evidence/field"
BASE = ROOT / "out/long-audio"
OUTPUT = FIELD / "listening"
FULL = 1000000
SAMPLE = 5000
TAIL = 256
TYPES = ("default", "short", "reserve", "deep")
ACTIONS = {"kill": 1000, "hang": 1000, "loud_attack": 120, "inject_siren": 60, "cpu_storm": 20}


def schedule(size):
    if size == SAMPLE:
        return [
            ("kill", 0, 2),
            ("hang", 1.0, 2),
            ("loud_attack", 0, 2),
            ("inject_siren", 0, 3),
            ("cpu_storm", 0, 4),
        ]
    assert size == FULL
    rng = random.Random(55501)
    order = [k for k, v in ACTIONS.items() for _ in range(v)]
    rng.shuffle(order)
    pauses = [rng.uniform(0.1, 5) if action == "hang" else 0 for action in order]
    gaps = [rng.uniform(0.65, 2.1) for _ in order]
    factor = (5820 - sum(pauses)) / sum(gaps)
    return [(a, p, g * factor) for a, p, g in zip(order, pauses, gaps, strict=True)]


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def put(path, record):
    with path.open("x") as f:
        f.write(json.dumps(record, allow_nan=False, indent=2) + "\n")


def identity():
    names = [
        "docs/LONG_PLAYBACK.md",
        "docs/evidence/field/build.json",
        "docs/evidence/field/native/2-neon.json",
        "docs/evidence/field/native/3-neon.json",
        "docs/evidence/field/scenes.csv",
        "qnx/complete_trials.py",
        "qnx/fault_session.py",
        "qnx/verify_endurance.py",
        "qnx/schedule_trial.py",
        "models/c_infer/accelerate/session.py",
        "bridge/listening_room.py",
        "bridge/live.py",
        "bridge/phrase_trace.py",
        "site/listen/pcm-worklet.js",
        "tests/long_audio/plan.py",
        "tests/long_audio/trial.py",
        "tests/long_audio/listener.cjs",
        "tests/long_audio/observer.js",
    ]
    return {name: digest((ROOT / name).read_bytes()) for name in names}
