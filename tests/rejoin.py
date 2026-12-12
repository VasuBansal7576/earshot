"""Check the exact browser replay code using tones and a published QNX recording."""

import hashlib
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
TONES = (80, 100, 120, 160, 220, 261.6256, 392, 440, 1000)
START = 68000
LEAD = 32000
END = 192000


def check(temp):
    x, rate = sf.read(
        ROOT / "site/listen/controller/out.wav", dtype="float32", always_2d=True, frames=320000
    )
    assert rate == 16000 and x.shape == (320000, 2)
    x.T.astype("<f4").tofile(temp / "phrase")
    subprocess.run(["node", "tests/rejoin.cjs", temp], cwd=ROOT, check=True, timeout=45)
    errors = []
    for i, hz in enumerate(TONES):
        y = np.fromfile(temp / f"{i}.f32", dtype="<f4")
        assert y.shape == (160000,) and np.isfinite(y).all()
        spectrum = np.abs(np.fft.rfft(y * np.hanning(len(y))))
        fundamental = int(np.argmax(spectrum)) / 10
        error = abs(fundamental / hz - 1)
        errors.append(error)
        print(
            f"{hz:>9.4f} Hz input. Largest component {fundamental:7.1f} Hz. Error {error * 100:.4f}%."
        )
    y = np.fromfile(temp / "render", dtype="<f4").reshape(2, -1).T
    assert np.array_equal(y[79:LEAD], x[START - LEAD + 79 : START])
    assert np.array_equal(y[END - 1 :], x[START + END - 1 : START + END + 3000])
    assert np.isfinite(y).all() and np.max(np.abs(y)) <= np.max(np.abs(x))
    print("QNX excerpt after replay", hashlib.sha256(y.astype("<f4").tobytes()).hexdigest())
    assert max(errors) < 0.01
    print("PASS nine tones, polarity, transient train and two-channel recording.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with tempfile.TemporaryDirectory(prefix="earshot-rejoin-") as name:
        check(Path(name))
