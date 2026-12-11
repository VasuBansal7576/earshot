"""NAL-R insertion gains per band for each profile: the reference for a C port.

Usage:
    python nalr_reference.py [--out nalr_gains.json] [--fir-out nalr_fir.npz]

For every profile and ear this prints, per band (250, 500, 1k, 2k, 4k, 6k Hz):
  * the audiogram level used (HL),
  * the analytic NAL-R insertion gain: the formula in clarity/enhancer/nalr.py
    (critical loss from 500 Hz-2 kHz, x_ave, 0.31*HL + bias, clipped at 0 dB),
  * the gain actually realised by pyclarity's 220-tap FIR (NALR.build), measured
    by evaluating its frequency response at the same six bands.

The analytic gains are the reference numbers for a C implementation. The FIR
coefficients are saved too so a C filter can be checked sample-for-sample.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.signal import freqz

from importlib.metadata import version

from clarity.enhancer.nalr import NALR, NALR_FREQS
from clarity.utils.audiogram import Audiogram

import common

NFIR = 220
SAMPLE_RATE = 44100
BIAS_DB = np.array([-17, -8, 1, -1, -2, -2], dtype=float)  # from clarity/enhancer/nalr.py


def analytic_nalr_gain_db(audiogram_levels_at_bands: np.ndarray) -> np.ndarray:
    """Replicates the gain formula in clarity/enhancer/nalr.py NALR.build."""
    hl = np.asarray(audiogram_levels_at_bands, dtype=float)
    if hl.max() <= 0:
        return np.zeros_like(hl)
    critical_loss = hl[1] + hl[2] + hl[3]  # 500 Hz, 1 kHz, 2 kHz
    if critical_loss <= 180:
        x_ave = 0.05 * critical_loss
    else:
        x_ave = 9.0 + 0.116 * (critical_loss - 180)
    gain = x_ave + 0.31 * hl + BIAS_DB
    return np.clip(gain, 0.0, None)


def fir_measured_gain_db(fir: np.ndarray) -> np.ndarray:
    """Gain of the FIR at the six NAL-R bands (dB)."""
    _, h = freqz(fir, worN=NALR_FREQS.astype(float), fs=SAMPLE_RATE)
    return 20.0 * np.log10(np.abs(h))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=common.HERE / "nalr_gains.json")
    parser.add_argument("--fir-out", type=Path, default=common.HERE / "nalr_fir.npz")
    args = parser.parse_args()

    profiles = common.load_profiles()
    enhancer = NALR(nfir=NFIR, sample_rate=SAMPLE_RATE)

    result = {
        "description": "NAL-R insertion gains (dB) per band for each profile and ear, the reference for a C implementation.",
        "source": {
            "library": "pyclarity",
            "pyclarity_version": "0.9.0",
            "module": "clarity/enhancer/nalr.py (class NALR)",
            "clarity_repo_commit": "9df6486fb0bddc7619b3b99f1b3a5c72c109a3ec",
            "formula": "x_ave = 0.05*CL if CL<=180 else 9+0.116*(CL-180), CL = HL500+HL1k+HL2k; gain = x_ave + 0.31*HL + bias, bias = [-17,-8,1,-1,-2,-2] dB, clipped at 0 dB",
        },
        "nfir": NFIR,
        "sample_rate": SAMPLE_RATE,
        "bands_hz": NALR_FREQS.tolist(),
        "profiles": {},
    }
    fir_store: dict[str, np.ndarray] = {}

    print(f"pyclarity {version('pyclarity')}  NAL-R nfir={NFIR} fs={SAMPLE_RATE}")
    header = f"{'profile':<15}{'ear':<7}{'band Hz':>9}" + "".join(f"{f:>9}" for f in NALR_FREQS)
    print(header)
    for name in profiles["profiles"]:
        result["profiles"][name] = {}
        for ear in ("left", "right"):
            aud: Audiogram = common.get_audiogram(name, ear, profiles)
            hl_bands = aud.resample(NALR_FREQS).levels
            analytic = analytic_nalr_gain_db(hl_bands)
            fir, _delay = enhancer.build(aud)
            fir_store[f"{name}_{ear}"] = np.asarray(fir, dtype=np.float64)
            measured = fir_measured_gain_db(fir)
            if hl_bands.max() <= 0:
                measured = np.zeros_like(measured)  # all-zero HL: NAL-R returns a delay-only filter
            result["profiles"][name][ear] = {
                "hl_db_at_bands": np.round(hl_bands, 3).tolist(),
                "insertion_gain_db": np.round(analytic, 3).tolist(),
                "fir_measured_gain_db": np.round(measured, 3).tolist(),
                "max_abs_fir_vs_analytic_db": round(float(np.max(np.abs(measured - analytic))), 3),
            }
            print(f"{name:<15}{ear:<7}{'HL':>9}" + "".join(f"{v:9.2f}" for v in hl_bands))
            print(f"{'':<15}{'':<7}{'gain':>9}" + "".join(f"{v:9.2f}" for v in analytic))
            print(f"{'':<15}{'':<7}{'FIR':>9}" + "".join(f"{v:9.2f}" for v in measured))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fp:
        json.dump(result, fp, indent=2)
    np.savez(args.fir_out, **fir_store)
    print(f"\nwrote {args.out}")
    print(f"wrote {args.fir_out} ({len(fir_store)} FIR filters, {NFIR + 1} taps each)")


if __name__ == "__main__":
    main()
