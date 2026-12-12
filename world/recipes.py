"""Public provenance for all six long demonstrations and 200 short evaluation scenes."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path

import soundfile as sf

WORLD = Path(__file__).resolve().parent
FIELD = WORLD.parent / "docs/evidence/field"
ROWS = FIELD / "scenes.jsonl.gz"
INDEX = FIELD / "scenes.csv"
RECIPES = ("cafe", "street", "kitchen", "park", "home_alone", "talk_with_friend")
HEADS = ("subject_003", "subject_021", "subject_165")


def inputs():
    for i, scene in enumerate(RECIPES):
        yield scene, scene, 42 + 101 * i, "subject_021", 30
    for i in range(200):
        scene = RECIPES[i % 6]
        yield f"scene_{i:04d}_{scene}", scene, 10_000 + i, HEADS[i % 3], 6


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def filenames(scene):
    files = [scene["mix_file"], scene["target_dry_stem"]]
    files.extend(s["stem_file"] for s in scene["sources"])
    assert files[:2] == ["mix_binaural.wav", "stems/target_speech_dry.wav"]
    assert len(files) == len(set(files))
    assert all(re.fullmatch(r"stems/[a-zA-Z0-9_]+\.wav", k) for k in files[2:])
    return files


def gather():
    for sid, _, _, _, seconds in inputs():
        folder = WORLD / "out" / ("eval" if seconds == 6 else "") / sid
        meta = read(folder / "scene.json")
        paths = filenames(meta)
        audio, rate = sf.read(folder / paths[0], dtype="float32", always_2d=True)
        assert rate == 16_000 and audio.shape == (seconds * rate, 2)
        yield {
            "scene": meta,
            "input_pcm_sha256": sha(audio.astype("<f4", copy=False).tobytes()),
            "wav_sha256": {key: sha((folder / key).read_bytes()) for key in paths},
        }


def plain(rows):
    return "".join(json.dumps(r, allow_nan=False, separators=(",", ":")) + "\n" for r in rows).encode()


def summary(rows):
    output = io.StringIO()
    table = csv.writer(output, lineterminator="\n")
    table.writerow(
        ["scene", "recipe", "seed", "head", "seconds", "sources", "input_pcm_sha256", "dry_sha256"]
    )
    for row in rows:
        a = row["scene"]
        table.writerow(
            [
                a["scene_id"],
                a["recipe"],
                a["seed"],
                a["hrtf"]["subject"],
                int(a["duration_s"]),
                len(a["sources"]),
                row["input_pcm_sha256"],
                row["wav_sha256"][a["target_dry_stem"]],
            ]
        )
    return output.getvalue()


def verify_inputs(rows):
    """Check frozen input identities only. No QNX result is needed for this comparison."""
    actual = {r["scene"]["scene_id"]: [r["input_pcm_sha256"], r["wav_sha256"]] for r in rows}
    data = json.dumps(actual, sort_keys=True, separators=(",", ":")).encode()
    measured = {"scenes": len(actual), "wav_files": sum(len(v[1]) for v in actual.values()), "sha256": sha(data)}
    if len(rows) != 206 or measured != read(WORLD / "source_manifest.json")["room_hashes"]:
        raise ValueError(f"Generated audio differs from the original room set. Preserved files. Got {measured}")
    return measured


def check(rows):
    verify_inputs(rows)
    source = read(WORLD / "source_manifest.json")
    clips = {row["id"]: row for row in source["clips"]}
    pairs = {}
    kinds = Counter()
    for record, design in zip(rows, inputs(), strict=True):
        scene = record["scene"]
        assert design == (
            scene["scene_id"],
            scene["recipe"],
            scene["seed"],
            scene["hrtf"]["subject"],
            scene["duration_s"],
        )
        assert scene["hrtf"]["file"] in source["sha256"]
        assert scene["channels"] == 2 and scene["sample_rate"] == 16_000
        assert scene["target_speech_dbfs"] == -21 and scene["sources"]
        paths = filenames(scene)
        hashes = record["wav_sha256"]
        assert set(hashes) == set(paths)
        pair = record["input_pcm_sha256"], hashes[scene["target_dry_stem"]]
        assert all(re.fullmatch("[a-f0-9]{64}", d) for d in (pair[0], *hashes.values()))
        pairs[scene["scene_id"]] = pair
        for stem in scene["sources"]:
            info = stem["source_info"]
            kind = info["source_type"]
            kinds[kind] += 1
            assert info["attribution"] and info["license"]
            if kind in ("librispeech", "librispeech_babble"):
                assert info["license"] == "CC BY 4.0" and info["files"]
                assert all(
                    re.fullmatch(r"assets/librispeech/LibriSpeech/test-clean/\d+/\d+/[\d-]+\.flac", p)
                    for p in info["files"]
                )
            elif kind == "freesound_cc0":
                c = clips[info["clip_id"]]
                assert all(c[k] == info[k] for k in ("file", "title", "author", "source_url"))
                assert info["license"].startswith("CC0")
            else:
                assert kind == "synthesized" and info["generator"]
    assert len({p[0] for p in pairs.values()}) == len(pairs) == 206
    joined = set()
    for item in read(FIELD / "profile_captures.json")["records"]:
        sid = item["scene"]
        if sid != "_calibration":
            assert pairs[sid] == (item["input_pcm_sha256"], item["dry_sha256"])
            joined.add(sid)
    assert len(joined) == 36
    print("PASS 206 recipes and 36 matched guest sources. Source counts", dict(kinds))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--record", action="store_true", help="Create reports from locally generated mixes"
    )
    mode.add_argument("--check", action="store_true", help="Replay the public evidence only")
    mode.add_argument("--verify-inputs", action="store_true", help="Check all generated mixes and stems before scoring")
    mode.add_argument("--compare", action="store_true", help="Also compare every local stem and mix")
    a = p.parse_args()
    if not __debug__:
        raise RuntimeError("Enable assertions for the evidence checks")
    if a.verify_inputs:
        receipt = verify_inputs(list(gather()))
        path = WORLD / "out/input_proof.json"
        if path.exists():
            if read(path) != receipt:
                raise ValueError("Preserved mismatching room identity")
        else:
            with path.open("x") as f:
                f.write(json.dumps(receipt, indent=2) + "\n")
        print("PASS fresh audio identities", receipt)
    elif a.record:
        if ROWS.exists() or INDEX.exists():
            raise FileExistsError("Use --compare for existing results")
        rows = list(gather())
        check(rows)
        ROWS.write_bytes(gzip.compress(plain(rows), compresslevel=6, mtime=0))
        INDEX.write_text(summary(rows))
    else:
        rows = [json.loads(line) for line in gzip.decompress(ROWS.read_bytes()).splitlines()]
        check(rows)
        assert summary(rows) == INDEX.read_text()
        if a.compare:
            for actual, expected in zip(gather(), rows, strict=True):
                assert actual == expected, actual["scene"]["scene_id"]
            print("PASS every local mix, dry reference and stem matches")


if __name__ == "__main__":
    main()
