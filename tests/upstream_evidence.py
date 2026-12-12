"""Check the provenance and pass criteria in the optional host export example."""

import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELD = ROOT / "docs/evidence/field"
REQUIRED = {
    "models/common.py",
    "contributions/prepare.py",
    "contributions/onnx_stream/export.py",
    "contributions/onnx_stream/README.md",
}
LABELS = {"small": [17], "big": [17], "big5": [0, 2, 8, 16, 17], "big20": list(range(20))}


def verify():
    record = json.loads((FIELD / "onnx_example.json").read_text())
    sources = record["source_sha256"]
    assert set(sources) == REQUIRED
    for name, sha in sources.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == sha, name
    assert record["upstream"] == "135eaeb99834f92ff3afb6e58843f0f564ef2105"
    assert re.fullmatch(r"[a-f0-9]{64}", record["patch_sha256"])
    assert record["cases"].keys() == LABELS.keys()
    pins = json.loads((ROOT / "models/app_inputs.json").read_text())
    parity = {r["model"]: r["state_floats"] for r in json.loads((FIELD / "parity.json").read_text())}
    for name, labels in LABELS.items():
        report = record["cases"][name]
        assert report["reset_matches"] is True and report["steps_including_flush"] == 501
        assert report["samples_per_ear"] == 47983
        assert report["outputs"] == len(labels) and report["active_labels"] == labels
        assert math.isfinite(report["maximum_state_drift"]) and report["maximum_state_drift"] >= 0
        assert report["state_floats"] > 0
        checkpoint = "best" if name == "big20" else "last"
        assert report["checkpoint"] == checkpoint
        assert report["config_sha256"] == pins[f"{name}/config.json"]
        assert report["checkpoint_sha256"] == pins[f"{name}/checkpoints/{checkpoint}.pt"]
        if name in parity:
            assert report["state_floats"] == parity[name]
        for field in ("checkpoint_sha256", "graph_sha256", "config_sha256"):
            assert re.fullmatch(r"[a-f0-9]{64}", report[field])
        for path in ("fft_step", "one_shot"):
            err = report[path]["absolute_peak_error"]
            snr = report[path]["snr_db"]
            assert 0 <= err <= 1e-4 and math.isfinite(snr) and snr >= 60
    print(
        "PASS host ONNX example. Source, four reports, reset and thresholds checked. No new inference."
    )


if __name__ == "__main__":
    verify()
