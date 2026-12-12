"""Keep compressed, closed log rotations in QNX shared memory until the PCM stream ends."""

import gzip
import hashlib
import json
import re
import secrets

MIB = 1 << 20
LIMIT = 128 * MIB
ROTATION = 24 * MIB
NAMES = ("trace.jsonl", "trace.jsonl.workers.jsonl")


def filename():
    return "/dev/shmem/earshot-" + secrets.token_hex(16)


def check_file(path):
    if not re.fullmatch(r"/dev/shmem/earshot-[a-f0-9]{32}", path):
        raise ValueError("Invalid private trace name")


def unpack(data, expected):
    if not ROTATION <= expected <= ROTATION + MIB or len(data) > expected + MIB:
        raise ValueError("Unexpected rotation size")
    raw = gzip.decompress(data)
    if len(raw) != expected:
        raise ValueError("Compressed trace has the wrong length")
    return raw


def persist(folder, name, raw):
    if name not in NAMES:
        raise ValueError(name)
    sha = hashlib.sha256(raw).hexdigest()
    target = folder / (name + "-" + sha[:12])
    if target.exists():
        if target.read_bytes() != raw:
            raise ValueError("Local rotation name collision")
    else:
        part = target.with_name("." + target.name + ".part")
        part.write_bytes(raw)
        part.replace(target)
    return sha


class Deferred:
    """Stage each new, closed rotation exactly once. Active logs always travel directly."""

    def __init__(self, guest, folder):
        self.guest = guest
        self.folder = folder
        self.items = []
        self.used = 0
        self.log = folder / "rotation-transfers.jsonl"

    def note(self, **event):
        with self.log.open("a") as f:
            f.write(json.dumps(event, allow_nan=False) + "\n")

    def stage(self, source, length):
        if source not in [n + ".previous" for n in NAMES]:
            raise ValueError("Only a closed rotation can be staged")
        if not ROTATION <= length <= ROTATION + MIB:
            raise ValueError("Unexpected rotation size")
        # Keep room for one worst-case, incompressible rotation. Fall back to the
        # original immediate transfer before reaching our fixed memory budget.
        if self.used + length + MIB > LIMIT:
            self.note(action="direct", reason="reserve", name=source)
            return False
        tmp = filename()
        check_file(tmp)
        self.note(action="attempt", file=tmp, name=source, expected=length)
        script = f"umask 077; set -C; on -p 5 gzip -1c {source} > {tmp} && stat -c %s {tmp}"
        raw = self.guest(script)
        size = int(raw.strip())
        if not 0 < size <= length + MIB:
            raise ValueError("Unexpected gzip size")
        item = {"file": tmp, "name": source.removesuffix(".previous"), "expected": length, "size": size}
        self.items.append(item)
        self.used += size
        self.note(action="staged", **item)
        return True

    def flush(self):
        while self.items:
            item = self.items[0]
            tmp = item["file"]
            check_file(tmp)
            data = self.guest("cat " + tmp)
            if len(data) != item["size"]:
                raise ValueError("Short shared memory transfer")
            raw = unpack(data, item["expected"])
            sha = persist(self.folder, item["name"], raw)
            self.note(action="saved", sha256=sha, **item)
            # The exact temporary object created by this run is released only
            # once the local file exists and the gzip CRC and length agree.
            self.guest("rm " + tmp)
            self.items.pop(0)
            self.used -= len(data)
