"""Export a fixed-block TFGridNet and compare three independent state trajectories."""

import argparse
import json
import math
from hashlib import sha256
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
import torch.nn.functional as F
from src.tse.net import Net

from .adapter import StreamingStep


def load(folder, checkpoint):
    config = json.loads((folder / "config.json").read_text())["pl_module_args"]
    params = config["model_params"].copy()
    required = {
        "num_input_channels": 2,
        "stft_back_pad": 96,
        "stft_chunk_size": 96,
        "stft_pad_size": 64,
        "speaker_dim": 20,
    }
    if (
        config["sr"] != 16000
        or any(params[k] != v for k, v in required.items())
        or params["num_output_channels"] not in (1, 5, 20)
        or not params["block_model_name"].endswith(".GridNetBlock")
        or params["block_model_params"]["bidirectional"]
    ):
        raise ValueError(
            "Expected a causal stereo 16 kHz TFGridNet with 96 + 96 + 64 framing"
        )
    # The published configs refer to class paths from before the code release.
    params["model_name"] = "src.tse.multiflim_guided_tfnet.MultiFiLMGuidedTFNet"
    params["block_model_name"] = "src.tse.gridnet_block.GridNetBlock"
    model = Net(**params)
    weights = torch.load(checkpoint, map_location="cpu", weights_only=True)
    model.load_state_dict(weights.get("model", weights), strict=True)
    return model.eval()


def save(model, path, label):
    step = StreamingStep(model).eval()
    state = step.initial()
    audio = torch.zeros(1, 2, 96)
    names = ["audio", "embedding", *step.state_names]
    outputs = ["output", *["next_" + n for n in step.state_names]]
    if any(torch.count_nonzero(t) for t in state):
        raise ValueError("Expected zero initial state")
    torch.onnx.export(
        step,
        (audio, label, *state),
        str(path),
        input_names=names,
        output_names=outputs,
        opset_version=18,
        dynamo=False,
    )
    onnx.checker.check_model(str(path))
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(
        str(path), options, providers=["CPUExecutionProvider"]
    )
    for tensors, expected in (
        (session.get_inputs(), names),
        (session.get_outputs(), outputs),
    ):
        if [v.name for v in tensors] != expected:
            raise ValueError("Missing or reordered nodes")
        if any(v.type != "tensor(float)" for v in tensors):
            raise ValueError("Expected float32 nodes")
    for start, end in zip(
        session.get_inputs()[2:], session.get_outputs()[1:], strict=True
    ):
        if start.shape != end.shape or not all(
            type(n) is int and n > 0 for n in start.shape
        ):
            raise ValueError(f"State shape changed for {start.name}")
    return session


def measure(reference, actual):
    if reference.shape != actual.shape:
        raise ValueError("Mismatched sample counts")
    delta = reference.astype(np.float64) - actual
    power = np.square(reference.astype(np.float64)).sum()
    if not np.isfinite(delta).all() or not (power > 0):
        raise ValueError("Invalid signal")
    return {
        "absolute_peak_error": float(np.max(np.abs(delta))),
        "snr_db": 10 * math.log10(power / max(np.square(delta).sum(), 1e-30)),
    }


def check(model, session, label, blocks):
    """Exercise startup, transients on hop boundaries, a partial hop and a reset."""
    # 79 real samples in the final source block. Include an extra step for the tail.
    frames = blocks * 96 - 17
    x = torch.randn(1, 2, frames, generator=torch.Generator().manual_seed(6149)) * 0.01
    x[:, 0, [0, 95, 96, -1]] += 0.075
    x[:, 1, [63, 64, 159, 160]] -= 0.08
    aligned = F.pad(x, (64, 0))
    full = model({"mixture": aligned, "embedding": label})["output"].numpy()
    direct = StreamingStep(model, direct=True).eval()
    state = direct.initial()
    initial = {
        arg.name: np.zeros(arg.shape, np.float32) for arg in session.get_inputs()[2:]
    }
    ort_state = initial
    peaks = {name: 0.0 for name in initial}
    actual, expected = [], []
    for hop in F.pad(x, (0, -aligned.shape[-1] % 96 + 64)).split(96, dim=-1):
        ref, *state = direct(hop, label, *state)
        expected.append(ref.numpy())
        feed = {"audio": hop.numpy(), "embedding": label.numpy(), **ort_state}
        y, *new = session.run(None, feed)
        actual.append(y)
        # Both streams evolve on their own. Copying one state into the other
        # would mask drift that a deployed recurrent network can accumulate.
        ort_state = dict(zip(initial, new, strict=True))
        for name, a, b in zip(initial, state, new, strict=True):
            delta = np.abs(a.numpy() - b)
            if not np.isfinite(delta).all():
                raise ArithmeticError(f"Invalid state {name}")
            peaks[name] = max(peaks[name], float(np.max(delta)))

    first = {"audio": x[..., :96].numpy(), "embedding": label.numpy(), **initial}
    np.testing.assert_array_equal(session.run(None, first)[0], actual[0])
    prediction = np.concatenate(actual, axis=-1)
    return {
        "samples_per_ear": frames,
        "steps_including_flush": len(actual),
        "fft_step": measure(np.concatenate(expected, axis=-1), prediction),
        "one_shot": measure(full, prediction[..., : full.shape[-1]]),
        "maximum_state_drift": max(peaks.values()),
        "state_with_most_drift": max(peaks, key=peaks.get),
        "reset_matches": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "model", type=Path, help="Contains config.json and checkpoints/"
    )
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpoint", choices=("best", "last"), default="last")
    parser.add_argument("--blocks", type=int, default=500)
    args = parser.parse_args()
    if args.blocks < 2 or args.output.suffix != ".onnx":
        parser.error("Use at least two blocks and an .onnx output")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    checkpoint = args.model / "checkpoints" / (args.checkpoint + ".pt")
    model = load(args.model, checkpoint)
    # Fixed test embeddings only. For the one-channel case, select speech.
    label = torch.zeros(1, 20)
    label[0, {1: [17], 5: [0, 2, 8, 16, 17], 20: list(range(20))}[model.nO]] = 1
    with torch.no_grad():
        session = save(model, args.output, label)
        report = check(model, session, label, args.blocks)
    report.update(
        checkpoint_sha256=sha256(checkpoint.read_bytes()).hexdigest(),
        config_sha256=sha256((args.model / "config.json").read_bytes()).hexdigest(),
        graph_sha256=sha256(args.output.read_bytes()).hexdigest(),
        outputs=model.nO,
        active_labels=torch.where(label[0])[0].tolist(),
        toolchain={
            "torch": torch.__version__, "onnx": onnx.__version__, "runtime": ort.__version__
        },
        inputs={a.name: a.shape for a in session.get_inputs()},
    )
    text = json.dumps(report, indent=2, allow_nan=False)
    args.output.with_suffix(".json").write_text(text + "\n")
    print(text)
    for key in ("fft_step", "one_shot"):
        if report[key]["absolute_peak_error"] > 1e-4 or report[key]["snr_db"] < 60:
            raise SystemExit(
                f"Output differs from {key}. See the JSON for errors and state drift."
            )


if __name__ == "__main__":
    main()
