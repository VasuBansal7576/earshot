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
    ("web/controller.py",),
    ("web/meeting_lines.py",),
    ("web/conversation.py","--check"),
    ("web/conversation_trace.py",),
    ("tests/conversation.py","--records"),
    ("tests/fader_controls.py",),
    ("web/preset_examples.py", "--check"),
    ("tests/fader_rejections.py",),
    ("tests/monitor_evidence.py",),
    ("world/recordings/report.py", "--check"),
    ("world/recordings/readers/check.py",),
    ("world/recordings/second/score.py", "--check"),
    ("world/recordings/second/tests.py", "--archive"),
    ("web/studio_pack.py", "--check"),
    ("web/remix/build.py", "--check"),
    ("world/recipes.py", "--check"),
    ("tests/room_inputs.py",),
    ("tests/file_window.py",),
    ("tests/rejoin.py",),
    ("qnx/window_results.py", "--check"),
    ("qnx/lesson.py",),
    ("qnx/lesson.py", "--take", "pause"),
    ("web/word/card.py","--check"),
    ("qnx/timing_archive.py", "--check"),
    ("tests/timing.py",),
    ("tests/native_execution.py",),
    ("web/compute/build.py", "--check"),
    ("tests/deferred_trace.py",),
    ("qnx/archive_compare.py", "--check"),
    ("qnx/schedule_results.py", "--check"),
    ("tests/lesson_evidence.py",),
    ("tests/upstream_evidence.py",),
    ("bridge/comparison.py", "--check"),
    ("tests/audit_mutations.py",),
    ("web/offline.py", "--check"),
    ("web/session/build.py", "--check"),
    ("tests/recheck.py", "--check"),
    ("tests/held_input.py",),
    ("web/voice_speed/report.py", "--check"),
    ("web/stems/study.py", "--check"),
    ("direction/table/report.py", "--check"),
    ("infra/ticks/report.py", "--check"),
    ("direction/conversation/report_control.py",),
    ("tests/without_siren.py", "--records"),
    ("web/passing.py",),
    ("web/openings.py",),
    ("web/kitchen/report.py", "check"),
    ("web/kitchen/after.py", "check"),
    ("recovery/controls.py",),
    ("recovery/evidence.py", "--check"),
    ("recovery/player.py", "--check"),
    ("tests/words.py",),
    ("captions/study.py", "--check"),
    ("web/word_lookup.py", "--check"),
    ("models/c_infer/accelerate/endurance_trial.py", "--check"),
    ("tests/long_audio/verify.py", "--check"),
    ("web/gradual/study.py", "--check"),
    ("web/long_results.py", "--check"),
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
    subprocess.run(["node", "tests/reserve.cjs", "--check"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/stall.cjs", "--check"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/loop_core.cjs"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/saved_takes.cjs", "--check"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/repeat.cjs"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/kitchen_controls.cjs"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/kitchen_capture.cjs"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/spot.cjs"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/live_reports.cjs"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/mix_snapshot.cjs"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/wave.cjs"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/ab.cjs"], cwd=ROOT, check=True)
    subprocess.run(["node", "tests/restart.cjs"], cwd=ROOT, check=True)
    print("Published outcomes reproduced, including each failed target.")


if __name__ == "__main__":
    main()
