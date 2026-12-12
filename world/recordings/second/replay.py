"""Run the published eight examples again from PCM, leaving the fixed experiment alone."""

import argparse
import json
import subprocess
import tempfile

import collection as c
import datasets as d
import decision as j
import evidence as e
import numpy as np
import reference as ref
import report as baseline
import run


def examples(payload):
    recorded, receipt = e.readouts(payload, "eval")
    examples = {s["id"]: s for s in c.read(baseline.REPORT)["samples"]}
    assert len(examples) == 8 and set(examples) == set(c.fs.EXAMPLES)
    samples = {}
    for sid, item in examples.items():
        pcm = (baseline.SITE / f"{sid}.pcm").read_bytes()
        assert c.fs.sha(pcm) == item["sha256"] and len(pcm) == 2 * item["frames"]
        samples[sid] = np.frombuffer(pcm, dtype="<i2").astype("<f4") / 32768
    for pair, expected in zip(receipt["catalog"], recorded, strict=True):
        key, length = pair
        sid, level = divmod(key, 2)
        if sid in samples:
            x = samples[sid] * d.LEVELS[level]
            assert len(x) == length
            yield (key, length), d.message(key, x), expected


def replay(guest):
    payload = e.load()
    original = json.loads(payload["worker.json"])
    assert c.fs.sha(run.MODEL.read_bytes()) == original["model"]["sha256"]
    catalog, packets, archived = zip(*examples(payload), strict=True)
    assert len(packets) == 16 and sorted(catalog) == list(catalog)
    raw = b"".join(packets)
    if guest:
        import measure

        before = measure.prepared()
        assert run.seal() == original
        with run.helper() as folder, tempfile.TemporaryFile() as stream:
            stream.write(raw)
            stream.seek(0)
            cmd = f"export LD_LIBRARY_PATH=/data/earshot/lib:/proc/boot:/system/lib; exec {folder}/score events {folder}/network"
            result = run.transmit(cmd, stream)
        assert measure.prepared() == before
    else:
        result = subprocess.run(
            [c.OUT / "classify", "events", run.MODEL],
            input=raw,
            capture_output=True,
            check=True,
            timeout=120,
        )
    observed = list(run.parse(result.stdout, catalog))
    settings = c.read(j.TARGET)["thresholds"]
    scores = ref.diff(np.concatenate(archived)["scores"], np.concatenate(observed)["scores"])
    print("Guest" if guest else "Host", "against archived QNX example scores", scores)
    assert scores["max_abs"] < 0.001 and scores["mean_abs"] < 1e-5
    late, tested = 0, 0
    for (_, n), x, y in zip(catalog, archived, observed, strict=True):
        late += int(np.sum(y["ns"] > d.BUDGET))
        # Only compare numerical equivalence. Keep the archived time budget
        # fixed here. Fresh timings cannot replace an experimental outcome.
        comparable = y.copy()
        comparable["ns"] = x["ns"]
        for kind in j.KEYS:
            left = j.flags(kind, x, n, settings)
            right = j.flags(kind, comparable, n, settings)
            assert np.array_equal(left, right)
            tested += len(left)
    print(
        f"8 examples, 2 levels, {tested} flags reproduced on the archived clock. Fresh late windows {late}."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--host", action="store_true")
    target.add_argument("--guest", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Keep assertions enabled.")
    replay(args.guest)
