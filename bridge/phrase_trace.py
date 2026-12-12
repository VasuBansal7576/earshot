"""Recover the output decisions for one explicit replay of a built-in scene.

The browser can only end its own active stream. Read the two fixed guest log
tails after PCM stops. No client data reaches a command, port or path. Retain
only rounded block peaks in a bounded ring, never samples.
"""

import asyncio
import json
import math
import re
import struct
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ROOT / "infra/state/ssh"
CAPACITY = 16000 * 8 // 96
LAG = 192
TAIL = 1900
LIMIT = 2 * 1024 * 1024

# The previous rotation can contain older prefixes, including a former app
# run whose counters overlap. Walk backwards, stopping at the current take.
READ = """
set -e
test "$(uname -sm)" = 'QNX QEMU_virt'
cd /data/earshot
test -f trace.jsonl && test ! -L trace.jsonl
if test -s trace.jsonl.previous; then
    test ! -L trace.jsonl.previous
    tail -n 1900 trace.jsonl.previous
fi
tail -n 1900 trace.jsonl
"""


def available():
    return all(p.is_file() and not p.is_symlink() for p in (KEYS / "guest", KEYS / "known_hosts"))


def command(arm):
    if type(arm) is not bool:
        raise ValueError("Unknown guest")
    return [
        "ssh",
        "-n",
        "-T",
        "-F",
        "/dev/null",
        "-p",
        "2233" if arm else "2222",
        "-i",
        str(KEYS / "guest"),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "HostKeyAlias=[127.0.0.1]:2222",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "UserKnownHostsFile=" + str(KEYS / "known_hosts"),
        "-o",
        "ConnectTimeout=3",
        "root@127.0.0.1",
        READ,
    ]


async def tail(arm):
    proc = await asyncio.create_subprocess_exec(
        *command(arm), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
    )
    try:
        data = bytearray()
        while chunk := await proc.stdout.read(16384):
            if len(data) + len(chunk) > LIMIT:
                raise ValueError("Log tail too large")
            data.extend(chunk)
        if await proc.wait() or not data.endswith(b"\n"):
            raise ValueError("Incomplete guest log")
        return data.splitlines()
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.communicate()


def check(condition):
    if not condition:
        raise ValueError("Incomplete or mismatched QNX replay")


def number(record, name):
    n = record[name]
    check(type(n) is int and 0 <= n < (1 << 63))
    return n


def last_action(before, after, first, last):
    """Latest successful main-worker command visible in both the log interval and stats."""
    if number(after, "action_serial") <= number(before, "action_serial"):
        return
    kind = number(after, "action")
    at = number(after, "action_ns")
    if kind not in (1, 2) or after["action_rc"] != 0 or not first <= at <= last:
        return
    pid = number(after, "action_pid")
    if pid <= 1:
        return
    result = {"kind": "kill" if kind == 1 else "pause", "ns": at - first}
    if kind == 2 and after["resume_rc"] == 0 and at < number(after, "resume_ns") <= last:
        result["resume_ns"] = after["resume_ns"] - first
    return result


def replacement(before, after, newest, event):
    """Attribute a single successful replacement. Keep process IDs out of the saved take."""
    if not event or event["kind"] != "kill":
        return None
    fields = ("action_serial", "action_pid", "action_ns", "ai_pid", "ai_ready_pid", "restarts")
    if any(number(after, key) != number(newest, key) for key in fields):
        return None
    old, new = number(before, "ai_pid"), number(after, "ai_pid")
    if (
        old <= 1 or old != number(before, "ai_ready_pid") or old != after["action_pid"]
        or new <= 1 or new == old or new != after["ai_ready_pid"]
        or after["action_serial"] != number(before, "action_serial") + 1
        or after["restarts"] != number(before, "restarts") + 1
    ):
        return None
    return {"serial": after["action_serial"], "old": old, "new": new}


def notices():
    terms = (ROOT / "world/ASSETS.md").read_text()
    begin = terms.index("## 1. Speech")
    end = terms.index("## 5. Removed")
    return (ROOT / "LICENSE").read_text() + "\n\n" + terms[begin:end].strip()


class Take:
    def __init__(self, before, source, arm):
        self.before = before
        self.source = source
        self.arm = arm
        self.peaks = deque(maxlen=CAPACITY + LAG)
        self.seen = 0
        self.end = None
        self.replacement = None

    def append(self, seq, peak):
        check(seq == self.seen)
        self.peaks.append(float(peak))
        self.seen += 1

    def stop(self, msg):
        check(self.end is None and re.fullmatch(r"inspect [1-9][0-9]{0,8}", msg))
        end = int(msg[8:])
        check(80 <= end <= self.seen <= end + LAG)
        self.end = end

    def parse(self, after, lines):
        check(self.end is not None and len(lines) <= 2 * TAIL)
        begin = max(self.end - CAPACITY, 0)
        delta = lambda field: number(after, field) - number(self.before, field)
        check(not self.before["streaming"] and not after["streaming"])
        check(delta("source_sessions") == 1 and delta("tx_drops") == 0 and delta("trace_lost") == 0)
        check(self.seen <= delta("source_blocks") <= self.seen + 16)
        check(self.seen <= delta("blocks") <= delta("source_blocks") + delta("host_repeats"))
        check(
            self.before["engine"] == after["engine"] == ("neon-speech" if self.arm else "onnxruntime")
        )
        expected = number(after, "blocks")
        peaks = list(self.peaks)
        rows = []
        current = None
        seq = None
        for raw in reversed(lines):
            item = json.loads(raw)
            check(number(item, "id") == expected > self.before["blocks"])
            expected -= 1
            session = number(item, "session")
            check(session and current in (None, session))
            current = session
            pos = number(item, "seq")
            if seq is None:
                check(self.seen - 1 <= pos < delta("source_blocks"))
                seq = pos
            check(pos == seq)
            held = number(item, "host_repeat")
            check(held <= 1)
            if not held:
                seq -= 1
            if pos >= self.end:
                continue
            lane = number(item, "ladder")
            note = number(item, "safety")
            ns = number(item, "finish_ns")
            check(lane <= 2 and note <= 6 and ns > 0 and (not rows or ns < rows[-1][1]))
            peak = item["peak"]
            check(type(peak) in (int, float) and math.isfinite(peak) and 0 <= peak <= 0.501188)
            peak = struct.unpack("<f", struct.pack("<f", peak))[0]
            if not held:
                check(peak == peaks[pos - self.seen])
            rows.append([pos - begin, ns, lane, note, peak])
            if not held and pos == begin:
                break
        check(seq == begin - 1 and rows and rows[-1][0] == 0 and rows[0][0] == self.end - begin - 1)
        if not begin:
            check(expected == self.before["blocks"])
        rows.reverse()
        first, last = rows[0][1], rows[-1][1]
        for row in rows:
            row[1] -= first
        return {
            "schema": 1,
            "scene": self.source,
            "engine": after["engine"],
            "first": begin,
            "blocks": self.end - begin,
            "ticks": rows,
            "event": last_action(self.before, after, first, last),
            "notices": notices(),
        }

    async def collect(self, get_state):
        for _ in range(20):
            await asyncio.sleep(0.05)
            after = await get_state()
            if not after["streaming"]:
                break
        check(not after["streaming"])
        # Output logging drains every 50 ms. Require the same terminal tick
        # after the read and fail closed if a new connection raced this one.
        await asyncio.sleep(0.125)
        lines = await tail(self.arm)
        newest = await get_state()
        check(not newest["streaming"])
        for field in ("source_sessions", "blocks", "source_blocks", "trace_lost"):
            check(number(after, field) == number(newest, field))
        result = self.parse(after, lines)
        self.replacement = replacement(self.before, after, newest, result["event"])
        return result
