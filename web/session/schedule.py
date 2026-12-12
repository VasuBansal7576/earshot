"""Prepare four offline listening forms before inspecting any guest outputs."""

import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
ITEMS = json.loads((HERE / "items.json").read_text())
MODES = ("room", "fit", "speech", "combined")
FORMS = "ABCD"


def design():
    assert len(ITEMS) == len({row["utterance"].split("-")[0] for row in ITEMS}) == 24
    assert len({row["id"] for row in ITEMS}) == 24
    rnd = random.Random(375)
    by_room = [[r["id"] for r in ITEMS if r["id"] % 6 == i] for i in range(6)]
    for group in by_room:
        assert len(group) == 4
        rnd.shuffle(group)
    order = []
    for k in range(4):
        rooms = list(range(6))
        while True:
            rnd.shuffle(rooms)
            if k and rooms[0] == order[-1][0] % 6:
                continue
            trial = order + [(by_room[r][k], (r + k) % 4) for r in rooms]
            if all(x[1] != y[1] for x, y in zip(trial, trial[1:])):
                order = trial
                break
    forms = {}
    for offset, form in enumerate(FORMS):
        keys = [[0, 0, 1, 1, 2, 2] for _ in MODES]
        for row in keys:
            rnd.shuffle(row)
        trials = []
        for number, start in order:
            arm = (start + offset) % 4
            choices = [1, 2]
            rnd.shuffle(choices)
            choices.insert(keys[arm].pop(), 0)
            trials.append(dict(item=number, mode=MODES[arm], choices=choices))
        forms[form] = trials
    return forms


def verify(forms):
    assert set(forms) == set(FORMS)
    ids = [r["id"] for r in ITEMS]
    for trials in forms.values():
        assert sorted(t["item"] for t in trials) == sorted(ids)
        assert all(sorted(t["choices"]) == [0, 1, 2] for t in trials)
        for k in range(0, 24, 6):
            assert sorted(t["item"] % 6 for t in trials[k : k + 6]) == list(range(6))
        for mode in MODES:
            rows = [t for t in trials if t["mode"] == mode]
            assert sorted(t["item"] % 6 for t in rows) == list(range(6))
            assert sorted(t["choices"].index(0) for t in rows) == [0, 0, 1, 1, 2, 2]
    for slot in zip(*forms.values(), strict=True):
        assert len({t["item"] for t in slot}) == 1
        assert {t["mode"] for t in slot} == set(MODES)


if __name__ == "__main__":
    forms = design()
    verify(forms)
    path = HERE / "forms.json"
    if path.is_file():
        assert json.loads(path.read_text()) == forms
    else:
        path.write_text(json.dumps(forms, indent=1) + "\n")
    print("Four balanced forms. Six unique rooms per mode, one mode per item and form.")
