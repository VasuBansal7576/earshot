"""Check a licensed Mac and optionally create only its missing QEMU foundation.

Never install SDK packages, accept terms, request passwords, replace keys, boot or
rewrite a disk. The first host key comes directly from the locally built image.
"""

import argparse
import hashlib
import os
import platform
import shutil
import stat
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE / "vendor/qnx-hvf"
REV = "afdd0109847ec7af018ff1d711a466ab19f16110"
URL = "https://github.com/zzunkie/qnx-hvf.git"
EMU = HERE / "qnx-hvf-runtime/install/bin/qemu-system-aarch64"
EMU_SHA = "31ffeb9f555d8ceee48643148ab4ea28f5b1a2a22ee2ecd87597284bfb4644c8"
IMAGE = HERE / "vm/a64"
IDENTITY = HERE / "state/ssh"
HOST_KEY = "local/misc_files/ssh_host_ed25519_key.pub"
ALIAS = "[127.0.0.1]:2222"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, output=False, **kwargs):
    result = subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        check=True,
        text=True,
        stdout=subprocess.PIPE if output else None,
        **kwargs,
    )
    return result.stdout.strip() if output else None


def prerequisites():
    problems = []
    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        problems.append("This QNX/HVF guest requires a native Apple Silicon terminal.")
    if (
        any(c.isspace() for c in str(HERE))
        or len(os.fsencode(HERE / "state/development-monitor.sock")) >= 104
    ):
        problems.append("Use a short checkout path without spaces.")
    tools = [
        "git",
        "docker",
        "colima",
        "uv",
        "node",
        "npm",
        "clang",
        "make",
        "ffmpeg",
        "ssh",
        "ssh-keygen",
        "scp",
        "curl",
        "shasum",
        "caffeinate",
    ]
    absent = [tool for tool in tools if not shutil.which(tool)]
    if absent:
        problems.append("Missing host tools: " + ", ".join(absent))
    libraries = [
        name
        for name in ("glib", "pixman", "libslirp")
        if not (Path("/opt/homebrew/opt") / name).is_dir()
    ]
    if libraries:
        problems.append("Missing Homebrew libraries: " + ", ".join(libraries))
    if not (Path.home() / "qnx800/qnxsdp-env.sh").is_file() or not (HERE / "state/license").is_dir():
        problems.append(
            "Prepare your authorized QNX 8 SDK and private license directory as in BUILD.md."
        )
    return problems


def client_keys(folder, create):
    public, private = folder / "guest.pub", folder / "guest"
    if create and not any(os.path.lexists(p) for p in (public, private)):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "Earshot local QEMU", "-f", private)
    for p in (public, private):
        need(p.is_file() and not p.is_symlink(), "Dedicated SSH key pair absent or incomplete.")
    need(
        private.stat().st_uid == os.getuid() and not stat.S_IMODE(private.stat().st_mode) & 0o077,
        "Expected a private, user-owned SSH identity.",
    )
    actual = run("ssh-keygen", "-y", "-P", "", "-f", private, output=True).split()[:2]
    need(
        actual == public.read_text().split()[:2] and actual[0] == "ssh-ed25519",
        "SSH private and public files refer to different identities.",
    )
    return public


def pin_local(image, folder, create):
    source = image / HOST_KEY
    need(source.is_file() and not source.is_symlink(), "Missing local image host key.")
    key = source.read_text().split()[:2]
    need(len(key) == 2 and key[0] == "ssh-ed25519", "Unexpected image host key.")
    run("ssh-keygen", "-lf", source, output=True)
    pin = folder / "known_hosts"
    if create and not os.path.lexists(pin):
        with pin.open("x") as out:
            out.write(" ".join([ALIAS, *key]) + "\n")
    need(
        pin.is_file() and not pin.is_symlink() and pin.read_text().split() == [ALIAS, *key],
        "Local guest host key is missing or differs. Check the image and dedicated known_hosts. No key was replaced.",
    )


def emulator(create):
    if create and not os.path.lexists(REPO):
        REPO.parent.mkdir(parents=True, exist_ok=True)
        run("git", "clone", "--no-checkout", "--depth=1", URL, REPO)
        run("git", "-C", REPO, "fetch", "--depth=1", "origin", REV)
        run("git", "-C", REPO, "checkout", "--detach", REV)
    need(
        (REPO / ".git").is_dir()
        and run("git", "-C", REPO, "rev-parse", "HEAD", output=True) == REV
        and not run("git", "-C", REPO, "status", "--porcelain", "--untracked-files=no", output=True),
        "Expected the pinned, unmodified qnx-hvf checkout in infra/vendor.",
    )
    if create and not os.path.lexists(EMU):
        need(
            not (HERE / "qnx-hvf-runtime/install").exists(),
            "Existing incomplete QEMU installation. Preserved.",
        )
        run(REPO / "bin/qnx-hvf", "qemu", "--download")
    need(
        EMU.is_file()
        and os.access(EMU, os.X_OK)
        and hashlib.sha256(EMU.read_bytes()).hexdigest() == EMU_SHA,
        "Expected the original qemu-11.1.3-hvf macOS arm64 executable.",
    )


def prepare(create):
    problems = prerequisites()
    need(not problems, "\n".join(problems))
    os.environ.update(
        DOCKER_CONTEXT="colima-earshot",
        QNX_HVF_HOME=str(HERE / "qnx-hvf-runtime"),
        QNX_SDP=str(Path.home() / "qnx800"),
        QNX_LICENSE=str(HERE / "state/license"),
        QNX_HVF_IMAGE="earshot-qnx-host:22.04",
    )
    emulator(create)
    first = create and not os.path.lexists(IMAGE)
    if first:
        need(
            not any(os.path.lexists(HERE / "vm" / f) for f in ("a64-secure", "a64-appliance"))
            and not os.path.lexists(IDENTITY / "known_hosts"),
            "A derived VM or pin exists without its base. Restore the original base instead of replacing its keys.",
        )
    pub = client_keys(IDENTITY, first)
    if first:
        os.environ["QNX_HVF_SSH_KEY"] = str(pub)
        run("docker", "image", "inspect", os.environ["QNX_HVF_IMAGE"], output=True)
        run(REPO / "bin/qnx-hvf", "image", IMAGE)
    need((IMAGE / "local/options").is_file(), "Local QNX base image is missing or incomplete.")
    pin_local(IMAGE, IDENTITY, create)
    for profile in ("a64-secure", "a64-appliance"):
        derived = HERE / "vm" / profile
        if (derived / ".earshot-ready").is_file():
            pin_local(derived, IDENTITY, False)
            need(
                (derived / "local/ssh_ident.pub").read_text().split()[:2]
                == pub.read_text().split()[:2],
                "The local SSH public key differs from the one used in " + profile,
            )
    print("Verified host tools, SDK paths, pinned QEMU, local SSH pair and QNX image host key.")
    print("No guest contacted. Building the application also needs the licensed compiler container.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--prepare",
        action="store_true",
        help="create only missing emulator, key pair, base image and local pin",
    )
    a = p.parse_args()
    try:
        prepare(a.prepare)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(exc, file=sys.stderr)
        print(
            "See BUILD.md for setup. Use make audit to verify the public results without QNX.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
