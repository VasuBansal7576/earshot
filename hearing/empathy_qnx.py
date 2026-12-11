"""Empathy clips for the 6 demo scenes, fit = moderate, listener profile = moderate (L0004).

Usage:
    python empathy_qnx.py [--scenes cafe street ...] [--workers 4]

Four 30 s stereo WAVs per scene, written to hearing/out/qnx/empathy/<scene>/:
    a_unaided_msbg.wav   the unaided scene mix through the MSBG hearing-loss simulation  ("what they hear now")
    b_earshot_msbg.wav   the Earshot QNX output through the MSBG simulation               ("with Earshot")
    c_mix_normal.wav     the unaided scene mix, normal hearing                            (no simulation)
    d_earshot_normal.wav the Earshot QNX output, normal hearing                           (no simulation)

MSBG is a SIMULATION: pyclarity 0.9.0's Clarity MSBG model, not a clinical or validated model of any
person's hearing. These clips are for listening only. They are never scored (score_qnx.py uses the CEC2
convention, where the loss sits inside HASPI).

Level handling:
  * MSBG is run at 65 dB SPL speech, set by one gain taken from the UNAIDED MIX. The same gain is used
    for the Earshot output, so the aid's gain stays in the comparison. The output is returned to the
    calibrated scale (common.py: RMS 1.0 = 120 dB SPL), as in simulate.py.
  * Each scene's four clips share one output gain, chosen so the loudest clip peaks at -3.0 dBFS. The
    clips are NOT normalised one by one: per-clip normalisation would hide the level drop that the
    simulated loss causes. Peaks never exceed -3 dBFS.
  * Clips are 44.1 kHz stereo, 16-bit PCM, 30 s. The Earshot output is aligned to the mix using the
    measured delay in meta.json, so both sides of each comparison line up in time.
"""

from __future__ import annotations

import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import common  # noqa: E402
import score_qnx as sq  # noqa: E402
import simulate as sim  # noqa: E402
from clarity.evaluator.msbg.msbg import Ear  # noqa: E402

PROFILE = "moderate"
LISTENER = "L0004"
CLIP_SECONDS = 30.0
PEAK_DBFS = -3.0
OUT_SR = 44100
EMPATHY_DIR = HERE / "out" / "qnx" / "empathy"
DEMO_SCENES = sq.DEMO_SCENES
MSBG_NOTE = (
    "MSBG is a simulation: pyclarity 0.9.0 Clarity MSBG model, not a clinical or validated model of any "
    "person's hearing. For listening only. Never scored."
)


def msbg_fixed_gain(x: np.ndarray, sr: int, gain: float) -> np.ndarray:
    """simulate.simulate_binaural with the input gain given, not measured from x."""
    n = len(x)
    x44 = common.resample(x * gain, sr, common.MSBG_SR)
    outs = []
    for ch, ear_name in enumerate(("left", "right")):
        ear = Ear(sample_rate=common.MSBG_SR, equiv_0db_spl=sim.MSBG_EQUIV_0DB_SPL, ahr=sim.MSBG_AHR)
        ear.set_audiogram(common.get_audiogram(PROFILE, ear_name))
        outs.append(ear.process(x44[:, ch])[0])
    m = min(len(o) for o in outs)
    y = common.resample(np.stack([o[:m] for o in outs], axis=1), common.MSBG_SR, sr) / gain
    if len(y) >= n:
        return y[:n]
    return np.vstack([y, np.zeros((n - len(y), y.shape[1]))])


def aligned_segment(out: np.ndarray, delay: int, n: int) -> np.ndarray:
    """Output on the input's time axis, exactly n samples. delay > 0 means the output is late.

    The demo captures are one 30 s pass, so the last `delay` samples of the aligned output are not
    captured. They are zero-filled (see the manifest's tail_zero_pad_samples), not invented.
    """
    if delay >= 0:
        seg = out[delay : delay + n]
    else:
        seg = np.vstack([np.zeros((-delay, out.shape[1])), out[: n + delay]])
    if len(seg) < n:
        seg = np.vstack([seg, np.zeros((n - len(seg), out.shape[1]))])
    return seg


def to_out_rate(x16: np.ndarray) -> np.ndarray:
    return common.resample(x16, common.HASPI_SR, OUT_SR)


def rel(p: Path) -> str:
    """Repo-relative path for the manifest, or the absolute path if outside the repo."""
    p = Path(p)
    try:
        return str(p.resolve().relative_to(sq.ROOT))
    except ValueError:
        return str(p)


def db(x: float) -> float:
    return float(20 * np.log10(x)) if x > 0 else float("-inf")


def make_scene(job: dict) -> dict:
    scene_dir = Path(job["scene_dir"])
    out_path = Path(job["out_path"])
    meta = job["meta"]
    sid = job["scene_id"]
    dest = EMPATHY_DIR / sid
    dest.mkdir(parents=True, exist_ok=True)

    mix, _ = common.read_audio(job["mix_path"])
    out, sr_out = common.read_audio(out_path)
    assert sr_out == common.HASPI_SR
    n = int(round(CLIP_SECONDS * common.HASPI_SR))
    assert len(mix) >= n, "scene mix shorter than 30 s"

    delay, delay_src = sq.delay_from_meta(meta) if meta else (None, "")
    if delay is None:
        delay = sq.xcorr_lag(sq.tile_to(mix, len(out)), out)
        delay_src = "xcorr_fallback"

    gain = common.db_spl_to_rms(common.REF_LEVEL_DB_SPL) / common.rms(mix[:n])
    earshot = aligned_segment(out, delay, n)
    mix30 = mix[:n]

    a = msbg_fixed_gain(mix30, common.HASPI_SR, gain)
    b = msbg_fixed_gain(earshot, common.HASPI_SR, gain)
    clips16 = {"a_unaided_msbg": a, "b_earshot_msbg": b, "c_mix_normal": mix30, "d_earshot_normal": earshot}
    clips = {k: to_out_rate(v) for k, v in clips16.items()}

    peak = max(float(np.max(np.abs(v))) for v in clips.values())
    target = 10 ** (PEAK_DBFS / 20)
    out_gain = target / peak  # peak-normalise to -3 dBFS; by construction no clip peaks above it
    info_clips = {}
    for name, v in clips.items():
        y = np.clip(v * out_gain, -1.0, 1.0)
        path = dest / f"{name}.wav"
        sf.write(str(path), y, OUT_SR, subtype="PCM_16")
        info_clips[name] = {
            "file": rel(path),
            "sample_rate": OUT_SR,
            "channels": 2,
            "seconds": round(len(y) / OUT_SR, 3),
            "peak_dbfs": round(db(float(np.max(np.abs(y)))), 3),
            "rms_dbfs": round(db(float(np.sqrt(np.mean(y**2)))), 3),
            "msbg_applied": name.endswith("_msbg"),
        }
    # what the clips' raw levels were before the shared output gain (16 kHz, calibrated scale)
    raw_rms = {k: round(db(common.rms(v)), 3) for k, v in clips16.items()}
    return {
        "scene_id": sid,
        "scene_dir": rel(scene_dir),
        "fit": "moderate",
        "listener_profile": PROFILE,
        "listener_id": LISTENER,
        "capture": rel(out_path),
        "capture_meta": job.get("meta_path", ""),
        "alignment": {
            "delay_samples": int(delay),
            "source": delay_src,
            "tail_zero_pad_samples": int(max(0, n - max(0, len(out) - max(delay, 0)))) if delay >= 0 else 0,
            "note": "Earshot output shifted by the measured delay to the input time axis; the last "
                    "tail_zero_pad_samples of each Earshot clip are zero-filled because the 30 s capture ends there.",
        },
        "msbg_input_gain_db": round(db(gain), 3),
        "msbg_input_rms_db_spl_target": common.REF_LEVEL_DB_SPL,
        "raw_clip_rms_dbfs_16k_calibrated": raw_rms,
        "shared_output_gain_db": round(db(out_gain), 3),
        "clips": info_clips,
        "msbg_note": MSBG_NOTE,
    }


def find_jobs(scenes: list[str]) -> tuple[list[dict], list[str]]:
    captures, notes = sq.discover_captures(sq.HASPI_DIR)
    jobs, missing = [], []
    for cap in captures:
        scene = sq.load_scene(cap["scene_dir"])
        if scene["set"] != "demo" or scene["scene_id"] not in scenes:
            continue
        if cap["fit"] != "moderate" or cap["condition"] != "earshot":
            continue
        meta_path = Path(cap["capture_dir"]) / "meta.json"
        jobs.append(
            {
                "scene_id": scene["scene_id"],
                "scene_dir": str(cap["scene_dir"]),
                "mix_path": scene["mix_path"],
                "out_path": str(cap["out_path"]),
                "meta": cap["meta"],
                "meta_path": rel(meta_path),
            }
        )
    have = {j["scene_id"] for j in jobs}
    for s in scenes:
        if s not in have:
            missing.append(s)
    return jobs, missing


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenes", nargs="*", default=DEMO_SCENES)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    jobs, missing = find_jobs(args.scenes)
    print(f"[empathy] {len(jobs)} scenes ready; missing fit=moderate Earshot capture: {missing or 'none'}")
    results = []
    if jobs:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(make_scene, j): j["scene_id"] for j in jobs}
            for fut in as_completed(futs):
                r = fut.result()
                results.append(r)
                print(f"[empathy] wrote {r['scene_id']}")

    results.sort(key=lambda r: r["scene_id"])
    manifest = {
        "description": "Empathy clips, demo scenes, fit=moderate, listener profile=moderate (L0004).",
        "clip_key": {
            "a_unaided_msbg": "unaided mix through MSBG: what they hear now",
            "b_earshot_msbg": "Earshot QNX output through MSBG: with Earshot",
            "c_mix_normal": "unaided mix, normal hearing (no simulation)",
            "d_earshot_normal": "Earshot QNX output, normal hearing (no simulation)",
        },
        "msbg_is_simulation": True,
        "msbg_note": MSBG_NOTE,
        "not_scored": "These clips are for listening. Scores come from score_qnx.py (CEC2 convention).",
        "normalisation": (
            f"One shared output gain per scene; the loudest of the four clips peaks at {PEAK_DBFS} dBFS. "
            "Relative levels between clips are kept, so the simulated loss shows as a level drop."
        ),
        "level": f"MSBG input calibrated to {common.REF_LEVEL_DB_SPL} dB SPL overall RMS, gain taken from the unaided mix.",
        "scenes_missing_capture": missing,
        "scenes": results,
    }
    EMPATHY_DIR.mkdir(parents=True, exist_ok=True)
    (EMPATHY_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[empathy] wrote {EMPATHY_DIR / 'manifest.json'}")


if __name__ == "__main__":
    main()
