"""Cross-check raw features, full ONNX speaker representations and empty inputs."""

import io
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch
from scipy.signal import resample_poly
from torchaudio.compliance.kaldi import fbank

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "models"))
from voice import DEST, normalized, session


def test():
    torch.set_num_threads(1)
    model = session("speaker.onnx")
    program = ROOT / "direction/out/talker/probe"
    rng = np.random.default_rng(4081)
    empty = [np.zeros(n, "f") for n in (0, 399, 64001, 64000)]
    sources = []
    for filename in ("a", "b", "mix", "exchange"):
        import soundfile as sf

        signal, sr = sf.read(DEST / f"demo/{filename}.wav", dtype="float32")
        assert sr == 16000
        sources.append((filename, signal))
    for n in (24000, 48000, 64000, 80000, 96000, 192000):
        sources.append((str(n), rng.normal(0, 0.005, n).astype("f")))
    inputs = b"".join(
        struct.pack("<I", len(x)) + x.astype("<f4").tobytes() for x in empty + [x for _, x in sources]
    )
    output = subprocess.run(
        [program, DEST / "speaker.onnx"], input=inputs, capture_output=True, check=True, timeout=90
    )
    raw = io.BytesIO(output.stdout)
    assert raw.read(4 * len(empty)) == bytes(4 * len(empty))
    for name, x in sources:
        y = resample_poly(resample_poly(normalized(x), 1, 2), 2, 1)
        reference = fbank(
            torch.from_numpy(y[None] * 32768),
            sample_frequency=16000,
            num_mel_bins=80,
            dither=0,
            window_type="hamming",
            use_energy=False,
        )
        reference -= reference.mean(0, keepdim=True)
        features = reference.numpy()
        assert struct.unpack("<I", raw.read(4))[0] == len(features)
        c = np.frombuffer(raw.read(features.size * 4), "<f4")
        result = np.frombuffer(raw.read(256 * 4), "<f4")
        estimate = model.run(None, {"input_features": features[None]})[0][0]
        estimate /= np.linalg.norm(estimate)
        similarity = float(result @ estimate)
        difference = c.reshape(features.shape) - features
        rms = float(np.sqrt((difference**2).mean()))
        print(
            name,
            len(x),
            rms,
            float(abs(difference).max()),
            similarity,
            float(abs(result - estimate).max()),
            flush=True,
        )
        assert similarity > 0.99999 and rms < 0.001 and abs(result - estimate).max() < 0.0001
    assert not raw.read(1)


if __name__ == "__main__":
    test()
