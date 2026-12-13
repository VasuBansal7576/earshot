"""Check local release links including letter case and static section anchors."""

import json
import re
import sys
from collections import Counter
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "bridge"))
from gallery import disk_path
SCHEMES = {"https", "mailto", "blob", "data", "tel"}


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = Counter()
        self.links = []
        self.options = set()
        self.feed(path.read_text())
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "option" and attrs.get("value"):
            self.options.add(attrs["value"])
        if attrs.get("id"):
            self.ids[attrs["id"]] += 1
        for key in ("href", "src", "poster", "action"):
            if attrs.get(key):
                self.links.append((self.getpos()[0], attrs[key]))


def file_path(path, url, *, directories=False):
    parsed = urlparse(url)
    if (
        parsed.scheme in SCHEMES
        or parsed.scheme == "http"
        and parsed.hostname in ("localhost", "127.0.0.1")
    ):
        return
    if parsed.scheme or parsed.netloc or parsed.path.startswith("/"):
        raise ValueError("expected a relative URL or HTTPS")
    dest = path if not parsed.path else (path.parent / unquote(parsed.path)).resolve()
    if dest.is_dir() and not directories:
        dest /= "index.html"
    if not dest.is_relative_to(ROOT) or not (dest.is_file() or directories and dest.is_dir()):
        raise ValueError("file absent from release")
    parent = ROOT
    for part in dest.relative_to(ROOT).parts:
        if part not in names(parent):
            raise ValueError(f"capitalization mismatch at {part}")
        parent /= part
    return dest, unquote(parsed.fragment)


def documents():
    # Restrict traversal to release material. Do not search SDKs, user
    # recordings, generated environments or other isolated measurements.
    yield from ROOT.glob("*.md")
    yield from (ROOT / "docs").rglob("*.md")
    for folder in (
        "core",
        "direction",
        "infra",
        "models",
        "phone",
        "qnx",
        "site",
        "world",
        "hearing",
        "web",
        "qnx/audio",
        "infra/hvf",
        "infra/ticks",
        "captions",
        "recovery",
        "web/kitchen",
        "models/c_infer/accelerate",
        "world/recordings",
        "world/recordings/readers",
        "world/recordings/second",
        "models/qnx_ort",
    ):
        yield from (ROOT / folder).glob("*.md")


def archive():
    manifest = json.loads((SITE / "data.json").read_text())
    if manifest["meta"]["repoBaseUrl"]:
        raise ValueError("Audio archive must resolve evidence in this release")
    assert len(manifest["scenes"]) == 10 and len(manifest["laws"]) == 3
    for scene in manifest["scenes"]:
        for item in scene["tracks"].values():
            if item and item.get("url"):
                yield item["url"]
    for law in manifest["laws"]:
        yield law["audioUrl"]
        yield "../" + law["audioSource"]
        for row in law["metrics"]:
            yield "../" + row["source"]
    for row in manifest["numbers"]:
        yield "../" + row["source"]
    for group in ("evalSet", "demoSet"):
        yield "../" + manifest["haspiSummary"][group]["source"]


def check_documents(pages, errors):
    checked = 0
    for path in documents():
        for line, text in enumerate(path.read_text().splitlines(), 1):
            for url in re.findall(r"\]\(([^) `]+)\)", text):
                try:
                    result = file_path(path, url, directories=True)
                    if not result:
                        continue
                    target, anchor = result
                    if anchor and target in pages and anchor not in pages[target].ids:
                        raise ValueError("section missing")
                    checked += 1
                except ValueError as exc:
                    errors.append(f"{path.relative_to(ROOT)}:{line} {url[:200]} ({exc})")
    for url in set(archive()):
        try:
            if not file_path(SITE / "lab.html", url):
                raise ValueError("remote file")
            checked += 1
        except ValueError as exc:
            errors.append(f"site/data.json {url[:200]} ({exc})")
    features = (ROOT / "docs/FEATURES.md").read_text()
    got = re.findall(r"^\| ([A-I]\d+) \|", features, re.MULTILINE)
    wants = [
        f"{letter}{i + 1}"
        for letter, n in zip("ABCDEFGHI", [6, 5, 5, 4, 8, 7, 6, 8, 7])
        for i in range(n)
    ]
    if got != wants:
        errors.append("docs/FEATURES.md missing, duplicated or unordered feature")
    return checked


@lru_cache(None)
def names(base):
    return {p.name for p in base.iterdir()}


def check():
    pages = {p: Page(p) for p in (ROOT / "index.html", *sorted(SITE.rglob("*.html")))}
    errors = []
    checked = check_documents(pages, errors)
    for path, page in pages.items():
        for key, count in page.ids.items():
            if count != 1:
                errors.append(f"{path.name} duplicate id {key}")
        for line, url in page.links:
            try:
                result = file_path(path, url)
                if not result:
                    continue
                target, anchor = result
                if path.is_relative_to(SITE):
                    public = urljoin("http://room/" + path.relative_to(SITE).as_posix(), url)
                    if disk_path(urlparse(public).path) != target:
                        raise ValueError("unavailable from the local listening room")
                if anchor and target in pages and anchor not in pages[target].ids:
                    # These two pages use location.hash to select a control on load.
                    live = target.name == "live.html" and anchor in pages[target].options
                    exercise = target.name == "compare.html" and "format-" + anchor in pages[target].ids
                    if not (live or exercise):
                        raise ValueError("section missing")
                checked += 1
            except ValueError as exc:
                errors.append(f"{path.name}:{line} {url[:200]} ({exc})")
    for path in SITE.rglob("*.css"):
        for url in re.findall(r"url\(([^)]+)\)", path.read_text()):
            try:
                if file_path(path, url.strip(" '\"")):
                    checked += 1
            except ValueError as exc:
                errors.append(f"{path.name} {url[:200]} ({exc})")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS {len(pages)} HTML pages, {checked} local references, unique IDs and static anchors")


if __name__ == "__main__":
    check()
