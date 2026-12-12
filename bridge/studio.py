"""Offline QNX studio. Float input and output use anonymous pipes and no guest files."""

import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "qnx"))
from dev_ports import DEV

KEY = ROOT / "infra/state/ssh"
SSH = [
    "ssh",
    "-T",
    "-p",
    str(DEV.ssh),
    "-o",
    "HostKeyAlias=[127.0.0.1]:2222",
    "-i",
    str(KEY / "guest"),
    "-o",
    "BatchMode=yes",
    "-o",
    "StrictHostKeyChecking=yes",
    "-o",
    f"UserKnownHostsFile={KEY}/known_hosts",
    "root@127.0.0.1",
    "cd /data/earshot && LD_LIBRARY_PATH=/data/earshot/lib ./earshot-studio",
]


def estimate(audio, live=False):
    n = len(audio)
    if n % 96 or not 96 <= n <= 192000 or audio.shape != (n, 2):
        raise ValueError("Expected complete stereo blocks")
    cmd = SSH[:-1] + [SSH[-1] + (" --live-model" if live else "")]
    result = subprocess.run(
        cmd,
        input=np.pad(audio, ((0, 96), (0, 0))).astype("<f4").tobytes(),
        capture_output=True,
        timeout=120,
        check=True,
    )
    raw = np.frombuffer(result.stdout, dtype="<f4")
    stems = raw.reshape(n // 96 + 1, 20, 96).transpose(1, 0, 2).reshape(20, -1)[:, 64 : n + 64]
    if not np.all(np.isfinite(stems)):
        raise ValueError("Nonfinite stem")
    return stems.copy()


def render():
    sys.path.insert(0, str(ROOT / "web"))
    from studio_pack import RECORD, pack

    # Keep the published clips and their QNX capture record intact.
    base = ROOT / "bridge/out"
    base.mkdir(exist_ok=True, parents=True)
    out = Path(tempfile.mkdtemp(prefix="studio-", dir=base))
    print("Rendering into", out, flush=True)
    before = json.loads(RECORD.read_text())
    scores = {}
    for idx in range(30):
        (d,) = sorted((ROOT / "world/out/eval").glob(f"scene_{idx:04}_*"))
        label = d.name[11:]
        name = label if idx < 6 else label + f"_{idx:02}"
        x, sr = sf.read(d / "mix_binaural.wav", dtype="float32")
        assert sr == 16000 and len(x) == 96000
        t = time.monotonic()
        s = estimate(x)
        matrix = np.vstack([x.T, s])
        data = matrix.astype("<f4").tobytes()
        # Signed 16-bit, channel-major. One shared scale preserves relative levels.
        scale = float(max(0.01, abs(matrix).max()) / 32760)
        encoded = np.rint(matrix / scale).astype("<i2").tobytes()
        (out / (name + ".pcm")).write_bytes(encoded)
        scores[name] = {
            "input": d.name,
            "scale": scale,
            "frames": len(x),
            "seconds_to_render": time.monotonic() - t,
            "sha256": hashlib.sha256(encoded).hexdigest(),
            "float_sha256": hashlib.sha256(data).hexdigest(),
            "peak_by_channel": [float(v) for v in np.max(abs(s), axis=1)],
        }
        print(name, len(x), scores[name]["seconds_to_render"], flush=True)
    (out / "studio.json").write_text(json.dumps(scores, indent=2, allow_nan=False) + "\n")
    pack(out, scores, out)
    different = [
        name
        for name, row in scores.items()
        if row["sha256"] != before[name]["sha256"] or row["scale"] != before[name]["scale"]
    ]
    print("PCM differences from the earlier guest", different, flush=True)
    if different:
        raise SystemExit("New results were kept separately. Review the differences above.")


if __name__ == "__main__":
    render()
