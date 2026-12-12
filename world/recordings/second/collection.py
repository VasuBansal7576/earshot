"""Split development recordings by uploader, before tuning the second detector."""

import argparse
import csv
import io
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import sources as fs

ROOT = fs.ROOT
OUT = fs.OUT / "second"
FROZEN = HERE / "development.json"
LABELS = "labels/dev.csv"
META = "metadata/dev_clips_info_FSD50K.json"
LABEL_HASH = "ce4ab5f01baa5a52b0ec892edaf137a7560743fce3a70155f8bf975c197ded1b"
META_HASH = "b31a2eb130aea6d545d4b48511b24dfd0120420567a8d1066c52d54968bb3735"
EXTRA = [
    "Alarm",
    "Telephone",
    "Bell",
    "Car",
    "Engine",
    "Bird",
    "Singing",
    "Bowed_string_instrument",
    "Brass_instrument",
    "Wind_instrument_and_woodwind_instrument",
    "Music",
    "Speech",
    "Domestic_sounds_and_home_sounds",
]


def read(file):
    return json.loads(file.read_bytes())


def save(file, raw):
    file.parent.mkdir(parents=True, exist_ok=True)
    if file.is_file():
        if file.read_bytes() != raw:
            raise ValueError(f"Different data already exists at {file}")
    else:
        with file.open("xb") as stream:
            stream.write(raw)


def lock(file, value):
    save(file, fs.dump(value).encode())


def rank(word):
    return fs.sha(("Earshot FSD50K trial v1 " + str(word)).encode())


def partition(by):
    return "check" if int(rank(by), 16) % 5 < 2 else "tune"


def metadata():
    cached = ROOT / "models/downloads/quality/FSD50K-dev_clips_info_FSD50K.json"
    if not cached.is_file():
        cached = fs.ASSETS / META
    if not cached.is_file():
        with urlopen(fs.BASE + META, timeout=60) as result:
            data = result.read(32 * 1024**2)
        assert fs.sha(data) == META_HASH
        save(cached, data)
    data = cached.read_bytes()
    labels = fs.fetch(LABELS)
    assert fs.sha(data) == META_HASH and fs.sha(labels) == LABEL_HASH
    return json.loads(data), list(csv.DictReader(io.StringIO(labels.decode())))


def select():
    users, rows = metadata()
    fixed = read(fs.LOCK)["selection"]
    excluded = {entry["by"] for entry in fixed}
    assert len(users) == len(rows) == len({item["fname"] for item in rows}) == 40966
    assert not {str(item["id"]) for item in fixed}.intersection(users)
    main = []
    reserve = {tag: [] for tag in EXTRA}
    for row in rows:
        key = row["fname"]
        attrs = users[key]
        by = attrs["uploader"]
        if attrs["license"] != fs.CC0 or by in excluded:
            continue
        tags = row["labels"].split(",")
        group = next((a for a in fs.GROUPS if a in tags), None)
        label = group or next((a for a in EXTRA if a in tags), None)
        if not label:
            continue
        entry = {
            "id": int(key),
            "group": label,
            "by": by,
            "split": partition(by),
            "title": attrs["title"],
            "url": f"https://freesound.org/s/{key}/",
        }
        if group:
            main.append(entry)
        else:
            reserve[label].append(entry)
    assert len(main) == 439
    for values in reserve.values():
        uses = Counter()
        for entry in sorted(values, key=lambda v: rank(v["id"])):
            by = entry["by"]
            if uses[by] < 2:
                uses[by] += 1
                main.append(entry)
            if sum(uses.values()) >= 24:
                break
    assert len(main) == 717 and len({x["id"] for x in main}) == 717
    order = sorted(main, key=lambda x: x["id"])
    return {
        "revision": fs.REV,
        "license": fs.CC0,
        "metadata": META_HASH,
        "labels": LABEL_HASH,
        "selection": order,
    }


def download(row):
    sid = row["id"]
    raw = fs.fetch(f"clips/dev/{sid}.wav")
    return {"id": sid, "sha256": fs.sha(raw), "bytes": len(raw)}


def subset(phase):
    if phase == "eval":
        return read(fs.LOCK)["selection"]
    return [x for x in read(FROZEN)["selection"] if x["split"] == phase]


def fetch(phase):
    data = []
    with ThreadPoolExecutor(max_workers=2) as workers:
        for entry in workers.map(download, subset(phase)):
            data.append(entry)
            if len(data) % 25 == 0:
                print(phase, len(data), flush=True)
    lock(OUT / phase / "files.json", data)
    print(phase, len(data), "files,", sum(x["bytes"] for x in data), "bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", choices=["tune", "check"])
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run with checks enabled.")
    manifest = select()
    assert read(FROZEN) == manifest
    for phase in ["tune", "check"]:
        rows = subset(phase)
        print(
            phase,
            len(rows),
            len({x["by"] for x in rows}),
            "uploaders",
            [sum(x["group"] == g for x in rows) for g in list(fs.GROUPS)[:2]],
        )
    if args.audio:
        fetch(args.audio)
