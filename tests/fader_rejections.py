"""Reject stale, shuffled or physically inconsistent gain comparisons and mismatched presets."""

import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "qnx"), str(ROOT / "web")]
from fader_scores import FIELD, SUMMARY, TRACES, load, measure
from preset_examples import DEST, MEDIA, check


def bad(action, *args):
    try:
        action(*args)
    except (AssertionError, ValueError):
        return
    raise AssertionError("Corrupt comparison accepted")


def verify():
    trials = [json.loads(line) for line in TRACES.read_text().splitlines()]
    labels = load(FIELD / "meter_inputs.json")["labels"]
    assert measure(trials, labels) == load(SUMMARY)["observed"]
    bad(measure, trials[:-1], labels)
    bad(measure, [trials[1], trials[0], *trials[2:]], labels)
    bad(measure, trials, labels[::-1])
    for path, value in [
        (("input", "target"), -1),
        (("runs", "6", "settings", "gains", 0), -60),
        (("runs", "0", "source_blocks"), 834),
        (("runs", "0", "peak"), 1),
        (("runs", "-6", "trace_sha256"), trials[1]["runs"]["-6"]["trace_sha256"]),
        (("runs", "6", "input_sha256"), trials[1]["input"]["sha256"]),
        (("runs", "0", "first_tick"), trials[-1]["runs"]["0"]["first_tick"]),
        (("moments", "samples"), 0),
        (("moments", "target2"), 0),
        (("moments", "returns", "0", "output2"), 0),
        (("moments", "returns", "-6", "target_output"), float("nan")),
    ]:
        rows = [deepcopy(trials[0]), *trials[1:]]
        item = rows[0]
        for name in path[:-1]:
            item = item[name]
        item[path[-1]] = value
        bad(measure, rows, labels)
    data = load(DEST)
    for path, value in [
        (("delay",), 65),
        (("rooms", "kitchen", "studio_scene"), 3),
        (("rooms", "kitchen", "audio", "room", "file"), "park-room.flac"),
        (("rooms", "kitchen", "audio", "cafe", "sha256"), "0" * 64),
        (("rooms", "kitchen", "runs", "cafe", "settings", "g_voice_db"), 0),
        (("rooms", "kitchen", "runs", "nature", "settings", "tracks"), 0),
    ]:
        damaged = deepcopy(data)
        item = damaged
        for name in path[:-1]:
            item = item[name]
        item[path[-1]] = value
        bad(check, damaged, MEDIA)
    print("PASS 14 corrupted fader records and six altered preset comparisons rejected")


if __name__ == "__main__":
    verify()
