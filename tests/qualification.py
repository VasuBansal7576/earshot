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
import dev_ports
import qualify as q
import stop_appliance as finish


def reject(kind, action):
    try:
        action()
    except kind:
        return
    raise AssertionError(f"{action} did not raise {kind}")


def teardown(folder):
    base = Path(folder).resolve()
    pid_file, monitor = base / "trial.pid", base / "trial.sock"
    pid_file.write_text("101")
    # Darwin ps can report a live process without its arguments during exit.
    closing = subprocess.CompletedProcess([], 0, "U+\n", "")
    gone = subprocess.CompletedProcess([], 1, "", "")
    replacement = subprocess.CompletedProcess([], 0, "S", "")
    zombie = subprocess.CompletedProcess([], 0, "Z", "")

    def wait():
        finish.wait_for_exit(101, pid_file, monitor)

    with patch.object(finish.time, "sleep"):
        with patch.object(subprocess, "run", side_effect=[closing, closing, gone]) as seen:
            wait()
            assert seen.call_count == 3 and not pid_file.exists()
            assert all(c.args[0][-1] == "stat=" for c in seen.call_args_list)
        pid_file.write_text("102")
        with patch.object(subprocess, "run", return_value=zombie):
            wait()
            assert pid_file.read_text() == "102"
        pid_file.write_text("101")
        with patch.object(subprocess, "run", return_value=replacement):
            reject(RuntimeError, wait)
        monitor.touch()
        with patch.object(subprocess, "run", return_value=gone):
            reject(RuntimeError, wait)
        assert pid_file.read_text() == "101" and monitor.exists()


def checks():
    with tempfile.TemporaryDirectory() as folder:
        teardown(folder)
        base = Path(folder).resolve() / "out/recheck-fixture"
        q.stage(base)
        reject(FileExistsError, lambda: q.stage(base))
        assert dev_ports.select(base) == dev_ports.RECHECK
        assert not set(q.PORTS).intersection(host for host, _ in dev_ports.INTERACTIVE.forwards())
        with patch.dict(os.environ, EARSHOT_RECHECK=str(base)):
            reject(RuntimeError, lambda: dev_ports.select(ROOT))
            assert dev_ports.RECHECK.network().endswith("127.0.0.1:17010-:7010")
            script = (
                "import acceptance as a, dev_ports as d, stop_appliance as f; "
                "assert a.SSH[2] == f.recheck().port == '12222'; "
                "assert d.DEV.stats=='http://127.0.0.1:17001/stats'; "
                "assert f.APPLIANCE.port=='2233'; "
                "assert 'HostKeyAlias=[127.0.0.1]:2222' in a.SSH"
            )
            subprocess.run([sys.executable, "-c", script], cwd=base / "qnx", check=True)
            lines = subprocess.check_output(["make", "-n", "-C", "qnx", "deploy"], cwd=base, text=True)
            assert "ssh -p 12222" in lines and "scp -O -P 12222" in lines
            assert "ssh -p 2222 " not in lines and "scp -O -P 2222 " not in lines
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
        trial = subprocess.run(
            [sys.executable, "tests/gate.py", "--trial", "local"],
            cwd=base,
            stdout=subprocess.DEVNULL,
            check=False,
        )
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
            assert isolated.port == "12222" and isolated.vm.is_relative_to(base)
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
    print("PASS separate staged routes, exclusive ports, preserved build, different disk and monitor")


if __name__ == "__main__":
    checks()
