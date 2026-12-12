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


def scoring():
    # Legacy episodes have no window key. New records must use the series
    # window all the way through to the recording summary and the scorer.
    for window in (None, 4, 10):
        label = {} if window is None else {"packet_window": window}
        accepted = dict(label, midstream_repeats=0)
        rejected = dict(label, midstream_repeats=1)
        capture = dict(label, records=[accepted] * 81, excluded=[rejected])
        jobs = [("park", "mild", True)] * 81
        with patch.object(h, "jobs", return_value=jobs), patch.object(
            h, "validate", return_value=accepted
        ) as validate:
            h.validate_set(capture)
            assert len(validate.call_args_list) == 81
            assert all(c.kwargs["window"] == (window or 4) for c in validate.call_args_list)
        wrong = 4 if window == 10 else 10
        for problem in (
            dict(capture, packet_window=5),
            dict(capture, packet_window=float(window or 4)),
            dict(capture, records=[dict(accepted, packet_window=wrong)] + [accepted] * 80),
            dict(capture, excluded=[dict(rejected, packet_window=wrong)]),
            dict(capture, records=[]),
        ):
            reject_error(AssertionError, lambda: h.validate_set(problem))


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
    scoring()
    clocks()
    print("PASS legacy and ten-packet scoring, mixed-window rejection, transport occupancy, exclusion accounting, saved third failure and no fourth take")
