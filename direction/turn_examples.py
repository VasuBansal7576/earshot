"""Use the earliest example of every outcome in seed order. No listening-based selection."""

from turn_results import ROOT, digest, useful, verify

DEST = ROOT / "direction/out/turn/listening"
LABELS = {
    "better": (
        "A stays in the room",
        "Two voices overlap. Face forward follows the direction of your head. Follow A uses the opening sample instead.",
    ),
    "miss": (
        "A match that falls short",
        "A is still speaking. The match fell short of the signal test. Try A alone, then switch back to Follow A.",
    ),
    "declined": (
        "No clear match",
        "A is present but the matcher declined to choose. The room and directional versions remain available.",
    ),
    "wrong": (
        "A leaves · false match",
        "A stops speaking at the turn and C takes their seat. Earshot incorrectly picked a voice anyway.",
    ),
    "left": (
        "A leaves · no match",
        "A leaves at the turn and C takes their seat. This time Earshot makes no match.",
    ),
}


def choices(rows):
    found = {}
    for row in rows:
        for key in ("present", "absent"):
            room = row[key]
            k = room["picks"]["follow"]
            if key == "absent":
                tag = "left" if k is None else "wrong"
            else:
                tag = "declined" if k is None else ("better" if useful(room["choices"][k]) else "miss")
            found.setdefault(tag, (row, key))
    for tag in LABELS:
        if tag in found:
            yield tag, *found[tag]


def prepare():
    import numpy as np
    from turn_scenes import scenes

    _, rows = verify()
    selected = {tag: (row, key) for tag, row, key in choices(rows)}
    DEST.mkdir(parents=True, exist_ok=True)
    for info, cue, present, absent in scenes("test"):
        for tag in list(selected):
            row, key = selected[tag]
            if row["scene"]["seed"] != info["seed"]:
                continue
            view = present if key == "present" else absent
            assert info == row["scene"] and digest(cue.stereo.tobytes()) == row["first"]["room"]
            assert digest(view.stereo.tobytes()) == row[key]["room"]
            target = np.concatenate(
                (cue.references[0], view.references[0] if key == "present" else np.zeros(96000, "<f4"))
            )
            np.savez(DEST / f"{tag}.npz", cue=cue.stereo, room=view.stereo, target=target)
            print(tag, info["seed"], key)
            del selected[tag]
        if not selected:
            break
    assert not selected


if __name__ == "__main__":
    prepare()
