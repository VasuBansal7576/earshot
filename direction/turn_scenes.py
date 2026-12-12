"""Two views of a conversation. The target faces the listener only in the first view."""

from dataclasses import dataclass

import numpy as np
import soundfile as sf
from scenes import SR, corpus, heads, prepare, project, rms
from scipy import signal
from scipy.signal.windows import tukey

SPLITS = {"development": (620300, 2), "test": (733940, 4)}
# Per target, cross the SNR at the beginning with the SNR after the turn.
LEVELS = ((-3, -3), (3, 3), (-3, 3), (3, -3))


@dataclass
class View:
    stereo: np.ndarray
    references: np.ndarray
    notes: dict


def setup(split):
    if split == "development":
        pool = {}
        for path in prepare():
            pool.setdefault(path.name.partition("-")[0], []).append(path)
        ears = heads("validation")
    else:
        pool = corpus("challenge")
        ears = heads("challenge")
    assert len(pool) == 40 and len(ears) == 4
    return {k: sorted(v) for k, v in pool.items()}, ears


def draw(files, exclude, n, rng):
    for i in rng.permutation(len(files)):
        path = files[i]
        if path.stem in exclude or sf.info(path).frames < n:
            continue
        x, sr = sf.read(path)
        assert sr == SR and x.ndim == 1
        cut = int(rng.integers(len(x) - n + 1))
        x = x[cut : cut + n] * tukey(n, 0.025)
        if rms(x) < 0.0002:
            continue
        exclude.add(path.stem)
        return x, {"name": path.stem, "offset": cut}
    raise ValueError("No independent utterance long enough")


def render(talkers, angles, level, n, pool, head, wet, bias, exclude, rng):
    sources = []
    utterances = []
    for who, angle, db in zip(talkers, angles, (level, 0), strict=True):
        x, record = draw(pool[who], exclude, n, rng)
        ears = project(x, head, angle, rng, wet)
        sources.append(ears * 10 ** (db / 20) / rms(ears))
        utterances.append(record)
    env = signal.lfilter([0.12], [1, -0.88], rng.normal(size=(n, 2)), axis=0)
    noise = env * 10 ** (-24 / 20) / rms(env)
    stereo = (sum(sources) + noise) * bias
    gain = min(0.056 / rms(stereo), 0.76 / np.max(abs(stereo)))
    refs = np.stack([(s * bias).mean(axis=1) * gain for s in sources])
    return View(
        (stereo * gain).astype("<f4"),
        refs.astype("<f4"),
        {
            "utterances": utterances,
            "angles_deg": angles,
            "snr_db": level,
            "gain": float(gain),
            "frames": n,
        },
    )


def scenes(split):
    pool, ears = setup(split)
    voices = sorted(pool)
    start, repeats = SPLITS[split]
    for condition in range(repeats):
        for i, who in enumerate(voices):
            index = condition * len(pool) + i
            seed = start + index
            rng = np.random.default_rng(seed)
            # Each reader appears in each condition. Balance the side turned
            # toward, head and enrollment duration across consecutive readers.
            partner, third = rng.choice([k for k in voices if k != who], size=2, replace=False)
            head = ears[(i + condition) % 4]
            bearing = float(rng.uniform(-9, 9))
            rotation = float(rng.uniform(42, 66)) * ((-1) ** (i + condition))
            second = rotation + float(rng.uniform(-6, 6))
            initial, after = LEVELS[condition]
            duration = 3 + (i + condition) % 3
            wet = float(10 ** (rng.uniform(-19, -10) / 20))
            b = float(10 ** (rng.uniform(-0.55, 0.55) / 20))
            bias = np.array([b, 1 / b])
            used = set()
            cue = render(
                (who, partner),
                [bearing, second],
                initial,
                duration * SR,
                pool,
                head,
                wet,
                bias,
                used,
                rng,
            )
            angles = [bearing - rotation, second - rotation]
            # The near-frontal competitor remains the same person after
            # the head turn. Use fresh utterances for every view.
            present = render((who, partner), angles, after, 6 * SR, pool, head, wet, bias, used, rng)
            absent = render((third, partner), angles, after, 6 * SR, pool, head, wet, bias, used, rng)
            assert len(used) == 6
            info = {
                "seed": seed,
                "condition": condition,
                "rotation_deg": rotation,
                "head": head.stem,
                "bias": b,
                "wet": wet,
                "first": cue.notes,
                "present": present.notes,
                "absent": absent.notes,
            }
            yield info, cue, present, absent
