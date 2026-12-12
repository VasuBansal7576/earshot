"""Fetch the original model only. Never accept a changed checkpoint or script."""

import argparse
import csv
import io
from urllib.request import urlopen

from collection import fs, save

ASSETS = fs.ASSETS / "yamnet"
REV = "bdd08ddf6f23b0ee43f18dc3c531b0ca3daff9cd"
BASE = f"https://raw.githubusercontent.com/tensorflow/models/{REV}/research/audioset/yamnet/"
HDF = "https://storage.googleapis.com/audioset/yamnet.h5"
FILES = {
    "yamnet.h5": (HDF, "13c3308955bbfaef262f175ac9c40e47b134573a93984f009220dd7cc12a1744"),
    "classes.csv": (
        BASE + "yamnet_class_map.csv",
        "cdf24d193e196d9e95912a2667051ae203e92a2ba09449218ccb40ef787c6df2",
    ),
    "features.py": (
        BASE + "features.py",
        "e6cd53f81d072c7c43be4c7fff2b9dd0c5ccc7d64f2fbcfc85b44013d6d2ed5e",
    ),
    "params.py": (
        BASE + "params.py",
        "925bb1e62461016031f98aea09aeac28975dd516f5747513767de5d1b06b6145",
    ),
    "yamnet.py": (
        BASE + "yamnet.py",
        "7ef3df32b7ecb782490b5a04d7581a23cfcf701dbf476bc4d03deefe22cdb040",
    ),
}
SIREN = (317, 318, 319, 390, 391)
HORN = (302, 312)


def verify(reference=False, download=False):
    for name, (url, expected) in FILES.items():
        if name.endswith(".py") and not reference:
            continue
        path = ASSETS / name
        if download and not path.exists():
            with urlopen(url, timeout=90) as stream:
                data = stream.read(16 * 1024 * 1024)
            if fs.sha(data) != expected:
                raise ValueError(f"Unexpected download for {name}")
            save(path, data)
        if fs.sha(path.read_bytes()) != expected:
            raise ValueError(f"Checksum mismatch for {name}")
    with io.StringIO((ASSETS / "classes.csv").read_text(encoding="utf-8")) as f:
        labels = {int(x["index"]): x["display_name"] for x in csv.DictReader(f)}
    assert set(labels) == set(range(521))
    assert all("siren" in labels[i].lower() for i in SIREN)
    assert all("horn" in labels[i].lower() for i in HORN)
    return [labels[i] for i in SIREN + HORN]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reference",
        action="store_true",
        help="Also retrieve the pinned upstream TensorFlow implementation",
    )
    args = parser.parse_args()
    print(verify(args.reference, download=True))
