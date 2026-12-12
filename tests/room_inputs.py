"""Check the source ledger without audio. Optionally regenerate locally from the pinned previews."""

import argparse
import copy
import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world"))
import bootstrap as b
import recipes


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Accepted a changed scene or preview")


def controls():
    assert set(b.META["decoded"]) == {r["id"] for r in b.META["clips"]}
    assert sum(item["frames"] == 90 * 16000 for item in b.META["decoded"].values()) == 4
    for r in b.META["clips"]:
        assert round(b.META["decoded"][r["id"]]["frames"] / 16000, 2) == r["duration_s"]
    rows = [json.loads(s) for s in gzip.decompress(recipes.ROWS.read_bytes()).splitlines()]
    assert recipes.verify_inputs(rows)["wav_files"] == 1524
    for key in ("mix_binaural.wav", "stems/target_speech_dry.wav", "stems/target_speech.wav"):
        damaged = copy.deepcopy(rows)
        assert key in damaged[0]["wav_sha256"]
        damaged[0]["wav_sha256"][key] = "0" * 64
        reject(lambda damaged=damaged: recipes.verify_inputs(damaged))
    reject(lambda: recipes.verify_inputs(rows[1:]))
    with tempfile.TemporaryDirectory() as d:
        source = Path(d) / "preview.mp3"
        dest = Path(d) / "preview.wav"
        pcm = b"\x03\x00" * 8
        example = {"frames": 8, "pcm_s16le": hashlib.sha256(pcm).hexdigest()}
        with (
            patch.dict(b.META["decoded"], {"sample": example}),
            patch.object(subprocess, "check_output", return_value=pcm) as run,
        ):
            b.preview(source, dest, "sample")
            command = run.call_args.args[0]
            assert command[command.index("-t") + 1] == "90"
            b.preview(source, dest, "sample")
            run.assert_called_once()
            with wave.open(str(dest), "rb") as f:
                assert f.readframes(8) == pcm
            for damaged in (pcm + b"\x00\x00", bytes(16)):
                with wave.open(str(dest), "wb") as f:
                    f.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                    f.writeframes(damaged)
                before = dest.read_bytes()
                reject(lambda: b.preview(source, dest, "sample"))
                assert before == dest.read_bytes()
    print("PASS preview duration, preserved wrong files, changed mix, dry reference and stem rejection")


def regenerate():
    with tempfile.TemporaryDirectory(prefix="earshot-rebuild-") as directory:
        temp = Path(directory)
        dest = temp / "world"
        samples = dest / "assets"
        (samples / "freesound").mkdir(parents=True)
        for file in b.ROOT.glob("*.py"):
            shutil.copyfile(file, dest / file.name)
        shutil.copyfile(b.ROOT / "source_manifest.json", dest / "source_manifest.json")
        shutil.copytree(b.ASSETS / "cipic", samples / "cipic")
        (samples / "librispeech").symlink_to(b.ASSETS / "librispeech")
        (samples / "freesound_manifest.json").write_text(json.dumps(b.META["clips"]))
        for r in b.META["clips"]:
            source = (b.ROOT / r["file"]).with_suffix(".mp3")
            assert b.digest(source) == b.META["sha256"][source.relative_to(b.ROOT).as_posix()]
            b.preview(source, dest / r["file"], r["id"])
        print("PASS all 12 MP3 previews decoded from scratch", flush=True)
        p = [sys.executable, "-B"]
        subprocess.run(
            p
            + [
                "scenes.py",
                "--demo",
                "--eval-count",
                "200",
                "--seed",
                "42",
                "--target-speech-dbfs",
                "-21.0",
            ],
            cwd=dest,
            check=True,
        )
        subprocess.run(p + ["recipes.py", "--verify-inputs"], cwd=dest, check=True)
        with patch.object(recipes, "WORLD", dest):
            rows = [json.loads(s) for s in gzip.decompress(recipes.ROWS.read_bytes()).splitlines()]
            for a, r in zip(recipes.gather(), rows, strict=True):
                assert a == r, r["scene"]["scene_id"]
        print("PASS 206 rebuilt rooms, all recipes, 1,524 matched WAV files, no stored mix used.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--regenerate", action="store_true")
    args = p.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions.")
    controls()
    if args.regenerate:
        regenerate()
