"""Target a word with one real QNX restart. Open the self-contained recording without a server."""

import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import re
import sys
import webbrowser
from collections import Counter
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "qnx"), str(ROOT / "web")]
import itertools

import crash_demo as clip
import kill_trace
import lesson
import offline
from low_delay import audio_network
from source_trace import last_session

HERE = Path(__file__).parent
DRAFT = ROOT / "bridge/out/word-choice"
PUBLIC = ROOT / "site/listen/words"
MANIFEST = ROOT / "docs/evidence/field/word-choice.json"
PLAN = ROOT / "docs/WORDS.md"
WORDS = ("ceased", "advance", "leave", "sail", "loose", "shock", "tempest", "capsize")
BOUNDARIES = clip.read(clip.OUT / "index.json")["words"]
REF = clip.read(clip.OUT / "index.json")["takes"][0]
N = 1400
BLOCK = 0.006
assert REF["speech"] == clip.SPEECH and len(BOUNDARIES) == 30


def sha(data):
    return hashlib.sha256(data).hexdigest()


def index(word):
    assert word in WORDS
    (n,) = [i for i, (w, *_) in enumerate(BOUNDARIES) if w.strip(",?") == word]
    return n


def midpoint(word):
    _, a, b = BOUNDARIES[index(word)]
    return (a + b) / 2


def before(word):
    # 550 ms guest pre-roll plus the initial source reserve, polling and SSH setup.
    return round(midpoint(word) / BLOCK) - 108


def output(folder):
    rows, wav, trace, kernel, _ = lesson.local(folder)
    verified = lesson.reconcile(rows, wav, trace, kernel)
    source = clip.stereo(folder / "in.wav")
    assert source.shape == (96 * N, 2)
    baseline = clip.stereo(ROOT / "site" / REF["files"]["in"]["path"])
    assert (source == baseline).all()
    take = clip.read(folder / "summary.json")
    guest = take["guest"]
    assert not take["error"] and not take["mic"] and take["sent"] == N
    assert (
        guest["engine"] == "onnxruntime" and guest["preset"] == "cafe" and guest["profile"] == "normal"
    )
    assert not guest["tracks"] and guest["g_voice_db"] == 6 and guest["g_rest_db"] == -20
    sync = clip.read(folder / "sync.json")
    log = last_session([json.loads(t) for t in (folder / "output.jsonl").read_text().splitlines()], N)
    assert len({r["session"] for r in log}) == 1
    data = {
        "action": sync["action"],
        "trace": trace,
        "kernel": kernel,
        "rows": rows,
        "ticks": [[r["seq"], r["finish_ns"], int(r["host_repeat"])] for r in log],
        "source": sha(source.astype("<f4")),
        "proof": {
            name: clip.digest(folder / name)
            for name in (
                "output.jsonl",
                "scheduler.kev",
                "summary.json",
                "sync.json",
                "out.wav",
                "in.wav",
            )
        },
        "wav": base64.b64encode(wav).decode(),
    }
    assert verified["pids"] == trace["pids"]
    return data


def analyze(data, word):
    assert data["source"] == sha(clip.stereo(ROOT / "site" / REF["files"]["in"]["path"]).astype("<f4"))
    assert all(re.fullmatch(r"[a-f0-9]{64}", v) for v in data["proof"].values())
    wav = base64.b64decode(data["wav"], validate=True)
    assert data["proof"]["out.wav"] == sha(wav)
    rows = data["rows"]
    trace = data["trace"]
    action = data["action"]
    t = lesson.reconcile(rows, wav, trace, data["kernel"])
    marker = action["requested_ns"]
    assert marker > 0 and action["action"] == 1 and action["rc"] == 0 and action["pid"] == t["pids"][0]
    assert all(abs((r["finish_ns"] - marker) / 1e6 - r["finish_vs_request_ms"]) < 1e-6 for r in rows)
    ticks = data["ticks"]
    i = 0
    for seq, end, held in ticks:
        assert type(seq) is int and held in (0, 1)
        if held:
            assert seq == i - 1 and i > 0
        else:
            assert seq == i and rows[i]["finish_ns"] == end
            i += 1
    assert i == N
    intervals = [b[1] - a[1] for a, b in itertools.pairwise(ticks)]
    assert min(intervals) > 0
    j = next(i for i, r in enumerate(rows) if r["finish_ns"] > marker)
    a, b = rows[j - 1]["finish_ns"], rows[j]["finish_ns"]
    request = (j - 1 + (marker - a) / (b - a)) * BLOCK
    actual = next((k for k, (_, start, end) in enumerate(BOUNDARIES) if start <= request < end), None)
    expected = index(word)
    assert t["back"] > t["first"]
    return {
        **t,
        "chosen": word,
        "expected_index": expected,
        "observed_index": actual,
        "requested_s": round(request, 6),
        "desired_s": round(midpoint(word), 6),
        "error_ms": round((request - midpoint(word)) * 1000, 3),
        "matched": expected == actual,
        "fallback_ms": 6 * (t["back"] - t["first"]),
        "held": len(ticks) - N,
        "longest_tick_ms": max(intervals) / 1e6,
        "late_ticks": sum(v > 12000000 for v in intervals),
        "restored_ms": rows[t["back"]]["finish_vs_request_ms"],
        "waveform": sha(wav),
        "kernel_record": data["proof"]["scheduler.kev"],
    }


def encode(data):
    raw = json.dumps(data, allow_nan=False, separators=(",", ":")).encode()
    return base64.b64encode(gzip.compress(raw, compresslevel=6, mtime=0)).decode()


def decode(packed):
    with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(packed, validate=True))) as f:
        body = f.read(12 * 1024**2)
    assert len(body) < 12 * 1024**2
    return json.loads(body)


def render(info, packed):
    template = (ROOT / "site/trace.html").read_text()
    graph = template[template.index('<div class="instrument">') : template.index('<p id="caption">')]
    values = {
        "app": (HERE / "app.js").read_text(),
        "style": (HERE / "style.css").read_text(),
        "room": (clip.LISTEN / "room.css").read_text(),
        "graph": graph,
        "instruments": template.split("<style>", 1)[1].split("</style>", 1)[0],
        "core": (clip.LISTEN / "trace-core.js").read_text(),
        "transport": (clip.LISTEN / "transport.js").read_text(),
        "word": escape(info["chosen"]),
        "notices": offline.notices(),
        "summary": json.dumps(
            {"info": info, "words": BOUNDARIES}, allow_nan=False, separators=(",", ":")
        ).replace("<", "\\u003c"),
        "data": packed,
    }
    return re.sub(r"@@(\w+)@@", lambda m: values[m[1]], (HERE / "index.html").read_text())


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        if path.read_bytes() != content:
            raise ValueError(f"Keeping existing recording in {path}")
        return
    with path.open("xb") as f:
        f.write(content)


def show(info):
    pids = info["pids"]
    print(
        info["chosen"],
        "matched" if info["matched"] else "missed",
        info["error_ms"],
        "ms from midpoint, workers",
        pids[0],
        "→",
        pids[1],
        info["lanes"],
        "late",
        info["late_ticks"],
        flush=True,
    )


def one(word, folder):
    if not folder:
        print(
            f"Requesting one QNX speech worker restart near “{word}”. No microphone or playback.",
            flush=True,
        )
        folder = kill_trace.run(lesson=True, preroll_block=before(word))
    data = output(folder)
    info = analyze(data, word)
    card = folder / "Replay.html"
    card.write_text(render(info, encode(data)))
    show(info)
    print(card, flush=True)
    return card


def verify(path, word, refresh=False):
    text = path.read_text()
    packed = text.split('<script id="capture" type="application/octet-stream">', 1)[1].split(
        "</script>", 1
    )[0]
    data = decode(packed)
    summary = analyze(data, word)
    result = render(summary, packed)
    if refresh:
        path.write_text(result)
    else:
        assert text == result, word
    show(summary)
    return summary


def archive(publish=False, refresh=False):
    cases = []
    for word in WORDS:
        dest = PUBLIC / (word + ".html")
        if publish:
            folder = resolve(DRAFT / (word + ".txt"))
            save(dest, (folder / "Replay.html").read_bytes())
        cases.append(verify(dest, word, refresh))
    for label in ("kernel_record", "waveform"):
        assert len({r[label] for r in cases}) == len(WORDS)
    data = {
        "method": clip.digest(PLAN),
        "source": REF["files"]["in"]["sha256"],
        "matched": sum(r["matched"] for r in cases),
        "late": sum(r["late_ticks"] for r in cases),
        "fallback": dict(sum((Counter(r["lanes"]) for r in cases), Counter())),
        "takes": cases,
    }
    if publish:
        save(MANIFEST, (json.dumps(data, indent=2, allow_nan=False) + "\n").encode())
    assert data == clip.read(MANIFEST)
    print("Verified", len(cases), "independent sessions ·", data["matched"], "on the requested word")


def resolve(pointer):
    name = pointer.read_text().strip()
    if not re.fullmatch("lesson-[0-9a-f]{12}", name):
        raise ValueError("Unexpected recording")
    path = ROOT / "bridge/out" / name
    assert path.resolve() == path
    return path


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    choice = cli.add_mutually_exclusive_group(required=True)
    choice.add_argument("--word", choices=WORDS)
    choice.add_argument(
        "--selected", action="store_true", help="Use the selected WORD environment variable"
    )
    choice.add_argument("--series", action="store_true", help="Run all eight isolated captures")
    choice.add_argument("--publish", action="store_true")
    choice.add_argument(
        "--render",
        action="store_true",
        help="Refresh presentation from the original embedded recordings",
    )
    choice.add_argument("--check", action="store_true")
    cli.add_argument("--open", action="store_true")
    args = cli.parse_args()
    if not __debug__:
        cli.error("Run with assertions enabled")
    if args.word or args.selected:
        word = args.word or os.environ.get("WORD", "sail")
        if word not in WORDS:
            cli.error("Choose a target from " + ", ".join(WORDS))
        with audio_network():
            path = one(word, None)
        if args.open:
            webbrowser.open(path.as_uri())
    elif args.series:
        with audio_network():
            for word in WORDS:
                record = DRAFT / (word + ".txt")
                if not record.exists():
                    folder = kill_trace.run(lesson=True, preroll_block=before(word))
                    save(record, (folder.name + "\n").encode())
                one(word, resolve(record))
    else:
        archive(args.publish, args.render)


if __name__ == "__main__":
    main()
