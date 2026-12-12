"""Compare a fixed stream, frame for frame, with the upstream TensorFlow model."""

import argparse
import json
import subprocess

import collection as c
import datasets as d
import numpy as np
import weights

REF = d.REFERENCE
MODEL = c.OUT / "yamnet.onnx"
INPUT = REF / "input.bin"


def fixtures():
    c.save(INPUT, d.reference_input())
    c.save(REF / "waves.f32", np.stack(list(d.frames())).astype("<f4").tobytes())


def tensorflow():
    weights.verify(reference=True)
    import importlib.util
    import sys
    import tempfile

    # Load exactly the three hashed sources, without using cached bytecode.
    modules = {}
    cache = sys.pycache_prefix
    with tempfile.TemporaryDirectory() as isolated:
        sys.pycache_prefix = isolated
        try:
            for name in ("features", "params", "yamnet"):
                path = weights.ASSETS / f"{name}.py"
                spec = importlib.util.spec_from_file_location(name, path)
                module = importlib.util.module_from_spec(spec)
                sys.modules[name] = module
                spec.loader.exec_module(module)
                modules[name] = module
        finally:
            sys.pycache_prefix = cache
    import tensorflow as tf
    import tf_keras

    y = modules["yamnet"].yamnet_frames_model(modules["params"].Params())
    y.load_weights(str(weights.ASSETS / "yamnet.h5"))
    predictions = []
    bands = []
    for window in np.fromfile(REF / "waves.f32", dtype="<f4").reshape(-1, d.WINDOW):
        p, _, m = y(window, training=False)
        assert tuple(p.shape) == (1, 521) and tuple(m.shape) == (96, 64)
        predictions.append(p.numpy()[0])
        bands.append(m.numpy())
    scores = np.asarray(predictions, dtype="<f4").tobytes()
    blocks = np.asarray(bands, dtype="<f4").tobytes()
    c.save(REF / "truth.f32", scores)
    c.save(REF / "bands.f32", blocks)
    data = {
        "samples": c.fs.sha((REF / "waves.f32").read_bytes()),
        "scores": c.fs.sha(scores),
        "bands": c.fs.sha(blocks),
        "software": {
            name: module.__version__
            for name, module in [("tensorflow", tf), ("tf_keras", tf_keras), ("numpy", np)]
        },
        "count": len(predictions),
        "reference": weights.REV,
    }
    c.lock(REF / "upstream.json", data)
    print(data)


def diff(truth, actual):
    assert truth.shape == actual.shape and np.isfinite(actual).all()
    delta = abs(truth.astype("f8") - actual)
    return {
        "max_abs": float(delta.max()),
        "mean_abs": float(delta.mean()),
        "rmse": float(np.sqrt(np.mean(delta**2))),
        "count": int(actual.size),
    }


def verify_onnx():
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    assert c.fs.sha(MODEL.read_bytes()) == c.read(c.OUT / "export.json")["sha256"]
    runtime = ort.InferenceSession(str(MODEL), sess_options=options, providers=["CPUExecutionProvider"])
    assert c.fs.sha((REF / "waves.f32").read_bytes()) == c.read(REF / "upstream.json")["samples"]
    scores = []
    features = []
    for x in d.frames():
        s, m = runtime.run(["scores", "bands"], {"wave": x[None, None, :]})
        scores.append(s[0])
        features.append(m[0])
    score_truth = np.fromfile(REF / "truth.f32", "<f4").reshape(-1, 521)
    features_truth = np.fromfile(REF / "bands.f32", "<f4").reshape(-1, 96, 64)
    score = diff(score_truth, np.asarray(scores))
    bands = diff(features_truth, np.asarray(features))
    result = {"version": ort.__version__, "scores": score, "bands": bands}
    print(json.dumps(result, indent=2))
    require(score, bands)
    c.lock(REF / "conversion.json", result)


def require(score, bands):
    assert score["max_abs"] < 0.001 and score["mean_abs"] < 1e-5
    assert bands["max_abs"] < 0.05 and bands["rmse"] < 0.001


def verify_c():
    raw = subprocess.run(
        [c.OUT / "classify", "reference", MODEL],
        input=INPUT.read_bytes(),
        capture_output=True,
        check=True,
        timeout=45,
    ).stdout
    assert raw[:8] == b"EAR2\x09\x02\x00\x00"
    position = 8
    answer = []
    for i, x in enumerate(d.controls(), 1):
        assert raw[position : position + 8] == d.message(i, x)[:8]
        position += 8
        for _ in range(len(x) // d.STEP):
            position += 8
            answer.append(np.frombuffer(raw, "<f4", 521, position).copy())
            position += 521 * 4
    assert position == len(raw)
    truth = np.fromfile(REF / "truth.f32", "<f4").reshape(-1, 521)
    scores = diff(truth, np.array(answer))
    print(scores)
    require(scores, c.read(REF / "conversion.json")["bands"])
    c.lock(REF / "host.json", {"scores": scores})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["fixtures", "tensorflow", "onnx", "host"])
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Please enable assertions.")
    if args.stage == "fixtures":
        fixtures()
    elif args.stage == "tensorflow":
        tensorflow()
    elif args.stage == "onnx":
        verify_onnx()
    else:
        verify_c()
