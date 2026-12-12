"""Recompute public outcomes without a QNX image, training assets or a running service."""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = [
    ("tests/gate.py", "--check", "--verbose"),
    ("tests/publish_metrics.py", "--check"),
    ("tests/meter_scores.py", "--check"),
    ("tests/shortcut_scores.py", "--check"),
    ("tests/voice_evidence.py",),
    ("tests/direction_evidence.py", "--player"),
    ("tests/turn_evidence.py",),
    ("tests/site_links.py",),
    ("tests/fader_controls.py",),
    ("web/studio_pack.py", "--check"),
    ("world/recipes.py", "--check"),
    ("qnx/lesson.py",),
    ("qnx/lesson.py", "--take", "pause"),
    ("qnx/timing_archive.py", "--check"),
    ("tests/timing.py",),
    ("tests/deferred_trace.py",),
    ("qnx/archive_compare.py", "--check"),
    ("qnx/schedule_results.py", "--check"),
    ("tests/lesson_evidence.py",),
    ("bridge/comparison.py", "--check"),
    ("tests/audit_mutations.py",),
    ("web/offline.py", "--check"),
]


def main():
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    if not shutil.which("node"):
        raise SystemExit("Node.js is required to replay the phone code.")
    for script, *options in CHECKS:
        print("Checking", script, flush=True)
        subprocess.run([sys.executable, "-B", script, *options], cwd=ROOT, check=True)
    for trial in ("soak", "quiet"):
        folder = ROOT / "docs/evidence/field" / trial
        if trial == "quiet" and not (folder / "endurance.json").exists():
            continue
        subprocess.run(
            ["node", "tests/playout.cjs", "--archive", folder / "returns.ns.gz", "--check"],
            cwd=ROOT, check=True,
        )
    print("Published outcomes reproduced, including each failed target.")


if __name__ == "__main__":
    main()
