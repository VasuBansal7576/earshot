"""Stage an independent measurement under out/. Never populate it from the published scores."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

import pinned_downloads
from dev_ports import RECHECK

ROOT = Path(__file__).resolve().parents[1]
FIELD = Path("docs/evidence/field")

# No recursive source-tree copies. The guest credentials, SDK and user audio
# are deliberately excluded, including on a machine with a working checkout.
INPUTS = [
    "Makefile",
    "LICENSE",
    "bridge/*.py",
    "bridge/requirements.txt",
    "core/Makefile",
    "core/*.c",
    "core/*.h",
    "core/tests/*.c",
    "core/tests/*.py",
    "core/validation/safety90/*.json",
    "direction/*.py",
    "direction/*.c",
    "direction/*.h",
    "direction/*.inc",
    "direction/*.sh",
    "direction/model.json",
    "direction/conversation/__init__.py",
    "direction/conversation/guest_pair.py",
    "direction/conversation/main.c",
    "direction/conversation/build.sh",
    "direction/talker/*.py",
    "direction/talker/*.c",
    "direction/talker/*.h",
    "direction/talker/build.sh",
    "hearing/*.py",
    "hearing/requirements*.txt",
    "hearing/profiles.json",
    "hearing/nalr_gains.json",
    "hearing/nalr_fir.npz",
    "infra/env.sh",
    "infra/foundation.py",
    "infra/start_colima.sh",
    "models/*.py",
    "models/requirements*.txt",
    "models/*.h",
    "models/PROVENANCE.md",
    "models/app_inputs.json",
    "models/qnx_ort/*.py",
    "models/qnx_ort/*.c",
    "models/qnx_ort/*.h",
    "models/qnx_ort/build_qnx.sh",
    "models/qnx_ort/PACKAGES.md",
    "models/qnx_ort/LICENSE-ORT",
    "phone/index.html",
    "phone/rank.py",
    "phone/socket_client.py",
    "qnx/Makefile",
    "qnx/Makefile.guest",
    "qnx/*.py",
    "qnx/*.sh",
    "qnx/include/*.h",
    "qnx/src/*.c",
    "qnx/src/*.h",
    "qnx/secure/earshot.policy",
    "qnx/secure/*.sh",
    "qnx/workers.plms",
    "site/listen/kitchen.wav",
    "site/listen/pcm-worklet.js",
    "tests/*.py",
    "tests/*.h",
    "tests/*.c",
    "tests/playout.cjs",
    "tests/reserve.cjs",
    "tests/return_clock.cjs",
    "world/*.py",
    "world/requirements.txt",
    "world/source_manifest.json",
    "docs/evidence/field/alarm_plan.json",
]
TOOLS = ("git", "docker", "uv", "node", "clang", "ffmpeg", "ssh", "scp", "caffeinate")
LINKS = ("state/license", "state/ssh/known_hosts", "state/ssh/guest", "vm/a64/local", "qnx-hvf-runtime")
PORTS = (*(port for port, _ in RECHECK.forwards()), 2233, 7100, 7101)


def stage(dest):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    copied = {}
    for glob in INPUTS:
        files = sorted(ROOT.glob(glob))
        if not files:
            raise FileNotFoundError(glob)
        for f in files:
            if f.resolve() != f or not f.is_file():
                raise ValueError(f"Unexpected build input {f}")
            path = f.relative_to(ROOT)
            out = dest / path
            out.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(f, out)
            copied[str(path)] = hashlib.sha256(out.read_bytes()).hexdigest()
    if list((dest / FIELD).iterdir()) != [dest / FIELD / "alarm_plan.json"]:
        raise RuntimeError("Published results found in the new test")
    (dest / FIELD / "primary.txt").write_text("local\n")
    (dest / "inputs.json").write_text(json.dumps(copied, indent=2, sort_keys=True) + "\n")
    print("Staged", len(copied), "inputs and zero measurements in", dest, flush=True)


def idle():
    for port in PORTS:
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError as exc:
                raise RuntimeError(f"Port {port} in use. No existing guest will be stopped.") from exc


def provision(dest, cached=False):
    for tool in TOOLS:
        if not shutil.which(tool):
            raise FileNotFoundError(tool)
    if (
        any(x.isspace() for x in str(dest))
        or len(os.fsencode(dest / "infra/state/development-monitor.sock")) >= 104
    ):
        raise ValueError("Use a short checkout path without spaces for QEMU and qcc")
    for name in (
        *LINKS,
        "state/ssh/guest.pub",
        "vm/a64/local/misc_files",
        "vm/a64/local/options",
        "qnx-hvf-runtime/install/bin/qemu-system-aarch64",
    ):
        if not (ROOT / "infra" / name).exists():
            raise FileNotFoundError("Finish the licensed setup in BUILD.md. Missing " + name)
    if not (Path.home() / "qnx800/qnxsdp-env.sh").is_file():
        raise FileNotFoundError("Set up the licensed QNX 8.0 SDK first")
    idle()
    stage(dest)
    pinned_downloads.seed(ROOT, dest, cached)
    for name in LINKS:
        link = dest / "infra" / name
        link.parent.mkdir(exist_ok=True, parents=True)
        link.symlink_to(ROOT / "infra" / name)
    # mkqnximage reads this public key inside the container.
    shutil.copy2(ROOT / "infra/state/ssh/guest.pub", dest / "infra/state/ssh/guest.pub")
    # Start from the original directory so its home-relative mounts include
    # the licence, the new workspace and the existing Docker context.
    subprocess.run(
        [
            "bash",
            "-ec",
            "source infra/env.sh; docker info >/dev/null 2>&1 || bash infra/start_colima.sh",
        ],
        cwd=ROOT,
        check=True,
    )
    idle()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", action="store_true", help="reserve the loopback ports and run all 18 tests"
    )
    parser.add_argument(
        "--cached-inputs",
        action="store_true",
        help="copy SHA-256 verified public downloads from this checkout",
    )
    opts = parser.parse_args()
    if not opts.run:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp).resolve() / "local"
            stage(dest)
            pinned_downloads.seed(ROOT, dest, opts.cached_inputs)
            subprocess.run(["bash", "-n", "qnx/qualification.sh"], cwd=dest, check=True)
            print("Offline staging check only. Use make qualify on a provisioned idle host.")
        return
    dest = ROOT / "out" / dt.datetime.now(dt.timezone.utc).strftime("recheck-%Y%m%dT%H%M%SZ")
    if dest.resolve() != dest:
        raise RuntimeError("Expected a private local output directory")
    provision(dest, opts.cached_inputs)
    env = {**os.environ, "EARSHOT_TRIAL": "local", "EARSHOT_RECHECK": str(dest)}
    for name in ("PYTHONOPTIMIZE", "PYTHONPATH", "PYTHONHOME", "MAKEFLAGS", "MFLAGS", "MAKELEVEL"):
        env.pop(name, None)
    print("New evidence will stay under", dest / FIELD, flush=True)
    run = subprocess.run(
        ["caffeinate", "-i", "bash", "qnx/qualification.sh"], cwd=dest, env=env, check=False
    )
    raise SystemExit(run.returncode)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        raise SystemExit(str(error)) from error
