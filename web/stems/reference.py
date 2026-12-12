"""Run the original PyTorch network in the models environment. No guest connection."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "models"))
from agc import prepare_policy
from balanced import GROUPS
from common import StreamingStep, load_model


def main(folder):
    torch.set_num_threads(1)
    expected = json.loads((ROOT / "models/app_inputs.json").read_bytes())
    for name in ("big5/config.json", "big5/checkpoints/last.pt"):
        assert (
            hashlib.sha256((ROOT / "models/downloads" / name).read_bytes()).hexdigest()
            == expected[name]
        )
    x = np.fromfile(folder / "input.f32", dtype="<f4").reshape(48000, 2)
    samples, gain = prepare_policy(x, "slow", 0.00517173, mic_boost=1)
    step = StreamingStep(load_model("big5", "last")).eval()
    out = np.zeros((20, len(x)), dtype=np.float32)
    assert sorted(k for g in GROUPS for k in g) == list(range(20))
    padded = np.pad(samples, ((0, 96), (0, 0)))
    with torch.no_grad():
        for group in GROUPS:
            label = torch.zeros(1, 20)
            label[0, group] = 1
            state = step.initial()
            chunks = []
            for i in range(0, len(padded), 96):
                y, *state = step(torch.from_numpy(padded[i : i + 96].T.copy())[None], label, *state)
                chunks.append(y[0].numpy())
            out[group] = np.concatenate(chunks, axis=1)[:, 64 : 64 + len(x)] / gain
            print("PyTorch channels", group, flush=True)
    assert np.isfinite(out).all()
    with (folder / "pytorch.f32").open("xb") as f:
        f.write(out.astype("<f4", copy=False).tobytes())
    with (folder / "pytorch.json").open("x") as f:
        json.dump({"version": torch.__version__, "groups": GROUPS}, f)


if __name__ == "__main__":
    directory = Path(sys.argv[1]).resolve()
    assert directory.is_relative_to(ROOT / "core/out/stems")
    main(directory)
