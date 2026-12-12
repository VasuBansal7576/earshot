"""Render an offline first-listen exercise. Verify it without the private scene inputs."""

import argparse
import csv
import json
import re
import sys
from base64 import b64decode, b64encode
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import schedule as s
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "web"), str(ROOT / "direction/conversation")]
import cases as c
import offline

SITE = ROOT / "site"
HTML = SITE / "session.html"
PLAN = ROOT / "docs/LISTENING_SESSION.md"
FORMS = s.HERE / "forms.json"
MANIFEST = c.FIELD / "session.json"
LEVEL = SITE / "audio/room/9s-0.mp3"
SCENES = {r["index"]: r for r in c.scenes().values()}
FILES = {
    "forms": FORMS,
    "items": s.HERE / "items.json",
    "method": PLAN,
    "sources": c.SCORES,
    "sample": LEVEL,
    "simulation": ROOT / "hearing/empathy_qnx.py",
    "encoder": ROOT / "hearing/build_listening_room.py",
}


def words(s):
    return re.findall("[a-z']+", s.lower().replace("’", "'"))


def references(local=False):
    forms = c.read(FORMS)
    s.verify(forms)
    assert s.design() == forms
    early = {item["utterance"] for item in c.read(c.FIELD / "phrases.json")}
    for item in s.ITEMS:
        row = SCENES[item["id"]]
        opening = item["lead"]
        assert item["utterance"] not in early
        options = item["answers"]
        assert len(set(options)) == 3

        def contains(index, text, options=options):
            return (" " + " ".join(words(options[index])) + " ") in (" " + " ".join(words(text)) + " ")

        assert contains(0, opening) and not any(contains(i, opening) for i in [1, 2])
        if not local:
            continue
        folder = c.WORLD / row["scene"]
        assert c.digest((folder / "stems/target_speech_dry.wav").read_bytes()) == row["dry"]
        info = next(
            x["source_info"]
            for x in c.read(folder / "scene.json")["sources"]
            if x["id"] == "target_speech"
        )
        source = ROOT / "world" / info["files"][0]
        assert item["utterance"] == source.stem and item["reader"] == info["speaker_name"]
        lines = next(source.parent.glob("*.trans.txt")).read_text().splitlines()
        text = next(t for t in lines if t.startswith(source.stem + " ")).split(" ", 1)[1]
        assert words(text)[: len(words(opening))] == words(opening)
        assert not any(contains(i, text) for i in [1, 2])
    return forms


def sources():
    with c.SCORES.open() as f:
        scores = {(r["scene"], r["arm"]): r for r in csv.DictReader(f)}
    assert len(scores) == 850
    return scores


def encode(folder, item, scores):
    sys.path.insert(0, str(ROOT / "hearing"))
    import build_listening_room as room

    emp = room.emp
    row = SCENES[item["id"]]
    name = row["scene"]
    mix, sr = sf.read(c.WORLD / name / "mix_binaural.wav")
    assert sr == c.RATE and c.digest(mix.astype("<f4")) == row["input"]
    calibration = emp.common.db_spl_to_rms(emp.common.REF_LEVEL_DB_SPL) / emp.common.rms(mix)
    tracks = []
    for mode in s.MODES:
        record = scores[name, mode]
        if mode == "room":
            source = mix
        else:
            source, rate = sf.read(c.finished(name, mode) / "out.wav")
            assert rate == c.RATE
        trimmed = source[int(record["delay"]) :][: c.WINDOW]
        assert c.digest(source.astype("<f4")) == record["signal"]
        assert c.digest(trimmed.astype("<f4")) == record["trimmed"]
        assert c.seed(name) == int(record["seed"]) == emp.sq.cec2_seed(name)
        np.random.seed(c.seed(name))
        tracks.append(emp.msbg_fixed_gain(trimmed, c.RATE, calibration))
    records = {}
    levels = room.group(folder, name, tracks, records)
    print(name, levels, flush=True)
    meta, audio = {}, {}
    for j, mode in enumerate(s.MODES):
        key = f"{name}-{j}"
        data = (folder / f"{key}.mp3").read_bytes()
        audio[mode] = b64encode(data).decode()
        meta[mode] = dict(**records[key], source=scores[name, mode]["trimmed"])
    return {
        "scene": name,
        "seed": c.seed(name),
        "calibration": float(calibration),
        "tracks": meta,
    }, audio


def pack():
    references(True)
    lab = sources()
    meta, audio = {}, {}
    with TemporaryDirectory() as tmp:
        for item in s.ITEMS:
            tag = str(item["id"])
            meta[tag], audio[tag] = encode(Path(tmp), item, lab)
    data = {"digests": digests(), "clips": meta}
    c.write_once(MANIFEST, data)
    return audio


def digests():
    return {name: c.digest(path.read_bytes()) for name, path in FILES.items()}


def check(audio):
    forms = references()
    data = c.read(MANIFEST)
    assert data["digests"] == digests()
    lab = sources()
    assert set(audio) == set(data["clips"]) == {str(item["id"]) for item in s.ITEMS}
    keys = set()
    for tag, tracks in audio.items():
        entry = data["clips"][tag]
        name = SCENES[int(tag)]["scene"]
        assert entry["scene"] == name and entry["seed"] == c.seed(name)
        assert np.isfinite(entry["calibration"]) and entry["calibration"] > 0
        assert set(tracks) == set(entry["tracks"]) == set(s.MODES)
        levels = []
        for mode, encoded in tracks.items():
            record = entry["tracks"][mode]
            reference = lab[name, mode]
            assert reference["profile"] == "moderate" and int(reference["delay"]) == (
                0 if mode == "room" else 174
            )
            assert record["source"] == reference["trimmed"]
            b = b64decode(encoded, validate=True)
            assert c.digest(b) == record["mp3_sha256"] and re.fullmatch(
                "[0-9a-f]{64}", record["pcm_sha256"]
            )
            keys.add(c.digest(b))
            pcm, sr = sf.read(BytesIO(b), always_2d=True)
            assert sr == c.RATE and pcm.shape == (c.WINDOW, 2) and record["samples"] == len(pcm)
            peak = np.max(abs(pcm))
            assert 0 < peak < 1 and abs(peak - record["peak"]) < 1e-4
            assert -65 < record["lufs"] < -20 and record["gain"] > 0
            assert abs(record["lufs"] - (record["source_lufs"] + 20 * np.log10(record["gain"]))) < 1
            levels.append(record["lufs"])
        assert max(levels) - min(levels) < 0.6
    assert len(keys) == 96
    clip = c.read(c.FIELD / "listening.json")["files"]["9s-0"]
    assert c.digest(LEVEL.read_bytes()) == clip["mp3_sha256"]
    return {
        "forms": forms,
        "items": s.ITEMS,
        "modes": s.MODES,
        "version": c.digest(MANIFEST.read_bytes()),
        "practice": b64encode(LEVEL.read_bytes()).decode(),
        "audio": audio,
    }


def render(payload):
    readers = [*s.ITEMS, c.read(c.FIELD / "phrases.json")[9]]
    credits = [f"{r['utterance']} · {r.get('reader', r.get('speaker'))}" for r in readers]
    ambience = [
        f"{a['title']} — {a['author']} · {a['source_url']}"
        for a in c.read(ROOT / "world/source_manifest.json")["clips"]
    ]
    parts = {
        "script": (s.HERE / "app.js").read_text(),
        "style": (s.HERE / "style.css").read_text(),
        "payload": json.dumps(
            payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).replace("<", "\\u003c"),
        "credits": escape("\n".join([*credits, "", *ambience])),
        "notices": offline.notices(),
    }
    template = (s.HERE / "index.html").read_text()
    return re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], template)


def from_page():
    text = (
        HTML.read_text()
        .split('<script id="material" type="application/json">', 1)[1]
        .split("</script>", 1)[0]
    )
    return json.loads(text)["audio"]


def main():
    if not __debug__:
        raise ValueError("Run with assertions enabled.")
    cli = argparse.ArgumentParser(description=__doc__)
    choices = cli.add_mutually_exclusive_group(required=True)
    for name in ("sources", "publish", "render", "check"):
        choices.add_argument("--" + name, action="store_true")
    args = cli.parse_args()
    if args.sources:
        references(True)
        print("24 target openings, 24 distinct readers, no overlap with the original 30 utterances.")
        return
    material = check(pack() if args.publish else from_page())
    text = render(material)
    if args.check:
        assert HTML.read_text() == text
    else:
        HTML.write_text(text)
    print("Verified four balanced forms, 96 matched tracks and their links to the recorded sources.")


if __name__ == "__main__":
    main()
