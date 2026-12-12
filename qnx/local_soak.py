"""Capture a new million-block trial on a verified disposable image only."""

import argparse
import hashlib
import json
import os
import subprocess
import sys

from build_record import RECORD, check, verify_guest
from cold_boot import PID, ROOT, SSH, VM, run
from stop_appliance import inspect, stop
from trial_paths import TRIALS

TRIAL = TRIALS["local"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--staged", action="store_true", help="use the newly created qualification guest")
    staged = p.parse_args().staged
    if not __debug__:
        p.error("Run with assertions enabled")
    os.environ["EARSHOT_TRIAL"] = "local"
    if (
        TRIAL.captures.exists()
        or TRIAL.timeline.exists()
        or (TRIAL.evidence / "endurance.json").exists()
    ):
        raise SystemExit("Preserved the previous local trial. Use make qualify for a fresh directory.")
    if staged and (
        os.environ.get("EARSHOT_RECHECK") != str(ROOT) or not (ROOT / "inputs.json").is_file()
    ):
        raise SystemExit("The staged test must run inside make qualify.")
    errors = check()
    if errors:
        raise SystemExit("Different source or runtime: " + ", ".join(errors))
    deploy = json.loads(RECORD.read_text())
    if hashlib.sha256((VM / "ifs.bin").read_bytes()).hexdigest() != deploy["appliance_ifs"]:
        raise SystemExit("Different guest image. Run make qualify to build and measure a new one.")
    if not staged:
        if PID.exists():
            raise SystemExit("A trial image may already be in use.")
        run()
    try:
        boot = json.loads((TRIAL.evidence / "boot.json").read_text())
        if not (
            inspect(int(PID.read_text()))
            and boot["trial"] == TRIAL.name
            and boot["ifs_sha256"] == deploy["appliance_ifs"]
            and SSH[2] == "2233"
        ):
            raise RuntimeError("Trial VM, boot record or SSH address mismatch")
        print("Verified", verify_guest(SSH, deploy["deployed"]), flush=True)
        py = sys.executable
        subprocess.run(
            [py, "qnx/low_delay.py", "--appliance", py, "-u", "qnx/endurance.py"], check=True, cwd=ROOT
        )
        subprocess.run([py, "qnx/verify_endurance.py"], check=True, cwd=ROOT)
        with (TRIAL.evidence / "playout.json").open("xb") as dest:
            subprocess.run(
                [
                    "node",
                    "tests/playout.cjs",
                    "--timing",
                    TRIAL.captures / "timing.csv",
                    "1000000",
                    "--save",
                    TRIAL.evidence / "returns.ns.gz",
                ],
                stdout=dest,
                check=True,
                cwd=ROOT,
            )
        with (TRIAL.evidence / "buffers.json").open("xb") as dest:
            subprocess.run(
                ["node", "tests/reserve.cjs", "--qualification", TRIAL.captures / "timing.csv"],
                stdout=dest,
                check=True,
                cwd=ROOT,
            )
    finally:
        if not staged:
            stop()


if __name__ == "__main__":
    main()
