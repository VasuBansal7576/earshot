"""Monitor three time-aligned recorded conditions selected on the QNX phone.

The default recording ships in the source archive. The optional long take
retains the actual level changes of the MSBG simulation. The Live stream
never passes through this player or through the hearing-loss simulation.
"""

import argparse
import hashlib
import io
import json
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
MODES = ("normal", "loss", "loss_earshot")
SCENES = ("cafe", "street", "kitchen", "park", "home_alone", "talk_with_friend")
WAV = ("c_mix_normal", "a_unaided_msbg", "b_earshot_msbg")
URL = "http://127.0.0.1:7001/stats"


def short_take(scene, take, root=ROOT):
    """Load the same decoded audio as the public listening test."""
    base = root / "docs/evidence/field"
    index = SCENES.index(scene) + 6 * (take - 1)
    if take not in range(1, 6):
        raise ValueError("Choose a take between 1 and 5.")
    phrase = json.loads((base / "phrases.json").read_text())[index]
    if phrase["scene"] != f"scene_{index:04d}_{scene}":
        raise ValueError("Unexpected order in the public listening test.")
    files = json.loads((base / "listening.json").read_text())["files"]
    tracks = []
    for label in (f"{index}-0", f"{index}s-0", f"{index}s-1"):
        blob = (root / "site/audio/room" / f"{label}.mp3").read_bytes()
        if hashlib.sha256(blob).hexdigest() != files[label]["mp3_sha256"]:
            raise ValueError(f"Audio verification failed for {label}")
        audio, rate = sf.read(io.BytesIO(blob), dtype="float32")
        if rate != 16_000 or audio.shape != (95_826, 2):
            raise ValueError(f"Unexpected listening sample {label}")
        tracks.append(audio)
    return tracks, rate, phrase["question"]


def long_take(scene):
    base = ROOT / "hearing/out/field/empathy" / scene
    if not base.is_dir():
        raise SystemExit("For a 30 s recording, run make empathy after the QNX hearing trial.")
    tracks = []
    for name in WAV:
        audio, rate = sf.read(base / (name + ".wav"), dtype="float32")
        if rate != 44_100 or audio.shape != (30 * rate, 2):
            raise ValueError(f"Invalid long comparison {name}")
        tracks.append(audio)
    return tracks, rate, "One shared gain preserves the changes in level."


class Comparison:
    def __init__(self, scene, take=1, *, long=False):
        if scene not in SCENES:
            raise ValueError("Choose a demo scene.")
        tracks, self.rate, self.prompt = long_take(scene) if long else short_take(scene, take)
        x = np.stack(tracks)
        if not np.isfinite(x).all() or np.min(np.max(np.abs(x), axis=1)) <= 0:
            raise ValueError("Empty or damaged comparison audio")
        x *= min(0.4, 0.18 / np.max(np.abs(x)))
        edge = round(0.006 * self.rate)
        ramp = np.linspace(0, 1, edge, dtype=np.float32)[None, :, None]
        x[:, :edge] *= ramp
        x[:, -edge:] *= ramp[:, ::-1]
        self.x = x
        self.pos = 0
        self.mode = self.previous = 0

    def render(self, out):
        n = len(out)
        idx = np.arange(self.pos, self.pos + n) % self.x.shape[1]
        new = self.mode
        out[:] = self.x[new, idx]
        if new != self.previous:
            fade = np.linspace(0, 1, n, dtype=np.float32)[:, None]
            out[:] = fade * out + (1 - fade) * self.x[self.previous, idx]
            self.previous = new
        self.pos = (self.pos + n) % self.x.shape[1]

    def sync(self):
        with urllib.request.urlopen(URL, timeout=1) as response:
            self.mode = MODES.index(json.load(response)["empathy"])


def check(c):
    out = np.empty((512, 2), np.float32)
    for i in (1, 0, 2, 1, 2, 0):
        c.pos = c.x.shape[1] - 257
        prev = c.mode
        c.mode = i
        c.render(out)
        np.testing.assert_array_equal(out[0], c.x[prev, -257])
        np.testing.assert_array_equal(out[-1], c.x[i, 254])
        if np.max(np.abs(out)) > 0.180001 or c.pos != 255:
            raise RuntimeError("Invalid boundary while switching tracks")
        c.render(out)
        np.testing.assert_array_equal(out, c.x[i, 255:767])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene", default="cafe", choices=SCENES)
    version = p.add_mutually_exclusive_group()
    version.add_argument("--long", action="store_true")
    version.add_argument("--take", default=1, type=int, choices=range(1, 6))
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="Verify all comparisons without playback")
    action.add_argument("--play", action="store_true", help="Follow the QNX Fit tab on this Mac")
    args = p.parse_args()
    if args.check:
        for scene in SCENES:
            for take in range(1, 2 if args.long else 6):
                check(Comparison(scene, take, long=args.long))
        print("PASS transitions across loop boundaries for all", 6 if args.long else 30, "takes")
        return

    import sounddevice as sd

    c = Comparison(args.scene, args.take, long=args.long)
    c.sync()
    c.previous = c.mode
    print("Recorded QNX scene · moderate MSBG simulation · use the Fit tab. Ctrl+C stops playback.")
    print("Start with the volume low.", c.prompt, flush=True)
    try:
        with sd.OutputStream(
            samplerate=c.rate,
            channels=2,
            blocksize=round(0.012 * c.rate),
            callback=lambda out, *_: c.render(out),
        ):
            while True:
                sd.sleep(100)
                c.sync()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
