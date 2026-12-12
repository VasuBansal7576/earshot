"""Close a verified, idle trial QEMU. Development cleanup is limited to a fresh qualification directory."""

import argparse
import os
import socket
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from cold_boot import EXE, INFRA, PID, SSH, VM, stats
from dev_ports import RECHECK


@dataclass(frozen=True)
class Guest:
    vm: Path
    pid_file: Path
    monitor: Path
    port: str
    ssh: list
    read_stats: Callable


APPLIANCE = Guest(VM, PID, INFRA / "state/appliance-monitor.sock", "2233", SSH, stats)


def recheck():
    root = INFRA.parent
    if (
        root.parent.name != "out"
        or not root.name.startswith("recheck-")
        or os.environ.get("EARSHOT_RECHECK") != str(root)
        or not (root / "inputs.json").is_file()
    ):
        raise RuntimeError("Refusing to stop a regular development guest")
    from acceptance import SSH as key
    from acceptance import stats as read

    return Guest(
        INFRA / "vm/a64-secure/output",
        INFRA / "state/development.pid",
        INFRA / "state/development-monitor.sock",
        str(RECHECK.ssh),
        key,
        read,
    )


def inspect(pid, guest=APPLIANCE):
    status = subprocess.run(
        ["ps", "-ww", "-p", str(pid), "-o", "uid=,stat=,command="],
        capture_output=True,
        text=True,
        check=False,
    )
    if status.returncode != 0:
        return False
    fields = status.stdout.strip().split(maxsplit=2)
    if len(fields) >= 2 and fields[1].startswith("Z"):
        return False
    if len(fields) != 3:
        raise RuntimeError("Cannot verify the owner and disk of the trial VM")
    uid, _, command = fields
    if (
        int(uid) != os.getuid()
        or not command.startswith(str(EXE) + " ")
        or not all(
            s in command
            for s in [
                f"file={guest.vm}/disk-qemu,",
                f"unix:{guest.monitor},",
                f"127.0.0.1:{guest.port}-:22",
            ]
        )
    ):
        raise RuntimeError("PID is not the isolated Earshot trial appliance")
    return True


def wait_for_exit(pid, path, sock_path):
    # On macOS a quitting process can lose its arguments before it disappears
    # from ps. The full ownership check is mandatory before sending quit. From
    # this point we only observe liveness, never send a signal or another quit.
    for _ in range(100):
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "stat="], capture_output=True, text=True, check=False
        )
        state = result.stdout.strip()
        gone = result.returncode == 1 and not state and not result.stderr
        if (gone or state.startswith("Z")) and not sock_path.exists():
            if path.is_file() and path.resolve() == path and path.read_text().strip() == str(pid):
                path.unlink()
            print("Closed isolated Earshot VM", pid)
            return
        time.sleep(0.1)
    raise RuntimeError("QEMU monitor did not exit")


def stop(guest=APPLIANCE):
    path, sock_path = guest.pid_file, guest.monitor
    if not path.is_file() or path.resolve() != path:
        raise RuntimeError("Missing appliance PID file")
    pid = int(path.read_text())
    if pid <= 1:
        raise RuntimeError("Invalid appliance PID")
    if not inspect(pid, guest):
        if not sock_path.exists() and path.read_text().strip() == str(pid):
            path.unlink()
            print("Removed PID record after appliance exit", pid)
            return
        raise RuntimeError("Appliance PID is stale")
    if (
        not sock_path.is_socket()
        or sock_path.resolve() != sock_path
        or sock_path.stat().st_uid != os.getuid()
    ):
        raise RuntimeError("Unexpected appliance monitor")
    if guest.read_stats()["streaming"]:
        raise RuntimeError("Capture still active, leaving appliance running")
    if guest.ssh[2] != guest.port:
        raise RuntimeError("Wrong SSH endpoint")
    # The application has finished, including its asynchronous trace writer.
    # Flush the guest before asking the monitor to close the image.
    command = "cd /data/earshot && ./stop.sh && sync"
    subprocess.run([*guest.ssh, command], check=True, timeout=30)
    time.sleep(1)
    if not inspect(pid, guest):
        return
    with socket.socket(socket.AF_UNIX) as monitor:
        monitor.settimeout(5)
        monitor.connect(str(sock_path))
        if b"QEMU" not in monitor.recv(4096):
            raise RuntimeError("Wrong monitor greeting")
        monitor.sendall(b"quit\r\n")
        try:
            while monitor.recv(4096):
                pass
        except ConnectionResetError:
            pass
    wait_for_exit(pid, path, sock_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recheck-development", action="store_true")
    stop(recheck() if parser.parse_args().recheck_development else APPLIANCE)
