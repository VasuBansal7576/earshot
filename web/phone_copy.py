"""Package the verified kitchen run, viewer and credits as one offline HTML file."""

import argparse
import base64
import html
import json
import re
from pathlib import Path

import controller as c

TYPES = {".wav": "audio/wav", ".json": "application/json", ".gz": "application/gzip", ".png": "image/png"}


def ticket():
    index = c.read(c.PUBLIC / "index.json")
    original = {p.name: p.read_bytes() for p in c.PUBLIC.iterdir() if p.name != "index.json"}
    assert len(original) == 26 and c.analyze(original) == index
    files = {}
    for name, raw in sorted(original.items()):
        assert Path(name).name == name
        mime = TYPES[Path(name).suffix]
        files[name] = f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")
    return json.dumps({"index": index, "files": files}, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )


def page():
    body = (c.SITE / "taps.html").read_text()

    def replace(needle, new):
        nonlocal body
        assert body.count(needle) == 1, needle
        body = body.replace(needle, new)

    replace(
        '<meta charset="utf-8">',
        """<meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src data:; img-src data: blob:; base-uri 'none'; form-action 'none'">""",
    )
    replace('class="brand" href="index.html"', 'class="brand" href="#tour"')
    replace(
        re.search(r"<nav>.*?</nav>", body).group(),
        '<nav><a href="#notes">How it works</a><a href="#credits">Credits</a></nav>',
    )
    for name in ("room", "taps"):
        css = (c.SITE / f"listen/{name}.css").read_text()
        assert "</style" not in css.lower() and "url(" not in css
        replace(f'<link rel="stylesheet" href="listen/{name}.css">', "<style>" + css + "</style>")
    terms = (c.ROOT / "world/ASSETS.md").read_text()
    terms = terms[terms.index("## 1. Speech") : terms.index("## 5. Removed")].strip()
    terms = (c.ROOT / "LICENSE").read_text() + "\n\n" + terms
    replace(
        "</main>",
        """<details id="credits"><summary>Credits and licences</summary>
      <p>Earshot mixed LibriSpeech voices with room sounds and applied CIPIC spatial filters.
      The return includes speech estimates from UW Aurchestra models and processing on QNX.
      Source and licence details for the simulated rooms follow.</p>
      <pre style="white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.55 monospace">"""
        + html.escape(terms)
        + "</pre></details></main>",
    )
    replace(
        re.search(r"<footer>.*?</footer>", body).group(),
        '<footer>Earshot · Recorded on QNX 8.0<a href="#tour">Back to the phone ↑</a></footer>',
    )
    for name in ("audio", "transport", "taps"):
        script = (c.SITE / f"listen/{name}.js").read_text()
        assert "</script" not in script.lower()
        replace(f'<script src="listen/{name}.js"></script>', "<script>\n" + script + "\n</script>")
    replace(
        "</main>", '</main>\n<script type="application/json" id="tap-files">' + ticket() + "</script>"
    )
    return body.encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    if not __debug__ or args.output.suffix.lower() != ".html":
        cli.error("Use an HTML destination and enable assertions")
    rendered = page()
    with args.output.open("xb") as f:
        f.write(rendered)
    print("Standalone controller", args.output, len(rendered), c.sha(rendered))
