"""Keep the qualification development VM separate from the interactive one.

The appliance uses its own 2233/7100/7101 ports and is always exclusive.
Only host forwards change here. No change to guest listeners or identities.
"""

import http.client
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Ports:
    ssh: int
    audio: int

    @property
    def stats(self):
        return f"http://127.0.0.1:{self.audio + 1}/stats"

    def read_stats(self, timeout=2):
        # The staged socket is forwarded to the guest's regular controller.
        # Keep its local HTTP authority identical on either side of QEMU.
        # This trusted probe never changes browser requests or follows redirects.
        conn = http.client.HTTPConnection("127.0.0.1", self.audio + 1, timeout=timeout)
        try:
            conn.request("GET", "/stats", headers={"Host": "127.0.0.1:7001"})
            with conn.getresponse() as response:
                if response.status != 200:
                    raise RuntimeError(f"Controller on {self.stats} returned HTTP {response.status}")
                data = json.loads(response.read(8192))
                if not isinstance(data, dict) or data.get("t") != "stats" or data.get("streaming") not in (0, 1):
                    raise ValueError("Unexpected QNX controller reply")
                return data
        finally:
            conn.close()

    def forwards(self):
        return [(self.ssh, 22)] + [(self.audio + i, 7000 + i) for i in range(11)]

    def network(self):
        return "user,id=net0" + "".join(
            f",hostfwd=tcp:127.0.0.1:{src}-:{dst}" for src, dst in self.forwards()
        )


INTERACTIVE = Ports(2222, 7000)
RECHECK = Ports(12222, 17000)


def select(root):
    staged = root.name.startswith("recheck-") and root.parent.name == "out"
    declared = os.environ.get("EARSHOT_RECHECK")
    if declared is not None and (not staged or declared != str(root)):
        raise RuntimeError("Qualification commands must run from their own directory")
    if staged:
        if not (root / "inputs.json").is_file():
            raise RuntimeError("Missing staged qualification manifest")
        return RECHECK
    return INTERACTIVE


DEV = select(ROOT)


if __name__ == "__main__":
    if sys.argv[1:] == ["ready"]:
        try:
            DEV.read_stats()
        except (ConnectionRefusedError, ConnectionResetError, BrokenPipeError):
            # QEMU closes a forwarded connection if the service has yet to start.
            raise SystemExit(3)
        except (OSError, ValueError, http.client.HTTPException, RuntimeError) as exc:
            print(f"Cannot confirm existing service: {exc}", file=sys.stderr)
            raise SystemExit(2)
    else:
        print({"ssh": DEV.ssh, "stats": DEV.stats}[sys.argv[1]])
