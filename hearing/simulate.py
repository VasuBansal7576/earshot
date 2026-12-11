"""Hearing-loss simulation with the Clarity MSBG model (pyclarity 0.9.0).

Use this for audible "empathy flip" clips only. MSBG output is never scored: scores use
the CEC2 convention in score.py and eval_scene.py, where the loss is applied inside HASPI.

Usage:
    python simulate.py IN_BINAURAL.wav PROFILE OUT.wav [--level-db-spl 65]

IN must be a 2-channel (binaural) file, calibrated as described in common.py
(RMS 1.0 = 120 dB SPL). Each ear is processed by its own MSBG cochlea, using
the left or right audiogram of PROFILE. Output keeps the input sample rate and
the same calibration, so a hearing loss shows up as a lower level in the
output, which is what the MSBG model predicts.

--level-db-spl: optional. If given, the file is first rescaled so that its
overall RMS sits at that SPL. Use it only for uncalibrated input.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np

from clarity.evaluator.msbg.msbg import Ear

import common

MSBG_EQUIV_0DB_SPL = 100.0  # Ear default, so RMS 1.0 -> 120 dB SPL with ahr=20
MSBG_AHR = 20.0


def simulate_binaural(
    x: np.ndarray,
    sr: int,
    profile_name: str,
    level_db_spl: float | None = None,
    profiles: dict | None = None,
) -> tuple[np.ndarray, int]:
    """Apply MSBG to a binaural signal. Returns (output, sample_rate)."""
    if x.ndim != 2 or x.shape[1] != 2:
        raise ValueError(f"expected a 2-channel binaural signal, got shape {x.shape}")

    gain = 1.0
    if level_db_spl is not None:
        gain = common.db_spl_to_rms(level_db_spl) / common.rms(x)

    x44 = common.resample(x * gain, sr, common.MSBG_SR)

    outputs = []
    for ch, ear_name in enumerate(("left", "right")):
        ear = Ear(sample_rate=common.MSBG_SR, equiv_0db_spl=MSBG_EQUIV_0DB_SPL, ahr=MSBG_AHR)
        ear.set_audiogram(common.get_audiogram(profile_name, ear_name, profiles))
        processed = ear.process(x44[:, ch])[0]
        outputs.append(processed)

    n = min(len(o) for o in outputs)
    y44 = np.stack([o[:n] for o in outputs], axis=1)

    # Undo the input gain so the output stays on the input's calibration.
    y = common.resample(y44, common.MSBG_SR, sr) / gain
    return y, sr


def simulate_file(
    in_path: str | Path,
    profile_name: str,
    out_path: str | Path,
    level_db_spl: float | None = None,
) -> dict:
    x, sr = common.read_audio(in_path)
    y, sr_out = simulate_binaural(x, sr, profile_name, level_db_spl)
    common.write_audio(out_path, y, sr_out)
    return {
        "in": str(in_path),
        "out": str(out_path),
        "profile": profile_name,
        "sample_rate": sr_out,
        "in_samples": int(x.shape[0]),
        "out_samples": int(y.shape[0]),
        "in_rms": common.rms(x),
        "out_rms": common.rms(y),
        "out_vs_in_db": float(20 * np.log10(common.rms(y) / common.rms(x))),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("in_wav", type=Path)
    parser.add_argument("profile", type=str, help="profile name from profiles.json")
    parser.add_argument("out_wav", type=Path)
    parser.add_argument("--level-db-spl", type=float, default=None)
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    info = simulate_file(args.in_wav, args.profile, args.out_wav, args.level_db_spl)
    for key, value in info.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
