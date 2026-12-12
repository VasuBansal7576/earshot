"""Audit the ten synchronized versions and two independent guest timelines per filter."""

import argparse
import csv
import io
import zipfile

import conversation as demo
import conversation_trace as trace
import numpy as np
import report_control as study
import soundfile as sf
import subtract as sub

c = demo.c
SITE = demo.SITE
INDEX = SITE / "listen/passing.json"
AUDIO = SITE / "audio/passing"
LOGS = sub.PUBLIC / "traces.zip"
TAGS = ("with", "without")


def selection(summary):
    selected = {}
    choices = sub.cases()
    for recipe in c.TARGET:
        name = next(k for k, (v, _) in choices.items() if v["recipe"] == recipe)
        selected[name] = ["first"]
    summary = summary["groups"]["all"]["without"]["combined_minus"]["speech"]
    for reason in ("highest", "lowest"):
        selected.setdefault(summary[reason], []).append(reason)
    return selected


def scores(path):
    with path.open() as f:
        return {(e["scene"], e["arm"]): e for e in csv.DictReader(f)}


def pairs(summary):
    selected = selection(summary)
    result = []
    tables = {tag: scores(path) for tag, path in zip(TAGS, (c.SCORES, study.SCORES), strict=True)}
    names = sub.cases()
    observations = {}
    for tag, path in zip(TAGS, (c.CAPTURES, study.CAPTURES), strict=True):
        observations[tag] = {
            row["scene"]: {t["arm"]: t for t in row["takes"]} for row in demo.results.lines(path)
        }
    for name, (meta, _) in names.items():
        row = {
            "scene": name,
            "id": meta["index"],
            "recipe": meta["recipe"],
            "why": selected.get(name, []),
        }
        for tag in TAGS:
            takes = observations[tag][name]
            row[tag] = {
                "scores": {key: float(tables[tag][name, key]["haspi"]) for key in c.ALL},
                "restored": {key: takes[key]["warnings"] + takes[key]["missing"] for key in c.ARMS},
            }
        result.append(row)
    return result, observations, tables


def name_for(scene, tag):
    return scene if tag == "with" else sub.tag(scene)


def samples(row, tag, arm, table):
    scene = row["scene"]
    if arm == "room" and tag == "without":
        x = sub.input_pair(scene)[0]
    else:
        path = (
            (c.WORLD / scene / "mix_binaural.wav")
            if arm == "room"
            else c.finished(name_for(scene, tag), arm) / "out.wav"
        )
        x, sr = sf.read(path, dtype="float32")
        assert sr == c.RATE
    info = table[scene, arm]
    assert c.digest(x) == info["signal"] and x.shape == (c.FRAMES, 2)
    trimmed = x[int(info["delay"]) :][: c.WINDOW]
    assert trimmed.shape == (c.WINDOW, 2) and c.digest(trimmed) == info["trimmed"]
    return trimmed


def path(row, tag, key):
    return AUDIO / f"{row['id']:04d}-{tag}-{key}.flac"


def encode(row, tables):
    tracks = {(tag, k): samples(row, tag, k, tables[tag]) for tag in TAGS for k in c.ALL}
    level = min(0.06, *[demo.level(x) * 0.49 / float(abs(x).max()) for x in tracks.values()])
    # Reuse existing recordings if their common level is safe on all ten tracks.
    existing = next((r for r in c.read(demo.INDEX)["clips"] if r["scene"] == row["scene"]), None)
    if existing and existing["rms"] <= level:
        level = existing["rms"]
    else:
        existing = None
    files = {t: {} for t in TAGS}
    for (tag, k), x in tracks.items():
        gain = level / demo.level(x)
        y = x.astype("d") * gain
        dest = SITE / existing["files"][k]["path"] if existing and tag == "with" else path(row, tag, k)
        if not dest.exists():
            sf.write(dest, y, c.RATE, subtype="PCM_24")
        actual, sr = sf.read(dest)
        assert sr == c.RATE and actual.shape == y.shape and abs(y - actual).max() < 1.3e-7
        files[tag][k] = {
            "path": str(dest.relative_to(SITE)),
            "sha256": c.digest(dest.read_bytes()),
            "bytes": dest.stat().st_size,
            "gain": gain,
            "pcm": c.digest(x),
        }
    return {"rms": level, "tracks": files}


def records(rows, takes):
    for row in rows:
        if row["why"]:
            for tag in TAGS:
                for key in c.ARMS:
                    item = takes[tag][row["scene"]][key]
                    assert item["scene"] == name_for(row["scene"], tag) and item["arm"] == key
                    yield f"{row['id']}-{tag}-{key}.jsonl.gz", row, tag, item


def readings(rows, takes, replays):
    with zipfile.ZipFile(LOGS) as z:
        assert z.namelist() == [name for name, *_ in records(rows, takes)]
        timing = {}
        for name, row, tag, take in records(rows, takes):
            info = z.getinfo(name)
            assert info.compress_type == zipfile.ZIP_STORED and info.file_size < 256 * 1024
            clip = replays[str(row["id"])]
            spans = trace.analyze(take, {"files": clip["tracks"][tag]}, z.read(name))
            timing.setdefault(str(row["id"]), {}).setdefault(tag, {})[take["arm"]] = spans
    return timing


def overview(summary, rows):
    def compact(entry):
        views = {}
        for tag in TAGS:
            item = entry[tag]
            views[tag] = {
                m: (item["combined_minus"]["speech"] if m == "combined" else item["front_minus_speech"])
                for m in study.METHODS
            }
        return {**views, "changes": entry["paired_changes"]}

    return {
        "frames": c.WINDOW,
        "source": c.digest(study.SUMMARY.read_bytes()),
        "traces": c.digest(LOGS.read_bytes()),
        "rooms": rows,
        "groups": {k: compact(g) for k, g in summary["groups"].items()},
    }


def publish(summary):
    rows, takes, tables = pairs(summary)
    AUDIO.mkdir(exist_ok=True, parents=True)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as z:
        for name, _, _, take in records(rows, takes):
            data = (c.finished(take["scene"], take["arm"]) / "trace.jsonl.gz").read_bytes()
            assert c.digest(data) == take["trace"]
            z.writestr(zipfile.ZipInfo(name), data)
    c.write_once(LOGS, out.getvalue())
    files = {str(r["id"]): encode(r, tables) for r in rows if r["why"]}
    c.write_once(
        INDEX, {**overview(summary, rows), "clips": files, "timing": readings(rows, takes, files)}
    )


def check(summary):
    rows, takes, tables = pairs(summary)
    view = c.read(INDEX)
    clips = view.pop("clips")
    times = view.pop("timing")
    assert view == overview(summary, rows)
    assert list(clips) == [str(r["id"]) for r in rows if r["why"]]
    shared = {r["scene"]: r for r in c.read(demo.INDEX)["clips"]}
    checked = set()
    for row in rows:
        if not row["why"]:
            continue
        clip = clips[str(row["id"])]
        level = clip["rms"]
        assert 0 < level <= 0.06 and list(clip["tracks"]) == list(TAGS)
        for tag in TAGS:
            track = clip["tracks"][tag]
            assert list(track) == list(c.ALL)
            for key, entry in track.items():
                f = SITE / entry["path"]
                if f != path(row, tag, key):
                    previous = shared[row["scene"]]
                    assert (
                        tag == "with" and entry == previous["files"][key] and level == previous["rms"]
                    )
                assert (
                    f not in checked
                    and f.resolve() == f
                    and c.digest(f.read_bytes()) == entry["sha256"]
                )
                assert entry["bytes"] == f.stat().st_size and entry["gain"] > 0
                assert entry["pcm"] == tables[tag][row["scene"], key]["trimmed"]
                checked.add(f)
                x, sr = sf.read(f)
                assert sr == c.RATE and x.shape == (c.WINDOW, 2) and sf.info(f).subtype == "PCM_24"
                assert abs(demo.level(x) - level) < 1.3e-7 and np.max(abs(x)) < 0.491
    assert {f for f in checked if f.parent == AUDIO} == set(AUDIO.glob("*.flac"))
    assert times == readings(rows, takes, clips)
    print(
        "PASS",
        len(rows),
        "paired scores,",
        len(checked),
        "matched recordings,",
        8 * len(clips),
        "QNX traces",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--publish", action="store_true")
    if not __debug__:
        p.error("Enable assertions")
    summary = study.check()
    if p.parse_args().publish:
        publish(summary)
    check(summary)
