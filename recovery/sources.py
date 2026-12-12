"""Use the same stereo packets as the Chrome kitchen study, checked against its receipts."""

import json
import sys
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "web/kitchen"))
import report as kitchen
import study as k

PUBLIC = ROOT / "docs/evidence/field/recovery"
ORDER = (False, True, True, False)
ALL = tuple(k.slots())
PILOT = ((14, -6, 0), (14, -6, 200), (0, 0, 400), (1, 0, 400))
FLAG = "models/big/continuation"


def fingerprint():
    paths = [HERE / p for p in (
        "PROTOCOL.md", "capture.py", "sources.py", "journal.h", "restore.h",
        "engine.c", "control.c", "build.sh", "overlay.py",
    )]
    paths.extend(ROOT / p for p in (
        "bridge/live.py", "bridge/phrase_trace.py", "web/kitchen/report.py",
        "qnx/schedule_trial.py", "qnx/src/ai.c", "models/agc.h",
        "models/c_infer/ai_engine.c", "models/c_infer/earshot.c", "models/c_infer/native_cells.h",
        "docs/evidence/field/build.json", "docs/evidence/field/kitchen/summary.json",
        "docs/evidence/field/native/2-neon.json",
    ))
    return {p.relative_to(ROOT).as_posix(): k.sha(p.read_bytes()) for p in paths}


def originals():
    # Use the independent reconstruction of the float32 input, byte for byte.
    site, extra = kitchen.layout()
    files = {key: (k.SITE / key).read_bytes() for key in site}
    with ZipFile(kitchen.BUNDLE) as z:
        assert len(z.namelist()) == len(extra) and set(z.namelist()) == extra
        files.update({key: z.read(key) for key in extra})
    receipt = json.loads(kitchen.SUMMARY.read_bytes())
    assert receipt.pop("archive_sha256") == k.sha(kitchen.BUNDLE.read_bytes())
    assert kitchen.audit(files)[0] == receipt
    bed = k.pcm(files["bed.wav"])
    pairs = {}
    for i, d, t in ALL:
        key = k.name(i, d, t)
        label = f"line-{i}.wav"
        voice = k.pcm(files[label])
        mix = kitchen.mixture(voice, bed, d)
        assert json.loads(files[key + ".json"])["input_sha256"] == k.sha(mix.tobytes())
        pairs[key] = (voice, mix)
    return pairs
