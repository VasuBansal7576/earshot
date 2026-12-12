"""Build the synchronized transcript for the existing AMI cuts.

Put the AMI manual annotations v1.6.2 zip from
https://groups.inf.ed.ac.uk/ami/download/ in world/assets/ami/manual.zip.
The shipped transcript works without this archive or a network connection.
"""

import argparse
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "docs/evidence/field/meeting_inputs.json"
SITE = ROOT / "site/listen"
OUT = SITE / "meeting-words.js"
ARCHIVE = ROOT / "world/assets/ami/manual.zip"
SHA = "b56e5babb2496b8795deeeda7e71178d7fbc9963f94276cf2a3f4b56ebbc9f9d"
HEADER = """// AMI Consortium, ES2002a, manual annotations v1.6.2, CC BY 4.0.
// https://groups.inf.ed.ac.uk/ami/download/ · https://creativecommons.org/licenses/by/4.0/
// Clipped, regrouped and retimed by web/meeting_lines.py. Milliseconds from each excerpt.
window.EarshotMeetingWords="""
# Split the longer turns at phrase boundaries, always on a word onset.
BREAKS = {
    ("brief", "A"): [5010, 6680, 8200, 10770],
    ("brief", "B"): [5080, 10100],
    ("brief", "D"): [8960, 11800],
    ("finance", "B"): [7010, 9410],
    ("controls", "C"): [2220, 4380, 5520, 7380, 9140],
    ("controls", "D"): [5880, 10470],
}


def words(root, offset, length, breaks):
    rows = []
    for w in root:
        if w.tag != "w":
            continue
        start, end = (int(Decimal(w.attrib[k]) * 1000) - offset for k in ("starttime", "endtime"))
        if w.get("punc") and rows and start == rows[-1][-1][1] and start < length:
            rows[-1][-1][2] += w.text
            continue
        if end <= 0 or start >= length or start == end:
            continue
        if not rows or start in breaks:
            rows.append([])
        # Ellipses mark words straddling the actual audio boundary.
        text = ("…" if start < 0 else "") + w.text + ("…" if end > length else "")
        rows[-1].append([max(0, start), min(end, length), text])
    if rows:
        assert [r[0][0] for r in rows[1:]] == breaks
    return rows


def generate(clips):
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != SHA:
        raise ValueError("Expected AMI manual annotations v1.6.2")
    with ZipFile(ARCHIVE) as archive:
        speakers = {
            letter: ElementTree.fromstring(archive.read("words/ES2002a." + letter + ".words.xml"))
            for letter in "ABCD"
        }
    result = {}
    for clip in clips:
        name = clip["scene"]
        lines = []
        for speaker, root in speakers.items():
            for row in words(
                root, clip["offset_s"] * 1000, clip["seconds"] * 1000, BREAKS.get((name, speaker), [])
            ):
                lines.append([speaker, row])
        result[name] = sorted(lines, key=lambda item: item[1][0][0])
    return HEADER + json.dumps(result, ensure_ascii=False, separators=(",", ":")) + ";\n"


def check(text, clips):
    assert (
        hashlib.sha256(text.encode()).hexdigest()
        == "3ad8d8ccfcaf025076cbd01a10cd19574fef1fac2e319464c047de0cbd6fcef6"
    )
    assert text.startswith(HEADER) and text.endswith(";\n")
    result = json.loads(text[len(HEADER) : -2])
    manifest = json.loads((SITE / "meeting/index.json").read_text())
    assert manifest["delay"] == 64
    assert list(result) == [r["scene"] for r in clips] == [r["scene"] for r in manifest["cuts"]]
    for rows, clip, take in zip(result.values(), clips, manifest["cuts"], strict=True):
        assert clip["seconds"] == 12 and take["blocks"] == 2000
        last = {}
        previous = -1
        for speaker, row in rows:
            assert speaker in tuple("ABCD") and row[0][0] >= previous
            previous = row[0][0]
            for a, b, word in row:
                assert last.get(speaker, 0) <= a < b <= 12000
                last[speaker] = b
                assert isinstance(word, str) and word and "<" not in word
    print(
        "AMI transcripts",
        {k: (len(rows), sum(len(row) for _, row in rows)) for k, rows in result.items()},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Regenerate from the original annotations")
    args = parser.parse_args()
    inputs = json.loads(INPUTS.read_text())
    assert inputs["meeting"] == "ES2002a"
    excerpts = inputs["excerpts"]
    if args.build:
        output = generate(excerpts)
        check(output, excerpts)
        OUT.write_text(output)
    else:
        output = OUT.read_text()
        check(output, excerpts)
        if ARCHIVE.exists():
            assert output == generate(excerpts)
