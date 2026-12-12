"""Assemble one HTML file with the exact QNX table, Wasm, three voices and impulse responses."""

import argparse
import base64
import hashlib
import html
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
LIB = SITE / "listen"
DATA = LIB / "table"
SUMMARY = ROOT / "docs/evidence/field/table/summary.json"
POLICY = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; connect-src 'none'; worker-src blob:; child-src blob:; script-src data: 'unsafe-inline' 'wasm-unsafe-eval' blob:; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">"""


def replace(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after)


def quoted(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )


def resources(folder, summary):
    files = {}

    def include(name, expected=None):
        src = folder / name[6:] if name.startswith("table/") else LIB / name
        data = src.read_bytes()
        if expected:
            assert hashlib.sha256(data).hexdigest() == expected
        files[name] = base64.b64encode(data).decode("ascii")
        return data

    catalog = json.loads(include("table/catalog.json", summary["manifest"]))
    info = json.loads(include("table/inputs.json", catalog["inputs"]))
    assert len(info["readers"]) == 3
    for i, r in enumerate(info["readers"]):
        assert r["file"] == str(i) + ".pcm"
        include("table/" + r["file"], r["sha256"])
    include("front.wasm", info["model"])
    assert len(catalog["cases"]) == 18 and summary["views"] == 54
    for seats in itertools.permutations("012"):
        for level in (-6, 0, 6):
            key = "".join(seats) + "_" + str(level)
            row = catalog["cases"][key]
            data = include("table/" + key + ".delta", row["delta"])
            assert len(data) == row["bytes"]
    assert len(files) == 24
    return files, info


def inline_worker(files):
    worker = (LIB / "table-worker.js").read_text()
    worker = replace(
        worker,
        "importScripts('front-core.js','table-core.js');",
        (LIB / "front-core.js").read_text() + "\n" + (LIB / "table-core.js").read_text(),
    )
    # Keep all digest, comparison and playback checks. This edition has
    # no guest route and no way to load assets outside the document.
    worker = replace(
        worker, "await fetch(name,{redirect:'error',credentials:'omit'})", "embeddedAsset(name)"
    )
    guest = worker[worker.index("async function local(rooms)") : worker.index("async function render(")]
    worker = replace(
        worker, guest, "async function local(){throw Error('This edition runs offline.')}\n"
    )
    assert "fetch(" not in worker and "importScripts(" not in worker
    return (
        worker
        + """
const files="""
        + quoted(files)
        + """;
function embeddedAsset(name) {
  const entry=files[name];
  return {ok:typeof entry==='string',arrayBuffer:()=>Uint8Array.from(atob(entry),c=>c.charCodeAt(0)).buffer};
}
"""
    )


def about(info, summary):
    rows = summary["counts"]["all"]
    names = ", ".join(r["id"] for r in info["readers"])
    text = (
        info["speech"]
        + "\n\nThe reader IDs are "
        + names
        + "\n\n"
        + info["copyright"]
        + "\n\n"
        + (ROOT / "LICENSE").read_text()
    )
    return f"""<p>Across 18 arrangements, facing the target improved its SI-SNR in {rows["target_improved"]}. It gave the largest improvement of all three views in {rows["target_strictly_best"]}. The same three speech excerpts recur. This is a signal comparison, without human scores.</p>
    <p>QNX and the browser were compared on 5,184,000 output samples. The largest absolute difference was {summary["max_browser_error"]:.3g}. The example stores the exact QNX results as differences from the browser output.</p>
    <details id="credits"><summary>Audio credits and licences</summary>
      <p>Earshot mixed three excerpts from LibriSpeech test-clean at simulated ear positions using the CIPIC 021 measurements. The filter is an Earshot experiment.</p>
      <pre style="white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.5 monospace">{html.escape(text)}</pre>
    </details>"""


def page(folder, summary):
    files, info = resources(folder, summary)
    text = (SITE / "table.html").read_text()

    def put(before, after):
        nonlocal text
        text = replace(text, before, after)

    put('<meta charset="utf-8">', '<meta charset="utf-8">\n  ' + POLICY)
    put('class="brand" href="index.html"', 'class="brand" href="#title"')
    put(
        re.search(r"<nav>.*?</nav>", text).group(), '<nav><a href="#about">Method and credits</a></nav>'
    )
    put('class="notes" aria-label=', 'class="notes" id="about" aria-label=')
    put(re.search(r'<p><a href="../direction/TABLE.md".*?</p>', text).group(), "")
    put(re.search(r'<div class="next">.*?</div>', text).group(), about(info, summary))
    put(
        re.search(r"<footer>.*?</footer>", text).group(),
        "<footer><p>Research prototype · This offline edition runs entirely on your device. No QNX connection is available.</p></footer>",
    )
    put(
        "Your own voice uses the browser version unless you choose local QNX.",
        "Your own voice uses the browser version.",
    )
    for name in ("room", "table"):
        css = (LIB / (name + ".css")).read_text()
        assert "url(" not in css and "</style" not in css.lower()
        put(f'<link rel="stylesheet" href="listen/{name}.css">', "<style>" + css + "</style>")

    boot = (
        """const tableBundle=(()=>{
  const blob=text=>URL.createObjectURL(new Blob([text],{type:'text/javascript'}));
  const worker=blob("""
        + quoted(inline_worker(files))
        + """);
  const mic="""
        + quoted(
            "data:text/javascript;base64,"
            + base64.b64encode((LIB / "table-recorder.js").read_bytes()).decode("ascii")
        )
        + """;
  addEventListener('pagehide',()=>URL.revokeObjectURL(worker));
  return {worker,mic};
})();
"""
    )
    for name in ("audio", "transport", "table-core", "table-mic", "table"):
        script = (LIB / (name + ".js")).read_text()
        if name == "audio":
            script = script[: script.index("  function wav(")] + "  return {decode};\n})();"
        if name == "table-mic":
            script = boot + replace(script, "'listen/table-recorder.js'", "tableBundle.mic")
        if name == "table":
            script = replace(script, "'listen/table-worker.js'", "tableBundle.worker")
            script = replace(
                script, "document.body.dataset.local==='1'&&!document.body.dataset.arm", "false"
            )
        assert "</script" not in script.lower() and "fetch(" not in script
        put(f'<script src="listen/{name}.js"></script>', "<script>\n" + script + "\n</script>")
    assert not re.search(r'(?:href|src)="(?!#|data:)', text)
    return text.encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not __debug__ or args.output.suffix.lower() != ".html":
        parser.error("Use an HTML destination and enable assertions.")
    subprocess.run(
        [sys.executable, ROOT / "direction/table/report.py", "--check"], cwd=ROOT, check=True
    )
    blob = page(DATA, json.loads(SUMMARY.read_bytes()))
    with args.output.open("xb") as f:
        f.write(blob)
    print("Standalone table", len(blob), "bytes", hashlib.sha256(blob).hexdigest())
