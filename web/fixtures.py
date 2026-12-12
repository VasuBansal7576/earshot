"""Regenerate the original music bed for the in-browser listening test."""
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world"))
from synth import synthesize_music

def music():
    rng = np.random.default_rng(1730)
    bed = synthesize_music(8.4, rng).astype("f8")
    # Decorrelate reflections very slightly. Independent diffuse noise on both sides.
    left = bed + 0.11 * np.pad(bed[:-179], (179, 0))
    right = bed + 0.13 * np.pad(bed[:-211], (211, 0))
    mix = np.column_stack((left, right))
    mix += rng.normal(size=mix.shape) * np.std(bed) * 0.15
    mix *= .038 / np.sqrt(np.mean(mix ** 2))
    mix[:160] *= np.linspace(0, 1, 160)[:,None]
    mix[-800:] *= np.linspace(1, 0, 800)[:,None]
    assert mix.shape == (1400 * 96, 2) and np.max(np.abs(mix)) < .7
    return np.round(mix * 32767).astype("<i2")

if __name__ == "__main__":
    music().tofile(ROOT / "site/listen/chords.pcm")
