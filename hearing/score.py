"""HASPI v2 intelligibility, CEC2 convention. The default and only scoring convention here.

Usage:
    python score.py REF.wav PROC.wav PROFILE [--convention cec2] [--ears be|left|right|both] [--seed 0]

What the CEC2 convention means (recipes/cec2/baseline/evaluate.py in Clarity):
  * PROC is the hearing-aid output, i.e. the signal that goes to the ear. It is NOT
    an MSBG simulation. MSBG output is for audible clips only and is never scored.
  * REF is the clean reference, unprocessed and normal-hearing.
  * The listener's audiogram is passed inside HASPI. HASPI applies the loss to PROC only,
    because the reference is scored as normal hearing in intelligibility mode.
  * Better-ear score (`be`, default) is max(left, right), as in haspi_v2_be.

Calibration used here (common.py): speech is presented at 65 dB SPL. The gain that puts
REF's overall RMS at 65 dB SPL is applied to REF and PROC together, so the aid's gain is
kept and the absolute level is fixed. HASPI is given level1 = 120 dB SPL, the same
RMS 1.0 mapping used everywhere in this folder.

HASPI adds random dither from numpy's global RNG, so the RNG is seeded before scoring.
Scores are computed at 16 kHz.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from clarity.evaluator.haspi import haspi_v2, haspi_v2_be
from clarity.utils.audiogram import Listener

import common

CONVENTIONS = ("cec2",)
DEFAULT_CONVENTION = "cec2"


def _align(ref: np.ndarray, proc: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Trim or zero-pad proc to the reference length."""
    n = ref.shape[0]
    if proc.shape[0] >= n:
        return ref, proc[:n]
    pad = np.zeros((n - proc.shape[0], proc.shape[1]))
    return ref, np.vstack([proc, pad])


def calibration_gain(ref: np.ndarray) -> float:
    """Gain that puts the reference's overall RMS at the 65 dB SPL speech level."""
    return common.db_spl_to_rms(common.REF_LEVEL_DB_SPL) / common.rms(ref)


def haspi_cec2(
    ref: np.ndarray,
    ref_sr: int,
    proc: np.ndarray,
    proc_sr: int,
    profile_name: str,
    ears: str = "be",
    seed: int = 0,
    profiles: dict | None = None,
) -> dict:
    """CEC2-convention HASPI. ref and proc are (samples, 2) binaural arrays."""
    if ears not in ("be", "left", "right", "both"):
        raise ValueError(f"ears must be be/left/right/both, got {ears!r}")
    if ref.ndim != 2 or ref.shape[1] != 2 or proc.ndim != 2 or proc.shape[1] != 2:
        raise ValueError("HASPI needs 2-channel (binaural) reference and processed signals")

    if proc_sr != ref_sr:
        proc = common.resample(proc, proc_sr, ref_sr)
    ref, proc = _align(ref, proc)

    gain = calibration_gain(ref)
    ref_c, proc_c = ref * gain, proc * gain

    ref16 = common.resample(ref_c, ref_sr, common.HASPI_SR)
    proc16 = common.resample(proc_c, ref_sr, common.HASPI_SR)
    ref16, proc16 = _align(ref16, proc16)

    left = common.get_audiogram(profile_name, "left", profiles)
    right = common.get_audiogram(profile_name, "right", profiles)
    level1 = common.RMS1_DB_SPL

    result: dict = {
        "convention": DEFAULT_CONVENTION,
        "profile": profile_name,
        "seed": seed,
        "calibration_gain_db": float(20 * np.log10(gain)),
        "ref_spl_db": float(common.rms_to_db_spl(common.rms(ref_c))),
        "proc_spl_db": float(common.rms_to_db_spl(common.rms(proc_c))),
    }
    np.random.seed(seed)
    if ears == "be":
        listener = Listener(audiogram_left=left, audiogram_right=right, id=profile_name)
        result["haspi_be"] = float(
            haspi_v2_be(
                ref16[:, 0], ref16[:, 1], proc16[:, 0], proc16[:, 1],
                common.HASPI_SR, listener, level=level1,
            )
        )
        return result

    # Same order as haspi_v2_be: one seed, then left, then right.
    left_score = float(haspi_v2(ref16[:, 0], common.HASPI_SR, proc16[:, 0], common.HASPI_SR, left, level1)[0])
    right_score = float(haspi_v2(ref16[:, 1], common.HASPI_SR, proc16[:, 1], common.HASPI_SR, right, level1)[0])
    if ears == "left":
        result["haspi_left"] = left_score
    elif ears == "right":
        result["haspi_right"] = right_score
    else:
        result.update(haspi_left=left_score, haspi_right=right_score, haspi_be=max(left_score, right_score))
    return result


def score_files(
    ref_path: str | Path,
    proc_path: str | Path,
    profile_name: str,
    ears: str = "be",
    seed: int = 0,
    convention: str = DEFAULT_CONVENTION,
) -> dict:
    if convention not in CONVENTIONS:
        raise ValueError(f"unknown convention {convention!r}; choose from {CONVENTIONS}")
    ref, ref_sr = common.read_audio(ref_path)
    proc, proc_sr = common.read_audio(proc_path)
    out = haspi_cec2(ref, ref_sr, proc, proc_sr, profile_name, ears, seed)
    out["ref"] = str(ref_path)
    out["proc"] = str(proc_path)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ref_wav", type=Path, help="clean, unprocessed reference")
    parser.add_argument("proc_wav", type=Path, help="hearing-aid output (never MSBG output)")
    parser.add_argument("profile", type=str)
    parser.add_argument("--convention", choices=list(CONVENTIONS), default=DEFAULT_CONVENTION)
    parser.add_argument("--ears", choices=["be", "left", "right", "both"], default="be")
    parser.add_argument("--seed", type=int, default=0, help="seed for HASPI's random dither")
    parser.add_argument("--json", action="store_true", help="print JSON instead of key: value lines")
    args = parser.parse_args()
    result = score_files(args.ref_wav, args.proc_wav, args.profile, args.ears, args.seed, args.convention)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for key, value in result.items():
            print(f"{key}: {value}")


if __name__ == "__main__":
    main()
