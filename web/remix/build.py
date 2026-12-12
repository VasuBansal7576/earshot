"""Build the fixed Studio player and an optional self-contained QNX example."""

import argparse
import base64
import hashlib
import html
import json
import re
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SITE = ROOT / "site"
LIB = SITE / "listen"
TEMPLATE = LIB / "remix-template.json"
STAMP = LIB / "remix-id.js"
SCENES = ROOT / "docs/evidence/full/studio.json"
SLOT = "@@REMIX_DATA@@"


def encoded(data):
    return base64.b64encode(data).decode("ascii")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def replace(text, key, value):
    assert text.count(key) == 1, key
    return text.replace(key, value)


def between(text, start, end):
    x = text.index(start)
    return text[x : text.index(end, x)]


def quoted(text):
    return json.dumps(text, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e")


def assets():
    pool = json.loads((ROOT / "world/source_manifest.json").read_bytes())["clips"]
    clips = "\n".join(f"{c['title']} by {c['author']} · {c['source_url']}" for c in pool)
    assert all(c["license"].startswith("CC0") for c in pool)
    law = (ROOT / "world/ASSETS.md").read_text().split("```text\n", 1)[1].split("```", 1)[0]
    assert all(
        key in law
        for key in (
            "Regents of the University of California",
            "Use of Materials",
            "CIPIC",
            "95616-8553",
        )
    )
    rights = (ROOT / "LICENSE").read_text()
    for p in sorted((ROOT / "web/licenses").iterdir()):
        if p.is_file() and not p.name.startswith("."):
            rights += f"\n\n{p.name}\n" + p.read_text()
    return html.escape(clips + "\n\n" + law), html.escape(rights)


def controls():
    source = (SITE / "studio.html").read_text()
    desk = between(source, '<div class="desk">', '<div class="studio-links">')
    label = re.search("<label>Scene<select.*?</label>", desk).group()
    desk = replace(desk, label, '<span id="room-name"></span>')
    panel = between(source, '<div class="renders">', '<div id="bank">')
    options = between(panel, '   <div><a id="mix-link"', ' <div id="printed"')
    panel = replace(panel, options, '   <button id="back">Restore saved mix</button>\n </div>\n')
    panel = replace(panel, "Take it with you.", "Make a WAV.")
    return desk, panel


def script():
    worker = (
        (LIB / "dsp.js").read_text()
        + "\n"
        + replace(
            (HERE / "worker.js").read_text(), "@@WASM@@", encoded((LIB / "earshot.wasm").read_bytes())
        )
    )
    assert "fetch(" not in worker and "importScripts(" not in worker
    names = {
        "park": "Park",
        "kitchen": "Kitchen",
        "cafe": "Café",
        "street": "Street",
        "home_alone": "Home",
        "talk_with_friend": "Conversation",
    }
    labels = []
    for i, item in enumerate(json.loads(SCENES.read_bytes()).values()):
        scene = item["input"]
        assert scene.startswith(f"scene_{i:04d}_")
        labels.append(names[scene[11:]] + f" / {i:02d}")
    assert len(labels) == 30
    boot = replace((HERE / "boot.js").read_text(), "@@SCENES@@", quoted(labels))
    boot = replace(boot, "@@WORKER@@", quoted(worker))
    # There is no file picker or history in the saved page. Keep the exact
    # WAV serializer used by the app so exported stereo samples stay identical.
    audio = (LIB / "audio.js").read_text()
    wav = (
        "window.EarshotAudio=(()=>{\n"
        + between(audio, "  const rate =", "  // Browser decoders")
        + between(audio, "  function wav(", "  // Only create a history")
        + "  return {wav};\n})();"
    )
    pieces = ["'use strict';", wav]
    for src in ("transport", "mix-link", "remix-codec", "faders", "mixdown"):
        pieces.append((LIB / (src + ".js")).read_text())
    pieces.append(boot)
    program = "\n".join(pieces)
    assert (
        "</script" not in program.lower()
        and "fetch(" not in program
        and "importScripts(" not in program
    )
    return program


def compile_page():
    style = "\n".join((LIB / (name + ".css")).read_text() for name in ("room", "studio"))
    assert "</style" not in style and "url(" not in style
    credits, licenses = assets()
    desk, panel = controls()
    js = script()
    sri = encoded(hashlib.sha256(js.encode()).digest())
    doc = (HERE / "player.html").read_text()
    for key, value in {
        "SRI": sri,
        "CSS": style,
        "DESK": desk,
        "RENDERS": panel,
        "CREDITS": credits,
        "LICENSES": licenses,
        "SCRIPT": js,
    }.items():
        doc = replace(doc, "@@" + key + "@@", value)
    assert doc.count(SLOT) == 1 and "@@" not in doc.replace(SLOT, "")
    assert not re.search(
        r"(?:<script src|/Users/|/private/tmp/|https?://127\.0\.0\.1|<link rel=.stylesheet)", doc
    )
    return doc


def park():
    import numpy as np
    import soundfile as sf

    info = json.loads(SCENES.read_bytes())["park"]
    capture = SITE / "audio/studio/park.flac"
    quantized, rate = sf.read(capture, dtype="int16")
    n = 96000
    assert info["input"] == "scene_0003_park" and rate == 16000
    assert quantized.shape == (22 * n,) and sha(quantized.tobytes()) == info["sha256"]
    planar = (quantized.astype(np.float64) * info["scale"]).astype("<f4")
    assert np.isfinite(planar).all()
    levels = [-22] * 21
    levels[17] = 4
    header = struct.pack("<8sIIBbBB21b23x", b"EARSMIX1", n, 0, 0, -1, 0, 3, *levels)
    data = header + planar.tobytes()
    assert len(header) == 64
    return sha(data) + encoded(data)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--build", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--example", type=Path)
    args = p.parse_args()
    page = compile_page()
    packed = (json.dumps(page, ensure_ascii=True) + "\n").encode()
    stamp = (
        "// Generated by web/remix/build.py\nwindow.remixFingerprint='" + sha(packed) + "';\n"
    ).encode()
    for dest, expected in ((TEMPLATE, packed), (STAMP, stamp)):
        if args.build:
            dest.write_bytes(expected)
        else:
            assert dest.read_bytes() == expected, "Run python3 web/remix/build.py --build"
    print("Fixed listening template", len(packed), "bytes", sha(packed))
    if args.example:
        result = replace(page, SLOT, park()).encode()
        with args.example.open("xb") as f:
            f.write(result)
        print("Saved QNX Park 03 mixer", len(result), "bytes", sha(result))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Validation required")
    main()
