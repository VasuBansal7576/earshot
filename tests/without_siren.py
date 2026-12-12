"""Pairing checks for the without-siren experiment. No guest, model calls or participant data."""

import argparse
import copy
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "direction/conversation"))

import cases as c
import report_control as check
import results
import subtract as sub


def reject(action):
    try:
        action()
    except (AssertionError, KeyError, ValueError):
        return
    raise AssertionError("A broken pair passed validation")


def known():
    old = check.previous(sub.cases())
    table = []
    for name, data in old.items():
        row = {"scene": name}
        for arm in c.ALL:
            for tag in ("with", "without"):
                row[arm + "_" + tag] = data[arm]
        for k in check.METHODS:
            for tag in ("with", "without"):
                row[k + "_vs_speech_" + tag] = data[k] - data["speech"]
            row[k + "_difference"] = 0.0
        table.append(row)
    paired = check.compare(table)
    assert paired["with"] == paired["without"]
    assert paired["with"]["combined_minus"] == c.read(c.SUMMARY)["primary"]["combined_minus"]
    for change in paired["paired_changes"].values():
        assert change["mean"] == 0 and change["ci95"] == [0.0, 0.0] and change["tied"] == 57
    table[0]["front_vs_speech_with"] += 0.02
    reject(lambda: check.compare(table))
    print("PASS identical pairs give zero difference and an inconsistent contrast is rejected")


def records():
    saved = check.check()
    files = results.lines(check.CAPTURES)
    with check.SCORES.open() as f:
        values = list(csv.DictReader(f))

    def altered(fn):
        raw, scored = copy.deepcopy((files, values))
        fn(raw, scored)
        check.validate(saved["identity"], raw, scored)

    def switch(rows, values):
        values[4], values[9] = values[9], values[4]

    def duplicate(rows, values):
        rows[-1]["takes"][0]["trace"] = rows[1]["takes"][0]["trace"]

    def unchanged(rows, values):
        rows[1]["input"] = rows[1]["original"]

    def shifted(rows, values):
        values[3]["delay"] = "0"

    def warnings(rows, values):
        rows[-1]["takes"][1]["warnings"] = 1010

    def scorer(rows, values):
        values[2]["scorer"] = c.scorer()

    def siren(rows, values):
        rows[0]["siren"] = "0" * 64

    def angle(rows, values):
        rows[0]["takes"][0]["candidate"] = "f" * 64

    for mutation in (switch, duplicate, unchanged, shifted, warnings, scorer, siren, angle):
        reject(lambda fn=mutation: altered(fn))
    print("PASS changed audio, alignment, detector, scorer and trace associations rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", action="store_true")
    if not __debug__:
        parser.error("Enable assertions")
    known()
    if parser.parse_args().records:
        records()
