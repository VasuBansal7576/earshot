"""Check staging, read-only input protection, exclusive ports and PID ownership. No guest access."""

import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "qnx"))
import build_record as build
import qualify as q
import stop_appliance as finish


def reject(kind, action):
    try:
        action()
    except kind:
        return
    raise AssertionError(f"{action} did not raise {kind}")


def checks():
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder).resolve() / "out/recheck-fixture"
        q.stage(base)
        reject(FileExistsError, lambda: q.stage(base))
        snapshot = json.loads((base / "inputs.json").read_text())
        assert sorted(k for k in snapshot if k.startswith("docs/")) == [
            "docs/evidence/field/alarm_plan.json"
        ]
        assert not any(
            (base / f).exists()
            for f in (
                "infra/state",
                "world/assets",
                "models/downloads",
                "bridge/out",
                "infra/vm",
                "qnx/build",
            )
        )
        for command in (
            ["bash", "-n", "qnx/qualification.sh"],
            ["make", "-n", "contract", "classes", "parity", "fitting", "alarm", "detector-time"],
            [
                "make",
                "-n",
                "-C",
                "qnx",
                "-f",
                "Makefile.guest",
                "PIPELINE=real",
                "SAFETY=real",
                "AI=ort",
            ],
        ):
            subprocess.run(command, cwd=base, stdout=subprocess.DEVNULL, check=True)
        trial = subprocess.run([sys.executable, "tests/gate.py", "--trial", "local"], cwd=base,
                               stdout=subprocess.DEVNULL, check=False)
        assert trial.returncode == 1
        entries = base / "docs/evidence/field/local/gate.jsonl"
        outcomes = [json.loads(line) for line in entries.read_text().splitlines()]
        assert len(outcomes) == 18 and all(x["result"] == "OPEN" for x in outcomes)
        saved = base / "docs/evidence/field/build.json"
        saved.write_text("frozen")
        with patch.object(build, "RECORD", saved):
            reject(FileExistsError, build.record)
            assert saved.read_text() == "frozen"
        with socket.socket() as occupied:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen(1)
            with patch.object(q, "PORTS", (occupied.getsockname()[1],)):
                reject(RuntimeError, q.idle)
        reject(RuntimeError, finish.recheck)
        with (
            patch.object(finish, "INFRA", base / "infra"),
            patch.dict(os.environ, EARSHOT_RECHECK=str(base)),
        ):
            isolated = finish.recheck()
            assert isolated.port == "2222" and isolated.vm.is_relative_to(base)
            for guest in (isolated, finish.APPLIANCE):
                command = (
                    f"{os.getuid()} S {finish.EXE} -drive file={guest.vm}/disk-qemu,format=raw "
                    f"-monitor unix:{guest.monitor},server=on hostfwd=tcp:127.0.0.1:{guest.port}-:22"
                )
                with patch.object(
                    subprocess, "run", return_value=subprocess.CompletedProcess([], 0, command)
                ):
                    assert finish.inspect(101, guest)
                    other = isolated if guest == finish.APPLIANCE else finish.APPLIANCE
                    reject(RuntimeError, lambda other=other: finish.inspect(101, other))
    print("PASS fresh measurements, preserved build, occupied port, different VM disk and monitor")


if __name__ == "__main__":
    checks()
