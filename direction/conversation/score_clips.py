"""Score each of the five moderate-profile versions. Run inside the hearing environment."""

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import cases as c

for key in ("OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
sys.path.insert(0, str(c.ROOT / "hearing"))

import numpy as np
import score_qnx as q


def one(inputs):
    scene, source_files = inputs
    name = scene["scene"]
    folder = c.WORLD / name
    dry_path = folder / "stems/target_speech_dry.wav"
    assert c.digest(dry_path.read_bytes()) == scene["dry"]
    dry, rate = q.common.read_audio(dry_path)
    assert rate == c.RATE and dry.shape == (c.FRAMES, 2)
    seed = q.cec2_seed(name)
    assert seed == c.seed(name)
    results = []
    for arm in c.ALL:
        if arm == "room":
            path = folder / "mix_binaural.wav"
            expected = scene["input"]
            delay = 0
        else:
            take = c.finished(name, arm)
            if not take:
                raise ValueError(f"Missing {name} {arm}")
            capture = c.read(take / "capture.json")
            assert capture["scene"] == name and capture["arm"] == arm
            assert capture["trace"] == c.digest((take / "trace.jsonl.gz").read_bytes())
            path = take / "out.wav"
            expected = capture["pcm"]
            delay = c.DELAY
        pcm, sr = q.common.read_audio(path)
        assert sr == c.RATE and pcm.shape == dry.shape and np.isfinite(pcm).all()
        assert c.digest(pcm.astype("<f4")) == expected
        aligned = pcm[delay : delay + c.WINDOW]
        key = {
            "scene": name,
            "recipe": scene["recipe"],
            "arm": arm,
            "profile": "moderate",
            "seed": seed,
            "reference": scene["dry"],
            "signal": expected,
            "window": c.WINDOW,
            "delay": delay,
            "trimmed": c.digest(aligned.astype("<f4")),
            "scorer": source_files,
        }
        cache = c.OUT / name / f"score-{arm}.json"
        if cache.exists():
            row = c.read(cache)
            assert all(row[k] == v for k, v in key.items())
        else:
            result = q.score.haspi_cec2(
                dry[: c.WINDOW], c.RATE, aligned, c.RATE, "moderate", "be", seed
            )
            row = dict(**key, haspi=float(result["haspi_be"]))
            c.write_once(cache, row)
        assert 0 <= row["haspi"] <= 1
        results.append(row["haspi"])
    return name, results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=2)
    p.add_argument("--first", type=int, default=30)
    p.add_argument("--last", type=int, default=199)
    args = p.parse_args()
    if not __debug__ or not 30 <= args.first <= args.last <= 199:
        raise ValueError("Use scenes 30–199 with assertions enabled")
    scenes = [s for s in c.scenes().values() if args.first <= s["index"] <= args.last]
    tags = c.scorer()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i, (scene, values) in enumerate(pool.map(one, [(s, tags) for s in scenes])):
            print(i + 1, "/", len(scenes), scene, [round(v, 4) for v in values], flush=True)
