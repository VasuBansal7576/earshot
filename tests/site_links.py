"""Check local release links including letter case and static section anchors."""

import re
from collections import Counter
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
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


def file_path(path, url):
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
    if dest.is_dir():
        dest /= "index.html"
    if not dest.is_relative_to(ROOT) or not dest.is_file():
        raise ValueError("file absent from release")
    parent = ROOT
    for part in dest.relative_to(ROOT).parts:
        if part not in names(parent):
            raise ValueError(f"capitalization mismatch at {part}")
        parent /= part
    return dest, unquote(parsed.fragment)


@lru_cache(None)
def names(base):
    return {p.name for p in base.iterdir()}


def check():
    pages = {p: Page(p) for p in (ROOT / "index.html", *sorted(SITE.rglob("*.html")))}
    errors = []
    checked = 0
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
