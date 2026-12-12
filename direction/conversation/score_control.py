"""Score all five versions of the 57 paired scenes without the passing siren."""

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor

for key in ("OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"

import cases as c
import numpy as np
import subtract as sub


def identity():
    # Include the comparison wrapper and inherited HASPI implementation.
    return c.digest(
        bytes.fromhex(c.scorer()) + (c.ROOT / "direction/conversation/score_control.py").read_bytes()
    )


def one(item):
    scene, scorer = item
    name = scene["scene"]
    sys.path.insert(0, str(c.ROOT / "hearing"))
    import score_qnx as q

    sound, info = sub.input_pair(name)
    assert scene["input"] == info["original"] and info["dry"] == scene["dry"]
    dry_path = c.WORLD / name / "stems/target_speech_dry.wav"
    assert c.digest(dry_path.read_bytes()) == scene["dry"]
    dry, rate = q.common.read_audio(dry_path)
    assert rate == c.RATE and dry.shape == sound.shape
    seed = q.cec2_seed(name)
    assert seed == c.seed(name)
    scores = []
    for arm in c.ALL:
        if arm == "room":
            pcm = sound.astype("d")
            delay = 0
            signal = info["input"]
        else:
            take = c.finished(sub.tag(name), arm)
            capture = c.read(take / "capture.json")
            assert capture["room"] == info["input"] and capture["arm"] == arm
            assert capture["scene"] == sub.tag(name)
            assert c.digest((take / "trace.jsonl.gz").read_bytes()) == capture["trace"]
            pcm, rate = q.common.read_audio(take / "out.wav")
            assert rate == c.RATE
            delay = c.DELAY
            signal = capture["pcm"]
        assert pcm.shape == dry.shape and np.isfinite(pcm).all()
        assert c.digest(pcm.astype("<f4")) == signal
        aligned = pcm[delay : delay + c.WINDOW]
        key = {
            "scene": name,
            "recipe": scene["recipe"],
            "arm": arm,
            "profile": "moderate",
            "seed": seed,
            "reference": scene["dry"],
            "signal": signal,
            "window": c.WINDOW,
            "delay": delay,
            "trimmed": c.digest(aligned.astype("<f4")),
            "scorer": scorer,
        }
        dest = sub.ROOT / name / f"score-{arm}.json"
        if not dest.is_file():
            result = q.score.haspi_cec2(
                dry[: c.WINDOW], c.RATE, aligned, c.RATE, "moderate", "be", seed
            )
            c.write_once(dest, {**key, "haspi": float(result["haspi_be"])})
        recorded = c.read(dest)
        assert all(recorded[k] == v for k, v in key.items())
        assert 0 <= recorded["haspi"] <= 1
        scores.append(recorded["haspi"])
    return name, scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=2)
    if not __debug__:
        parser.error("Enable assertions")
    values = [(scene, identity()) for scene, _ in sub.cases().values()]
    with ProcessPoolExecutor(parser.parse_args().workers) as jobs:
        for i, (name, scores) in enumerate(jobs.map(one, values), 1):
            print(i, "/57", name, [round(x, 5) for x in scores], flush=True)
