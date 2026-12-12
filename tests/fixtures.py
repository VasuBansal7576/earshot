"""Private, deterministic audio fixtures for muted browser tests. No device access."""
from pathlib import Path
import sys
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
from loop_delay import RATE, probe

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
x,sr = sf.read(ROOT / "site/listen/kitchen.wav")
sf.write(out / "fake-mic.wav", x, sr, subtype="PCM_16")
m = np.zeros(12 * RATE)
for n in range(1,12,2):
    m[n*RATE:n*RATE+288] = probe()
sf.write(out / "control.wav", m, RATE, subtype="PCM_16")
for name, shift in [("speaker",512), ("earbud",3568)]:
    sf.write(out / f"{name}.wav", m + .3 * np.roll(m,shift), RATE, subtype="PCM_16")
