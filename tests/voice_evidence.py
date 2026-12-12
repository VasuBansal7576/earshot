"""Recompute all published short-sample counts. A rejection is never a success."""

import math
import re
import statistics

from evidence import FIELD, read, require, rows


def yes(s):
    require(s in ("False", "True"), "Invalid decision")
    return s == "True"


def speaker(utterance):
    require(re.fullmatch(r"\d+-\d+-\d+", utterance), "Malformed utterance")
    return utterance.partition("-")[0]


def check(folder=FIELD):
    demo = read(folder / "voice.json")["results"]
    require(
        demo["absent"] == {"rejected": True}
        and demo["auto"]["selected"] == demo["a"]["selected"] != demo["b"]["selected"],
        "Two-reader selection",
    )
    pairs = rows(folder / "voice_pairs.csv")
    require(len(pairs) == 30, "Expected 10 three-way comparisons")
    for i in range(0, 30, 3):
        a, b, control = pairs[i : i + 3]
        require(
            len({(r["room_a"], r["room_b"]) for r in (a, b, control)}) == 1,
            "Different paired recordings",
        )
        require(
            all(
                speaker(r["enrollment"]) == speaker(r[key])
                and r["enrollment"] != r[key]
                for r, key in ((a, "room_a"), (b, "room_b"))
            ),
            "Enrollment overlap or wrong reader",
        )
        require(
            len({speaker(r["enrollment"]) for r in (a, b, control)}) == 3,
            "Reader overlap",
        )
        for r in (a, b, control):
            require(yes(r["absent"]) == (r is control), "Absent control mismatch")
            if yes(r["accepted"]) and r is not control:
                yes(r["intended_source_wins"])
                require(math.isfinite(float(r["si_snri_db"])), "Invalid SI-SNR")
            else:
                require(
                    not r["intended_source_wins"] and not r["si_snri_db"],
                    "Ineligible score",
                )
    rooms = rows(folder / "voice_rooms.csv")
    require(len(rooms) == 600, "Expected three conditions per room")
    for i in range(0, 600, 3):
        a, b, c = rooms[i : i + 3]
        require(
            (a["mode"], b["mode"], c["mode"]) == ("manual", "absent", "partner")
            and a["scene"] == b["scene"] == c["scene"]
            and a["scene"].startswith(f"scene_{i // 3:04d}_"),
            "Room order or role mismatch",
        )
        require(
            speaker(a["sample"]) != speaker(b["sample"]) and b["sample"] == c["sample"],
            "Room identity",
        )
        for r in (a, b, c):
            if yes(r["selected"]) and r is not b:
                require(
                    math.isfinite(float(r["target_si_snri_db"])), "Invalid room score"
                )
            else:
                require(not r["target_si_snri_db"], "Ineligible room score")
    result = read(folder / "voice_rooms.json")
    require(set(result) == {"manual", "absent", "partner"}, "Unexpected modes")
    for mode in ("manual", "absent", "partner"):
        selected = [r for r in rooms if r["mode"] == mode and yes(r["selected"])]
        gains = [
            float(r["target_si_snri_db"]) for r in selected if r["target_si_snri_db"]
        ]
        report = result[mode]
        require(
            report["attempts"] == 200 and report["accepted"] == len(selected),
            "Room selection count",
        )
        require(
            report["improved"] == (sum(v > 0 for v in gains) if gains else None),
            "Room improvement count",
        )
        avg = report["mean_accepted_si_snri_db"]
        require(
            math.isclose(avg, statistics.fmean(gains), abs_tol=1e-10)
            if gains
            else avg is None,
            "Mean change",
        )
    return result


if __name__ == "__main__":
    print(check())
