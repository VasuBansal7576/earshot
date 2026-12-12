"""Validate timing log retention with no guest, SDK or external commands."""

import gzip
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qnx"))
import deferred_trace as stage


def reject(error, fn, *args):
    try:
        fn(*args)
    except error:
        return
    raise AssertionError("Invalid rotation accepted")


with TemporaryDirectory() as folder, patch.object(stage, "ROTATION", 1024):
    d = Path(folder)
    source = bytes(range(256)) * 4
    frame = gzip.compress(source)
    removed = []
    temporary = {}

    def guest(cmd):
        op, *rest = cmd.split()
        path = rest[-1]
        stage.check_file(path)
        if op == "umask":
            assert "set -C" in cmd and "gzip -1c trace.jsonl.previous >" in cmd
            assert path not in temporary
            temporary[path] = frame
            return str(len(frame)).encode()
        if op == "cat":
            return temporary[path]
        if op == "rm":
            assert next(d.glob("trace.jsonl-*")).read_bytes() == source
            removed.append(path)
            del temporary[path]
            return b""
        raise AssertionError(op)

    w = stage.Deferred(guest, d)
    reject(ValueError, w.stage, "trace.jsonl", len(source))
    reject(ValueError, w.stage, "trace.jsonl.previous", 2)
    reject(ValueError, stage.check_file, "/dev/shmem/earshot-../else")
    assert w.stage("trace.jsonl.previous", len(source))
    assert w.stage("trace.jsonl.previous", len(source))
    assert len(temporary) == 2 and not removed and w.used == len(frame) * 2
    key = next(iter(temporary))
    temporary[key] = frame[:-2]
    reject(ValueError, w.flush)
    temporary[key] = frame[:-1] + bytes([frame[-1] ^ 1])
    reject(gzip.BadGzipFile, w.flush)
    assert len(temporary) == 2 and not list(d.glob("trace.jsonl-*"))
    temporary[key] = frame
    w.flush()
    assert len(removed) == 2 and not temporary and not w.used
    assert len(list(d.glob("trace.jsonl-*"))) == 1
    assert sum(json.loads(row)["action"] == "saved" for row in w.log.read_text().splitlines()) == 2
    with patch.object(stage, "LIMIT", 1024):
        assert not w.stage("trace.jsonl.previous", len(source))
    assert not temporary
    target = next(d.glob("trace.jsonl-*"))
    target.write_bytes(b"damaged")
    reject(ValueError, stage.persist, d, "trace.jsonl", source)
    assert target.read_bytes() == b"damaged"

print(
    "Closed rotations, memory limit, short reads, CRC, corrupt destination and exact cleanup checked."
)

# Late output assignment follows the corresponding host return even across a hold.
import archive_compare as comparison

m = comparison.N
fixture = {
    "order": list(comparison.ORDER),
    "starts_ns": [2_000_000_000 + i * comparison.WINDOW for i in range(18)],
    "elapsed_ns": [10**8] * 18,
    "guest_delta_ns": [0] + [6_000_000] * (m - 1),
    "receive_ns": [i * 6_000_000 for i in range(m)],
    "held": [0] * m,
}
assert not comparison.measure(fixture)["defer_for_next_test"]
fixture["held"].insert(1501, 1)
fixture["guest_delta_ns"].insert(1501, 15_000_000)
report = comparison.measure(fixture)
assert report["defer_for_next_test"] and report["summary"]["B"]["guest"]["over_12ms"] == 1
fixture["receive_ns"][2200:] = [t + 9_000_000 for t in fixture["receive_ns"][2200:]]
report = comparison.measure(fixture)
assert not report["defer_for_next_test"] and report["summary"]["C"]["host"]["over_12ms"] == 1
fixture["held"][1501] = 0
reject(AssertionError, comparison.measure, fixture)
print("Verified balanced windows and conservative deferred transfer decision.")
