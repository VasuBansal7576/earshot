"""Trial identities shared by the recorder, the scorer and the offline audit."""

import csv
import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIELD = ROOT / "docs/evidence/field"
OUT = ROOT / "direction/out/conversation"
WORLD = ROOT / "world/out/eval"
PLAN = ROOT / "direction/CONVERSATION.md"
SCORES = FIELD / "conversation.csv"
CAPTURES = FIELD / "conversation_captures.jsonl"
PROBES = FIELD / "conversation_angle.jsonl"
SUMMARY = FIELD / "conversation.json"
RECIPES = ("cafe", "street", "kitchen", "park", "home_alone", "talk_with_friend")
TARGET = ("cafe", "talk_with_friend")
ARMS = ("fit", "speech", "front", "combined")
ALL = ("room", *ARMS)
RANGE = range(30, 200)
RATE = 16000
FRAMES = 96000
BLOCKS = 1000
DELAY = 174
WINDOW = FRAMES - DELAY


def digest(data):
    return sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write_once(path, data):
    if not isinstance(data, bytes):
        data = (json.dumps(data, indent=2, allow_nan=False) + "\n").encode()
    if path.is_file():
        if path.read_bytes() != data:
            raise ValueError(f"Preserved existing data in {path.name}")
        return
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as f:
        f.write(data)


def primary(s):
    return s["recipe"] in TARGET


def order(index):
    j = (index - RANGE.start) % len(ARMS)
    return ARMS[j:] + ARMS[:j]


def scenes():
    with (FIELD / "scenes.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 206
    ans = {}
    for index in RANGE:
        source = rows[6 + index]
        recipe = RECIPES[index % 6]
        name = f"scene_{index:04d}_{recipe}"
        assert source["recipe"] == recipe and source["scene"] == name
        assert int(source["seed"]) == 10000 + index and source["seconds"] == "6"
        ans[name] = {
            "index": index,
            "recipe": recipe,
            "input": source["input_pcm_sha256"],
            "dry": source["dry_sha256"],
            "scene": name,
        }
    return ans


def finished(name, arm):
    base = OUT / name / arm
    takes = sorted(base.glob("take-*/capture.json"))
    if len(takes) > 1:
        raise ValueError("Multiple completed recordings")
    return takes[0].parent if takes else None


def seed(name):
    import hashlib

    return int(hashlib.md5(name.encode()).hexdigest(), 16) % 100_000_000


def scorer():
    return digest(
        b"".join(
            (ROOT / p).read_bytes()
            for p in (
                "direction/conversation/score_clips.py",
                "hearing/score_qnx.py",
                "hearing/score.py",
                "hearing/common.py",
                "hearing/profiles.json",
            )
        )
    )
