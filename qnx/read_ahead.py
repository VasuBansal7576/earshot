"""One small preregistered comparison of transport windows for file scoring."""

import csv
import subprocess
import sys
from pathlib import Path

import hearing_trial as h
import numpy as np
import soundfile as sf
from dev_ports import DEV, INTERACTIVE

ORDER = (4, 10, 10, 4, 10, 4, 4, 10)
WORK = h.ROOT / "out/window-test"
N = 5000
KEYS = ("preset", "g_voice_db", "g_rest_db", "gains", "profile", "tracks", "horn", "empathy")


def record(folder, window, source):
    before = h.configure("moderate", "cafe")
    folder.mkdir()
    with (folder / "bridge.log").open("w") as log:
        subprocess.run(
            [
                sys.executable,
                h.ROOT / "bridge/earshot_world.py",
                "--wav",
                source,
                "--seconds",
                "30",
                "--capture",
                folder,
                "--no-play",
                "--in-flight",
                str(window),
            ],
            check=True,
            timeout=55,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    after = h.ready()
    assert after["source_sessions"] == before["source_sessions"] + 1
    assert after["source_blocks"] == before["source_blocks"] + N
    for name in (
        *KEYS,
        "ai_pid",
        "small_pid",
        "action_serial",
        "trace_lost",
        "invalid_input",
        "tx_drops",
    ):
        assert before[name] == after[name]
    records, series = h.trace(before, after, N)
    h.save(folder / "trace.json", records)
    summary = h.read(folder / "summary.json")
    assert summary["packet_window"] == window and summary["received"] == N == summary["sent"]
    assert not any(
        summary[k] for k in ("playback_enabled", "mic", "silent_blocks", "seq_errors", "error")
    )
    x, r = sf.read(source, dtype="float32")
    sent, r1 = sf.read(folder / "in.wav", dtype="float32")
    y, r2 = sf.read(folder / "out.wav", dtype="float32")
    assert r == r1 == r2 == 16000 and x.shape == y.shape == (N * 96, 2) and np.array_equal(x, sent)
    peaks = abs(y.reshape(N, -1)).max(axis=1)
    assert np.isfinite(peaks).all() and peaks.max() <= 10 ** (-6 / 20)
    assert np.allclose(peaks, [s["peak"] for s in series], rtol=1e-5, atol=1e-8)
    assert sum(s["ladder"] == 2 for s in series) > 0
    with (folder / "timing.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert [int(i["seq"]) for i in rows] == list(range(N))
    dt = np.array([[int(v[k]) for k in ["host_send_ns", "host_receive_ns"]] for v in rows], dtype="<i8")
    guest = np.array([[v["seq"], v["host_repeat"], v["finish_ns"]] for v in records], dtype="<i8")
    receipt = {
        "packets": window,
        "input": h.sha(x),
        "output": h.sha(y),
        "held": [int(v[0]) for v in guest if v[1] and v[0] < N - 1],
        "trailing": sum(int(v[1]) for v in guest if v[0] == N - 1),
        "host_gaps": int(np.sum(np.diff(dt[:, 1]) > 12_000_000)),
        "guest_gaps": int(np.sum(np.diff(guest[:, 2]) > 12_000_000)),
        "round_trip_median_ms": float(np.median(dt[:, 1] - dt[:, 0]) / 1e6),
        "big": sum(v["ladder"] == 2 for v in series),
    }
    h.save(folder / "receipt.json", receipt)
    print(
        folder.name,
        window,
        len(receipt["held"]),
        "held,",
        receipt["round_trip_median_ms"],
        "ms",
        flush=True,
    )
    return receipt


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", action="store_true")
    mode.add_argument(
        "--interrupted",
        type=Path,
        help="Also repeat on the untrimmed kitchen from the interrupted build",
    )
    options = parser.parse_args()
    if not __debug__ or DEV != INTERACTIVE:
        raise SystemExit("Use the idle development guest with assertions enabled.")
    source = h.WORLD / "kitchen/mix_binaural.wav"
    if options.interrupted:
        assert options.interrupted.resolve().parent == h.ROOT / "out"
        source = options.interrupted.resolve() / "world/out/kitchen/mix_binaural.wav"
        sound, rate = sf.read(source, dtype="float32")
        assert (
            rate == 16000
            and h.sha(sound) == "c3d3127c726d584de5dc12b0e2e0e7df764b2eacb1691803cf5212f674a699c5"
        )
        WORK = h.ROOT / "out/window-test-untrimmed"
    before = h.ready()
    assert before["preset"] == "cafe" and before["profile"] == "normal" and not before["tracks"]
    WORK.mkdir(exist_ok=False)
    with h.audio_network():
        try:
            records = [record(WORK / str(i + 1), w, source) for i, w in enumerate(ORDER)]
            h.save(WORK / "records.json", records)
        finally:
            after = h.configure("normal", "cafe")
            assert all(before[k] == after[k] for k in KEYS)
