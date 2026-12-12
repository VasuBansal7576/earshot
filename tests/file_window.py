"""Exercise transport accounting and the original no-repeats rule for offline QNX hearing tests."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "qnx"))
import hearing_trial as h
import window_results as w


def reject_error(kind, func):
    try:
        func()
    except kind:
        return
    raise AssertionError("Expected a refusal")


def policy():
    with TemporaryDirectory() as d, patch.object(h, "D", Path(d)):
        seq = iter([1, 2, 1])

        def session(scene, profile, ai, window):
            assert window == 10
            path = h.paths(scene, profile, ai)[0]
            path.mkdir(parents=True)
            row = {"packet_window": window, "midstream_repeats": next(seq)}
            (path / "meta.json").write_text(json.dumps(row))
            return row

        with patch.object(h, "capture", session):
            reject_error(RuntimeError, lambda: h.aligned_trial("kitchen", "moderate", True, 10))
        assert len(list(Path(d).rglob("meta.json"))) == 3
        # Changing transport in the middle of a series must not clear a bad result.
        reject_error(AssertionError, lambda: h.aligned_trial("kitchen", "moderate", True, 4))
        with patch.object(h, "capture", side_effect=AssertionError("fourth trial")) as submit:
            reject_error(RuntimeError, lambda: h.aligned_trial("kitchen", "moderate", True, 10))
            assert not submit.called
    with TemporaryDirectory() as d, patch.object(h, "D", Path(d)):
        seq = iter([1, 0])
        with patch.object(h, "capture", session):
            result = h.aligned_trial("kitchen", "moderate", True, 10)
        assert not result["midstream_repeats"] and len(list(Path(d).rglob("meta.json"))) == 2


def clocks():
    elapsed = 6_000_000
    d = {
        "host": [elapsed] * (w.N - 1),
        "rtt": [elapsed * 10] * w.N,
        "guest": [elapsed] * (w.N + 2),
        "holds": [127, 128, w.N + 2],
        "big": w.N,
    }
    result = w.unpack(d, 10)
    assert result["held"] == [126, 126] and result["trailing"] == 1
    reject_error(AssertionError, lambda: w.unpack(d, 4))
    reject_error(AssertionError, lambda: w.unpack(dict(d, holds=[127, 127, w.N + 2]), 10))
    reject_error(AssertionError, lambda: w.unpack(dict(d, rtt=d["rtt"][:-1]), 10))


if __name__ == "__main__":
    policy()
    clocks()
    print("PASS transport occupancy, exclusion accounting, saved third failure and no fourth take")
