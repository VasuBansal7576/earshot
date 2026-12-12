"""Follow the difference from an uninterrupted take, including after the first main block."""

import argparse
import csv
import io
import json
from zipfile import ZipFile

import numpy as np
import report
import study as s


def compare(row, control, current, steady):
    """Squared stereo residual in the source block coordinates of the output log."""
    assert row["verified"] and control["target_ms"] == 0
    assert (row["index"], row["voice_db"]) == (control["index"], control["voice_db"])
    start, back = row["start"], row["back"]
    assert 0 < start < back < 999 and back - start == row["small"] + row["raw"]
    assert 2 * back - start + 2 <= 1000
    residual = current.astype(float) - steady
    energy = np.sum(np.square(residual.reshape(1000, 192)), axis=1)
    total = float(energy.sum())

    def fraction(lo, hi):
        return round(float(energy[lo:hi].sum()) / total, 9) if total else ""

    def rms(lo, hi):
        return round(float(np.sqrt(energy[lo:hi].mean() / 192)), 10)

    return {
        "restart": row["name"],
        "steady": control["name"],
        "restart_minus_steady_db": round(row["delta"] - control["delta"], 6),
        "fallback_first": start,
        "main_back": back,
        "other_nonmain_blocks": 1000 - row["lanes"][2] - (back - start),
        "control_nonmain_blocks": 1000 - control["lanes"][2],
        "before_share": fraction(0, start),
        "backup_and_switch_share": fraction(start, back + 1),
        "after_share": fraction(back + 1, 1000),
        "before_rms": rms(0, start),
        "backup_and_switch_rms": rms(start, back + 1),
        "equal_duration_after_rms": rms(back + 1, 2 * back - start + 2),
        "after_rms": rms(back + 1, 1000),
    }


def controls():
    # Four two-channel square pulses, one in each interval, including the
    # first crossfaded block from the returning main model.
    ref = np.zeros((96000, 2), dtype="<f4")
    cur = ref.copy().reshape(1000, 96, 2)
    cur[[9, 10, 13, 14]] = 0.25
    steady = dict(name="control", index=3, voice_db=0, target_ms=0, delta=4, lanes=[4, 0, 996])
    sent = dict(steady, name="restart", delta=1, verified=True, start=10, back=13,
                small=3, raw=0, lanes=[4, 3, 993])
    result = compare(sent, steady, cur.reshape(ref.shape), ref)
    assert result["restart_minus_steady_db"] == -3
    assert result["before_share"] == result["after_share"] == 0.25
    assert result["backup_and_switch_share"] == 0.5
    assert result["equal_duration_after_rms"] == 0.125
    assert result["control_nonmain_blocks"] == result["other_nonmain_blocks"] == 4
    assert compare(sent, steady, ref, ref)["after_share"] == ""


def export():
    summary = json.loads(report.SUMMARY.read_bytes())
    targets = [r for r in summary["trials"] if r["target_ms"]]
    controls = {r["name"]: r for r in summary["trials"] if not r["target_ms"]}
    assert len(targets) == 21 and len(controls) == 15
    assert summary["archive_sha256"] == s.sha(report.BUNDLE.read_bytes())
    with ZipFile(report.BUNDLE) as z:
        def audio(r):
            name = r["name"] + ".wav"
            raw = (s.SITE / name).read_bytes() if r["index"] == 14 else z.read(name)
            assert s.sha(raw) == summary["files"][name]
            return s.pcm(raw)

        rows = []
        for row in targets:
            control = controls[s.name(row["index"], row["voice_db"], 0)]
            rows.append(compare(row, control, audio(row), audio(control)))
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("publish", "check"))
    args = parser.parse_args()
    path = s.PUBLIC / "after.csv"
    controls()
    raw = export()
    if args.action == "publish":
        s.put(path, raw)
    assert path.read_bytes() == raw
    print("Checked the complete difference signal in all 21 pairs.")
