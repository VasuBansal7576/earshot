"""Hearing-aid chain: NAL-R prescription filter, then a compressor, per ear.

Usage:
    python hearing_aid_chain.py IN_BINAURAL.wav PROFILE OUT.wav [--compressor cec2|mbc-cad2] [--ratio 2.0]

Default chain, `--compressor cec2`. Every parameter is a published Clarity CEC2
baseline default (recipes/cec2/baseline/config.yaml, Clarity commit 9df6486):
  1. NAL-R FIR for that ear's audiogram, clarity.enhancer.nalr.NALR(nfir=220, sample_rate=44100).
  2. clarity.enhancer.compressor.Compressor(fs=44100, threshold=0.35, attenuation=0.1,
     attack=50, release=1000, rms_buffer_size=0.064), as in the CEC2 enhance.py.
  3. tanh soft clip, then clip to [-1, 1] (soft_clip: True in the CEC2 config).

Caveat on the compressor: its threshold is linear, on the digital scale of the CEC2
data. Under the calibration in common.py (RMS 1.0 = 120 dB SPL), 0.35 corresponds to
about 111 dB SPL. The compressor acts only when the short-term RMS of the NAL-R output
exceeds 0.35, so at 65 dB SPL speech (NAL-R adds about 9 to 16 dB) it never engages. This is
reported per run as `compressor_active_fraction`.

`--compressor mbc-cad2` uses the CAD2 multi-band compressor. Its crossover, attack, release
and threshold are published (recipes/cad2/task1/baseline/config.yaml). Its ratio and make-up
gain are per listener in compressor_params.*.json, which the repo does not contain, so
--ratio (default 2:1) and 0 dB make-up are PLACEHOLDERS chosen here.

Run-and-inspect tool. It makes no claim that the aided output is good.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from clarity.enhancer.compressor import Compressor
from clarity.enhancer.multiband_compressor import MultibandCompressor
from clarity.enhancer.nalr import NALR

import common

NFIR = 220
CHAIN_SR = 44100

# CEC2 baseline config (published)
CEC2_COMPRESSOR = dict(threshold=0.35, attenuation=0.1, attack=50, release=1000, rms_buffer_size=0.064)
CEC2_SOFT_CLIP = True

# CAD2 baseline config (crossover, attack, release, threshold are published)
CAD2_CROSSOVER_HZ = [353.55, 707.11, 1414.21, 2828.43, 5656.85]  # [250,500,1000,2000,4000]*sqrt(2)
CAD2_ATTACK_MS = [11, 11, 14, 13, 11, 11]
CAD2_RELEASE_MS = [80, 80, 80, 80, 100, 100]
CAD2_THRESHOLD_DB = [-30.0] * 6


def _nalr_stage(x44: np.ndarray, profile_name: str) -> list[np.ndarray]:
    outs = []
    for ch, ear in enumerate(("left", "right")):
        nalr = NALR(nfir=NFIR, sample_rate=CHAIN_SR)
        fir, _ = nalr.build(common.get_audiogram(profile_name, ear))
        outs.append(np.asarray(nalr.apply(fir, x44[:, ch])))
    return outs


def run_chain(
    x: np.ndarray,
    sr: int,
    profile_name: str,
    compressor: str = "cec2",
    ratio: float = 2.0,
) -> tuple[np.ndarray, dict]:
    """Apply NAL-R and the chosen compressor. Input (samples, 2) at sr. Output at CHAIN_SR."""
    if x.ndim != 2 or x.shape[1] != 2:
        raise ValueError(f"expected a 2-channel signal, got shape {x.shape}")
    x44 = common.resample(x, sr, CHAIN_SR)
    amplified = _nalr_stage(x44, profile_name)
    stats: dict = {"profile": profile_name, "compressor": compressor, "per_ear": {}}
    outs = []

    for ch, ear in enumerate(("left", "right")):
        a = amplified[ch]
        if compressor == "cec2":
            comp = Compressor(fs=CHAIN_SR, **CEC2_COMPRESSOR)
            y, rms_track, _ = comp.process(a)
            y = np.asarray(y)
            active = float(np.mean(np.asarray(rms_track) > CEC2_COMPRESSOR["threshold"]))
            if CEC2_SOFT_CLIP:
                y = np.tanh(y)
        elif compressor == "mbc-cad2":
            n_bands = len(CAD2_CROSSOVER_HZ) + 1
            mbc = MultibandCompressor(crossover_frequencies=CAD2_CROSSOVER_HZ, sample_rate=CHAIN_SR)
            mbc.set_compressors(
                attack=CAD2_ATTACK_MS,
                release=CAD2_RELEASE_MS,
                threshold=CAD2_THRESHOLD_DB,
                ratio=[ratio] * n_bands,  # PLACEHOLDER
                makeup_gain=[0.0] * n_bands,  # PLACEHOLDER
                knee_width=[0.0] * n_bands,
            )
            y = np.asarray(mbc(a)).reshape(-1)  # MBC returns (1, N) for 1-D input
            active = float("nan")
        else:
            raise ValueError(f"unknown compressor {compressor!r}")

        y = np.clip(y, -1.0, 1.0) if compressor == "cec2" else y
        outs.append(y)
        stats["per_ear"][ear] = {
            "nalr_rms_gain_db": float(20 * np.log10(common.rms(a) / common.rms(x44[:, ch]))),
            "compressor_active_fraction": active,
            "peak": float(np.max(np.abs(y))),
        }

    n = min(len(o) for o in outs)
    out = np.stack([o[:n] for o in outs], axis=1)
    stats["out_sample_rate"] = CHAIN_SR
    return out, stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("in_wav", type=Path)
    parser.add_argument("profile", type=str)
    parser.add_argument("out_wav", type=Path)
    parser.add_argument("--compressor", choices=["cec2", "mbc-cad2"], default="cec2")
    parser.add_argument("--ratio", type=float, default=2.0, help="PLACEHOLDER ratio for mbc-cad2 only")
    args = parser.parse_args()

    x, sr = common.read_audio(args.in_wav)
    y, stats = run_chain(x, sr, args.profile, args.compressor, args.ratio)
    common.write_audio(args.out_wav, y, CHAIN_SR)
    print(f"in: {args.in_wav} ({sr} Hz, {x.shape[0]} samples), rms {common.rms(x):.6f}")
    print(f"out: {args.out_wav} ({CHAIN_SR} Hz, {y.shape[0]} samples), rms {common.rms(y):.6f}")
    for key, value in stats.items():
        if key != "per_ear":
            print(f"{key}: {value}")
    for ear, s in stats["per_ear"].items():
        print(f"{ear}: {s}")


if __name__ == "__main__":
    main()
