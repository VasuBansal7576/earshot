"""Shared helpers for the hearing tools in this folder.

Everything here sits on top of pyclarity 0.9.0 (MIT, from the Clarity Challenge
toolkit, https://github.com/claritychallenge/clarity).

Calibration convention (used by simulate.py and score.py)
---------------------------------------------------------
* pyclarity's MSBG model (clarity.evaluator.msbg.msbg.Ear) maps a signal RMS of
  1.0 to 120 dB SPL (equiv_0db_spl=100 + ahr=20, the library defaults).
* HASPI (clarity.evaluator.haspi) is told the same mapping through its
  `level1` argument ("signal RMS=1 corresponds to level1 dB SPL").
* So every WAV handled here is expected to be calibrated on that scale:
  speech presented at 65 dB SPL has an RMS of 10**((65-120)/20) = 0.00178
  (about -55 dBFS). These files are deliberately quiet for that reason.
"""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from clarity.utils.audiogram import Audiogram

HERE = Path(__file__).resolve().parent
PROFILES_PATH = HERE / "profiles.json"
OUT_DIR = HERE / "out"

# Speech presentation level used by HASPI and by the level convention above.
REF_LEVEL_DB_SPL = 65.0
# SPL that RMS = 1.0 maps to in pyclarity's MSBG (Ear: equiv_0db_spl + ahr).
RMS1_DB_SPL = 120.0
# Sample rates: MSBG is only defined at 44.1 kHz; HASPI and LibriSpeech use 16 kHz.
MSBG_SR = 44100
HASPI_SR = 16000


def rms(x: np.ndarray) -> float:
    """Overall RMS over all samples and channels."""
    return float(np.sqrt(np.mean(np.square(np.asarray(x, dtype=np.float64)))))


def rms_to_db_spl(value: float) -> float:
    """SPL implied by an overall RMS under the calibration convention."""
    return RMS1_DB_SPL + 20.0 * np.log10(value)


def db_spl_to_rms(level_db_spl: float) -> float:
    """RMS that represents a given SPL under the calibration convention."""
    return 10.0 ** ((level_db_spl - RMS1_DB_SPL) / 20.0)


def load_profiles(path: Path = PROFILES_PATH) -> dict:
    with Path(path).open("r", encoding="utf-8") as fp:
        return json.load(fp)


def get_audiogram(profile_name: str, ear: str, profiles: dict | None = None) -> Audiogram:
    """Audiogram for one ear ("left" or "right") of a named profile."""
    if ear not in ("left", "right"):
        raise ValueError(f"ear must be 'left' or 'right', got {ear!r}")
    profiles = profiles or load_profiles()
    if profile_name not in profiles["profiles"]:
        known = ", ".join(sorted(profiles["profiles"]))
        raise KeyError(f"unknown profile {profile_name!r}; known: {known}")
    prof = profiles["profiles"][profile_name]
    return Audiogram(
        levels=np.asarray(prof[f"{ear}_db_hl"], dtype=np.float64),
        frequencies=np.asarray(profiles["frequencies_hz"], dtype=np.float64),
    )


def read_audio(path: str | Path) -> tuple[np.ndarray, int]:
    """Read a WAV/FLAC as float64 with shape (samples, channels)."""
    x, sr = sf.read(str(path), dtype="float64", always_2d=True)
    return x, int(sr)


def write_audio(path: str | Path, x: np.ndarray, sr: int) -> None:
    """Write float32 WAV (no clipping, no re-quantisation to 16 bit)."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    data = np.asarray(x, dtype=np.float32)
    if data.ndim == 2 and data.shape[1] == 1:
        data = data[:, 0]
    sf.write(str(path), data, int(sr), subtype="FLOAT")


def resample(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    """Polyphase resampling along the first axis."""
    if sr_in == sr_out:
        return np.asarray(x, dtype=np.float64)
    ratio = Fraction(int(sr_out), int(sr_in))
    return resample_poly(np.asarray(x, dtype=np.float64), ratio.numerator, ratio.denominator, axis=0)
