"""One connection for a trial series. The guest owns and logs every signal."""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phone"))
from socket_client import ws_connect, ws_send_text, ws_recv_json

ACTIONS = {"kill": 1, "hang": 2, "cpu_storm": 3, "loud_attack": 4,
           "inject_siren": 5, "starve_ai": 6, "kill_small": 7}


def command(action, seconds):
    if action not in ACTIONS:
        raise ValueError("Unknown trial")
    if action == "hang":
        if not .1 <= seconds <= 5:
            raise ValueError("Pause outside 0.1–5 s")
        return f"hang_ai {round(seconds * 1_000_000)}"
    if seconds != 0:
        raise ValueError("Only hang supports a duration")
    return "kill_ai" if action == "kill" else action


def matches(row, action, serial, pid, hold_us):
    """A successful stop needs a successful resume of this very worker."""
    if row.get("action_serial", -1) != serial or row.get("action") != ACTIONS[action]:
        return False
    if row["action_pid"] != pid or row["action_rc"] != 0:
        return False
    if action == "hang":
        return (row["ai_pid"] == row["ai_ready_pid"] == pid and
                row["stopped_pid"] == 0 and row["resume_rc"] == 0 and
                row["resume_ns"] - row["action_ns"] >= hold_us * 1000)
    if action in ("kill", "kill_small"):
        key = "small" if action == "kill_small" else "ai"
        current = row[key + "_pid"]
        return current > 1 and current != pid and row[key + "_ready_pid"] == current
    return True


class FaultSession:
    def __init__(self, port):
        self.port = port
        self.sock = None

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock = None

    def request(self, action, seconds, before, timeout=7):
        value = command(action, seconds)
        key = "small" if action == "kill_small" else "ai"
        pid = before[key + "_pid"]
        if pid <= 1 or before[key + "_ready_pid"] != pid:
            raise ValueError("No ready worker")
        serial = before["action_serial"] + 1
        start = time.monotonic()
        result = dict(action=action, requested_s=seconds, blocks=before["blocks"], pid=pid,
                      serial=serial, after=0, rc=124)
        try:
            if self.sock is None:
                self.sock = ws_connect("127.0.0.1", self.port)
            ws_send_text(self.sock, json.dumps(dict(t="chaos", action=value)))
            deadline = start + seconds + timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Missing controller acknowledgement")
                data = ws_recv_json(self.sock, remaining)
                if data.get("t") != "stats" or data["action_serial"] < serial:
                    continue
                if data["action_serial"] != serial or data["action_pid"] != pid:
                    raise ValueError("Different trial or replaced worker")
                if data["action_rc"] or data["action"] != ACTIONS[action]:
                    raise ValueError("Guest rejected request")
                if matches(data, action, serial, pid, round(seconds * 1_000_000)):
                    result.update(rc=0, after=data[key + "_pid"], silent=data["silent_blocks"],
                                  guest_ns=data["action_ns"])
                    if action == "hang":
                        result["resume_ns"] = data["resume_ns"]
                    break
        except (OSError, ValueError, KeyError, AssertionError) as exc:
            # Never resend automatically. This trial remains unconfirmed.
            result["error"] = str(exc)
            self.close()
        result["duration_s"] = time.monotonic() - start
        return result
