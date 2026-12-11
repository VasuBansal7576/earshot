"""HASPI (CEC2 convention) for one world scene, for all three profiles.

Usage:
    python eval_scene.py SCENE_DIR PROCESSED.wav [--ears be|left|right|both] [--json out.json]

SCENE_DIR is a folder from world/out/<scene>/ containing scene.json, mix_binaural.wav and
stems/. The target talker is found in scene.json by category "target_speech".

Three conditions per profile. Each signal goes through the same hearing-aid chain
(NAL-R, then the CEC2 compressor; see hearing_aid_chain.py) and is scored against the clean
target reference (score.py, CEC2 convention, listener audiogram inside HASPI):
  unprocessed_mix  the scene mix, no separation
  processed        PROCESSED.wav, the separated/enhanced output, before hearing-aid fitting
  clean_ceiling    the clean target itself, i.e. the best this chain can do on this scene

With PROCESSED = mix_binaural.wav, the first two rows are the same by construction (smoke test).

Calibration: the gain that puts the reference's overall RMS at 65 dB SPL is applied to the
reference, mix and processed signal before the chain runs. The chain's compressor
therefore sees calibrated levels. HASPI is scored at level1 = 120 dB SPL.

Reference caveat: the stems in world/out are WET (room reverb, rt60 0.35 s, wet -12 dB).
CEC2 uses the anechoic target. Only the wet stem is provided, so the ceiling includes
the room, and every number here is a little pessimistic against CEC2.

HASPI seed: as in Clarity's CEC2 evaluate.py, set to md5(scene_id) % 1e8 unless --seed is given.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import common
import hearing_aid_chain as chain
import score

PROFILE_ORDER = ["mild", "moderate", "sloping_hf"]
CONDITIONS = [
    ("unprocessed_mix", "mix"),
    ("processed", "proc"),
    ("clean_ceiling", "ref"),
]


def load_scene(scene_dir: Path) -> dict:
    scene = json.loads((scene_dir / "scene.json").read_text(encoding="utf-8"))
    targets = [s for s in scene["sources"] if s["category"] == "target_speech"]
    if len(targets) != 1:
        raise ValueError(f"expected exactly one target_speech source in scene.json, found {len(targets)}")
    ref, ref_sr = common.read_audio(scene_dir / targets[0]["stem_file"])
    mix, mix_sr = common.read_audio(scene_dir / scene["mix_file"])
    return {
        "scene_id": scene["scene_id"],
        "seed": scene["seed"],
        "ref": ref,
        "ref_sr": ref_sr,
        "ref_file": targets[0]["stem_file"],
        "mix": mix,
        "mix_sr": mix_sr,
        "mix_file": scene["mix_file"],
    }


def cec2_seed(scene_id: str) -> int:
    """Same seeding rule as recipes/cec2/baseline/evaluate.py."""
    return int(hashlib.md5(scene_id.encode("utf-8")).hexdigest(), 16) % 10**8


def evaluate_scene(
    scene_dir: Path,
    proc_path: Path,
    ears: str = "be",
    seed: int | None = None,
    profiles: list[str] | None = None,
) -> dict:
    profiles = profiles or PROFILE_ORDER
    sc = load_scene(scene_dir)
    proc, proc_sr = common.read_audio(proc_path)
    ref_sr = sc["ref_sr"]
    if sc["mix_sr"] != ref_sr:
        raise ValueError("mix and target stem sample rates differ")
    if proc_sr != ref_sr:
        proc = common.resample(proc, proc_sr, ref_sr)

    # Everything is trimmed or padded to the reference length.
    ref = sc["ref"]
    _, mix = score._align(ref, sc["mix"])
    _, proc = score._align(ref, proc)

    gain = score.calibration_gain(ref)
    signals = {"ref": ref * gain, "mix": mix * gain, "proc": proc * gain}
    ref_c = signals["ref"]
    seed = cec2_seed(sc["scene_id"]) if seed is None else seed

    result = {
        "scene_id": sc["scene_id"],
        "scene_dir": str(scene_dir),
        "reference": sc["ref_file"],
        "mix": sc["mix_file"],
        "processed": str(proc_path),
        "ears": ears,
        "seed": seed,
        "calibration_gain_db": float(20 * np.log10(gain)),
        "reference_spl_db": float(common.rms_to_db_spl(common.rms(ref_c))),
        "profiles": {},
    }
    for profile in profiles:
        rows = {}
        for label, key in CONDITIONS:
            aided, stats = chain.run_chain(signals[key], ref_sr, profile, compressor="cec2")
            s = score.haspi_cec2(ref_c, ref_sr, aided, chain.CHAIN_SR, profile, ears=ears, seed=seed)
            per_ear = stats["per_ear"].values()
            row = {k: round(v, 4) for k, v in s.items() if k.startswith("haspi")}
            row["haspi"] = row.get("haspi_be", row.get("haspi_left", row.get("haspi_right")))
            row["nalr_gain_db_mean"] = round(float(np.mean([e["nalr_rms_gain_db"] for e in per_ear])), 2)
            row["compressor_active_fraction"] = round(float(np.mean([e["compressor_active_fraction"] for e in per_ear])), 4)
            row["peak"] = round(float(max(e["peak"] for e in per_ear)), 4)
            rows[label] = row
            print(f"  {profile:<12} {label:<16} haspi={row['haspi']:.4f}  nalr_gain={row['nalr_gain_db_mean']:+.2f} dB  "
                  f"comp_active={row['compressor_active_fraction']:.4f}  peak={row['peak']:.3f}", flush=True)
        result["profiles"][profile] = rows
    return result


def print_table(result: dict) -> None:
    print(f"scene: {result['scene_id']}  reference: {result['reference']}  processed: {result['processed']}")
    print(f"calibration: {result['calibration_gain_db']:+.2f} dB gain, reference at {result['reference_spl_db']:.2f} dB SPL, "
          f"seed {result['seed']}, ears: {result['ears']}")
    print(f"{'profile':<12}{'unprocessed mix':>18}{'processed':>12}{'clean ceiling':>16}")
    for profile, rows in result["profiles"].items():
        print(f"{profile:<12}{rows['unprocessed_mix']['haspi']:>18.4f}"
              f"{rows['processed']['haspi']:>12.4f}{rows['clean_ceiling']['haspi']:>16.4f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scene_dir", type=Path)
    parser.add_argument("processed_wav", type=Path)
    parser.add_argument("--ears", choices=["be", "left", "right", "both"], default="be")
    parser.add_argument("--seed", type=int, default=None, help="default: md5(scene_id) % 1e8, as CEC2")
    parser.add_argument("--json", type=Path, default=None, help="also write the full result here")
    args = parser.parse_args()

    result = evaluate_scene(args.scene_dir, args.processed_wav, args.ears, args.seed)
    print_table(result)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"wrote {args.json}")


if __name__ == "__main__":
    main()
