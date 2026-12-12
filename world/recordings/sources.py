"""Select whole CC0 recordings from a pinned FSD50K evaluation set."""

import argparse
import csv
import hashlib
import io
import json
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LOCK = HERE / "clips.json"
OUT = ROOT / "world/out/recordings"
ASSETS = ROOT / "world/assets/recordings"
REV = "ccf1acaff12f3f4a4c10052dddafbb6d22152c9b"
BASE = f"https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/{REV}/"
LABELS = "labels/eval.csv"
META = "metadata/eval_clips_info_FSD50K.json"
HASH = {
    LABELS: "ef861a4619691783bfceb7f43e1a395dcf969150ba4ad34dcb36b93abd26b3d6",
    META: "ced921d00c4f7ace86b92c259689a1a40a8452808e93235021165ad2d8b77e6c",
}
CC0 = "http://creativecommons.org/publicdomain/zero/1.0/"
GROUPS = {
    "Siren": 34,
    "Vehicle_horn_and_car_horn_and_honking": 31,
    "Doorbell": 17,
    "Bicycle_bell": 30,
    "Microwave_oven": 40,
    "Dishes_and_pots_and_pans": 82,
    "Traffic_noise_and_roadway_noise": 54,
}
EXAMPLES = [58014, 58015, 378257, 405590, 17124, 2539, 137134, 190031]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def select(labels, metadata):
    assert sha(labels) == HASH[LABELS] and sha(metadata) == HASH[META]
    table = json.loads(metadata)
    rows = list(csv.DictReader(io.StringIO(labels.decode("utf-8"))))
    assert len(rows) == len(table) == len({row["fname"] for row in rows}) == 10231
    chosen = []
    for row in sorted(rows, key=lambda r: int(r["fname"])):
        sid = row["fname"]
        meta = table[sid]
        tags = row["labels"].split(",")
        kind = next((k for k in GROUPS if k in tags), None)
        if meta["license"] == CC0 and kind is not None:
            chosen.append(
                dict(
                    id=int(sid),
                    group=kind,
                    labels=tags,
                    by=meta["uploader"],
                    title=meta["title"],
                    license=CC0,
                    original=f"https://freesound.org/s/{sid}/",
                )
            )
    assert Counter(x["group"] for x in chosen) == GROUPS
    assert set(EXAMPLES) <= {x["id"] for x in chosen}
    return dict(revision=REV, labels=HASH, examples=EXAMPLES, selection=chosen)


def fetch(name):
    file = ASSETS / name
    if not file.is_file():
        file.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(4):
            try:
                with urlopen(
                    Request(BASE + name, headers={"User-Agent": "Earshot-research/1.0"}), timeout=30
                ) as r:
                    payload = r.read(8 * 1024**2)
                    assert 0 < len(payload) < 8 * 1024**2
                    if name.endswith(".wav"):
                        assert payload[:4] == b"RIFF" and payload[8:12] == b"WAVE"
                    if name in HASH:
                        assert sha(payload) == HASH[name]
                tmp = file.with_suffix(file.suffix + f".{os.getpid()}.part")
                tmp.write_bytes(payload)
                tmp.replace(file)
                break
            except (OSError, AssertionError):
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
    return file.read_bytes()


def samples(sid):
    return fetch(f"clips/eval/{int(sid)}.wav")


def download(sid):
    try:
        payload = samples(sid)
        assert payload[:4] == b"RIFF" and payload[8:12] == b"WAVE"
        return {"id": sid, "bytes": len(payload), "sha256": sha(payload)}
    except (AssertionError, OSError) as error:
        return {"id": sid, "error": type(error).__name__}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions.")
    manifest = select(fetch(LABELS), fetch(META))
    assert LOCK.read_bytes() == dump(manifest).encode("utf-8")
    print("Verified all 10,231 labels, 288 CC0 recordings and 8 replay choices.", flush=True)
    if args.audio:
        OUT.mkdir(parents=True, exist_ok=True)
        data = []
        with ThreadPoolExecutor(max_workers=3) as pool:
            for item in pool.map(download, [row["id"] for row in manifest["selection"]]):
                data.append(item)
                if "error" in item or len(data) % 24 == 0:
                    print(len(data), item, flush=True)
        target = OUT / "downloads.json"
        if any("error" in item for item in data):
            (OUT / f"incomplete-{time.time_ns()}.json").write_text(dump(data))
            raise SystemExit("Incomplete recording set. See the list of unavailable IDs.")
        if target.exists():
            assert json.loads(target.read_text()) == data
        else:
            target.write_text(dump(data))
        print("Total bytes", sum(item["bytes"] for item in data))
