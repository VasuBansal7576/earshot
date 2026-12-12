"""Verify the room-override display from the original QNX traces of the listening examples."""

import argparse
import gzip
import io
import json
from itertools import groupby
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import conversation as demo
import numpy as np
import soundfile as sf

c = demo.c
ARCHIVE = c.FIELD / "conversation_traces.zip"
VIEW = demo.SITE / "listen/conversation-timing.json"


def source():
    study = demo.results.check()
    demo.check(study)
    selections = {v["scene"]: v for v in c.read(demo.INDEX)["clips"]}
    for row in demo.results.lines(c.CAPTURES):
        if row["scene"] in selections:
            example = selections[row["scene"]]
            for take in row["takes"]:
                assert take["scene"] == row["scene"]
                yield f"{example['id']}-{take['arm']}.jsonl.gz", take, example


def pack():
    out = io.BytesIO()
    with ZipFile(out, "w", compression=ZIP_STORED) as z:
        for name, take, _ in source():
            path = c.finished(take["scene"], take["arm"]) / "trace.jsonl.gz"
            raw = path.read_bytes()
            assert c.digest(raw) == take["trace"]
            z.writestr(ZipInfo(name), raw)
    c.write_once(ARCHIVE, out.getvalue())


def analyze(take, example, raw):
    if c.digest(raw) != take["trace"]:
        raise ValueError("Guest trace has changed")
    records = [json.loads(line) for line in gzip.decompress(raw).splitlines()]
    assert len(records) == c.BLOCKS + take["held"]
    seq = 0
    retained = []
    for j, row in enumerate(records):
        assert row["session"] == take["session"] and row["id"] == take["first_id"] + j
        assert row["host_repeat"] in (0, 1)
        assert row["seq"] == seq - row["host_repeat"] >= 0
        assert row["ladder"] in (0, 1, 2) and 0 <= row["safety"] <= 6
        if not row["host_repeat"]:
            retained.append(row)
            seq += 1
    assert seq == c.BLOCKS
    assert [sum(r["ladder"] == i for r in retained) for i in range(3)] == take["ladder"]
    assert sum(0 < r["safety"] < 6 for r in retained) == take["warnings"]
    assert sum(r["safety"] == 6 for r in retained) == take["missing"]
    # Undo the published constant level match and check every complete block's peak.
    file = example["files"][take["arm"]]
    y, sr = sf.read(demo.SITE / file["path"])
    assert sr == c.RATE and y.shape == (c.WINDOW, 2)
    first = (c.DELAY + 95) // 96
    full = y[first * 96 - c.DELAY :].reshape(-1, 192)
    np.testing.assert_allclose(
        np.max(abs(full), axis=1) / file["gain"],
        [r["peak"] for r in retained[first:]],
        atol=1.3e-7 / file["gain"] + 1e-8,
        rtol=1e-6,
    )

    # End-exclusive sample offsets in the trimmed excerpt.
    bounds = []
    end = 0
    for state, group in groupby(retained, lambda r: r["safety"]):
        end += 96 * sum(1 for _ in group)
        if end > c.DELAY:
            bounds.append([end - c.DELAY, state])
    assert bounds[-1][0] == c.WINDOW
    return bounds


def verify():
    stored = list(source())
    data = {}
    with ZipFile(ARCHIVE) as z:
        assert z.namelist() == [item[0] for item in stored]
        for name, take, example in stored:
            info = z.getinfo(name)
            assert info.compress_type == ZIP_STORED and info.file_size < 256 * 1024
            labels = analyze(take, example, z.read(name))
            data.setdefault(str(example["id"]), {})[take["arm"]] = labels
    assert all(set(row) == set(c.ARMS) for row in data.values())
    return {
        "frames": c.WINDOW,
        "selection": c.digest(demo.INDEX.read_bytes()),
        "archive": c.digest(ARCHIVE.read_bytes()),
        "clips": data,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--publish", action="store_true")
    if not __debug__:
        cli.error("Run with assertions enabled")
    if cli.parse_args().publish:
        pack()
        c.write_once(VIEW, verify())
    assert c.read(VIEW) == verify()
    print(
        "Verified all guest override times and aligned sample peaks for",
        len(c.read(VIEW)["clips"]),
        "rooms",
    )
