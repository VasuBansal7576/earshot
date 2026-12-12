"""Build a 975 ms waveform-to-score ONNX graph from Google's YAMNet weights.

This independent converter follows the public layer and signal-processing
specification in the TensorFlow Models repository. Export is for local use.
"""

import h5py
import numpy as np
import onnx
from collection import OUT, fs, lock, save
from onnx import TensorProto, helper, numpy_helper
from weights import ASSETS, FILES, REV, verify

PATH = OUT / "yamnet.onnx"


class Graph:
    def __init__(self):
        self.nodes = []
        self.constants = []
        self.used = set()

    def constant(self, name, x):
        self.constants.append(numpy_helper.from_array(np.ascontiguousarray(x), name))
        return name

    def op(self, kind, name, *inputs, **attributes):
        self.nodes.append(helper.make_node(kind, list(inputs), [name], name=name, **attributes))
        return name

    def features(self):
        # Linear Fourier transform of a 400-sample, periodic Hann window.
        # The 512-point transform has 257 non-redundant bins.
        t = np.arange(400)
        phi = (2 * np.pi / 512.0) * np.outer(np.arange(257), t)
        hann = 0.5 - 0.5 * np.cos((2 * np.pi / 400.0) * t)
        basis = np.vstack([np.cos(phi), -np.sin(phi)]) * hann
        spectrum = self.op(
            "Conv",
            "spectrum",
            "wave",
            self.constant("basis", basis[:, None, :].astype("f4")),
            strides=[160],
        )
        pairs = self.op(
            "Reshape", "pairs", spectrum, self.constant("pair_dim", np.array([1, 2, 257, 96], "i8"))
        )
        square = self.op("Mul", "square", pairs, pairs)
        power = self.op(
            "ReduceSum", "power", square, self.constant("channel", np.array([1], "i8")), keepdims=0
        )
        mag = self.op("Sqrt", "magnitude", power)
        frames = self.op("Transpose", "frames", mag, perm=[0, 2, 1])
        # HTK spacing and triangular slopes on the mel axis. No power
        # squaring at the filter bank, and no area normalization.
        edges = np.linspace(np.log1p(125 / 700), np.log1p(7500 / 700), 66)
        hz = np.arange(257) * 16000 / 512
        position = np.log1p(hz / 700)[:, None]
        rising = (position - edges[:-2]) / (edges[1:-1] - edges[:-2])
        falling = (edges[2:] - position) / (edges[2:] - edges[1:-1])
        filters = np.maximum(0, np.minimum(rising, falling)).astype("f4")
        mel = self.op("MatMul", "mel", frames, self.constant("triangles", filters))
        shifted = self.op("Add", "positive", mel, self.constant("offset", np.array([0.001], "f4")))
        log = self.op("Log", "bands", shifted)
        return self.op("Unsqueeze", "image", log, "channel")

    def value(self, h5, name):
        assert name not in self.used
        self.used.add(name)
        x = np.asarray(h5[name], dtype="f4")
        assert np.isfinite(x).all()
        return x

    def block(self, h5, incoming, name, stride):
        depth = name.endswith("/depthwise_conv")
        key = "depthwise_kernel" if depth else "kernel"
        kernel = self.value(h5, f"{name}/{name}/{key}:0")
        # TF depthwise is HWIM. ORT uses a grouped convolution in OIHW.
        k = kernel.transpose(2, 3, 0, 1) if depth else kernel.transpose(3, 2, 0, 1)
        out_ch = k.shape[0]
        assert k.shape[-1] == k.shape[-2] and (not depth or k.shape[1] == 1)
        p = k.shape[-1] // 2
        b = 0 if stride == 2 else p
        x = self.op(
            "Conv",
            name,
            incoming,
            self.constant(name + "/weights", k),
            strides=[stride, stride],
            group=out_ch if depth else 1,
            pads=[b, b, p, p],
        )
        stats = [
            self.constant(f"{name}/{tag}", self.value(h5, f"{name}/bn/{name}/bn/{tag}:0"))
            for tag in ("beta", "moving_mean", "moving_variance")
        ]
        normalized = self.op(
            "BatchNormalization",
            name + "/bn",
            x,
            self.constant(name + "/unit", np.ones(out_ch, "f4")),
            *stats,
            epsilon=1e-4,
        )
        return self.op("Relu", name + "/relu", normalized)

    def build(self, h5):
        x = self.block(h5, self.features(), "layer1/conv", 2)
        for i in range(2, 15):
            x = self.block(h5, x, f"layer{i}/depthwise_conv", 2 if i in (3, 5, 7, 13) else 1)
            x = self.block(h5, x, f"layer{i}/pointwise_conv", 1)
        avg = self.op("GlobalAveragePool", "spatial_mean", x)
        embedding = self.op("Flatten", "embedding", avg)
        logits = self.op(
            "Gemm",
            "logits",
            embedding,
            self.constant("head", self.value(h5, "logits/logits/kernel:0")),
            self.constant("bias", self.value(h5, "logits/logits/bias:0")),
        )
        self.op("Sigmoid", "scores", logits)
        datasets = []

        def track(name, obj):
            if isinstance(obj, h5py.Dataset):
                datasets.append(name)

        h5.visititems(track)
        assert len(datasets) == 110 and self.used == set(datasets)
        field = helper.make_tensor_value_info
        graph = helper.make_graph(
            self.nodes,
            "YAMNet.975ms",
            [field("wave", TensorProto.FLOAT, [1, 1, 15600])],
            [
                field("scores", TensorProto.FLOAT, [1, 521]),
                field("bands", TensorProto.FLOAT, [1, 96, 64]),
            ],
            initializer=self.constants,
        )
        model = helper.make_model(
            graph, producer_name="Earshot", ir_version=9, opset_imports=[helper.make_opsetid("", 17)]
        )
        onnx.checker.check_model(model, full_check=True)
        return model.SerializeToString(deterministic=True)


def export():
    labels = verify()
    with h5py.File(ASSETS / "yamnet.h5", "r") as data:
        raw = Graph().build(data)
    save(PATH, raw)
    receipt = {
        "source": REV,
        "onnx": onnx.__version__,
        "h5py": h5py.__version__,
        "numpy": np.__version__,
        "labels": labels,
        "weights_sha256": FILES["yamnet.h5"][1],
        "map_sha256": FILES["classes.csv"][1],
        "length": len(raw),
        "sha256": fs.sha(raw),
    }
    lock(OUT / "export.json", receipt)
    print(receipt)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    export()
