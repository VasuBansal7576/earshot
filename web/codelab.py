"""Prepare an unsubmitted qnx/codelabs contribution from the maintained Earshot lesson."""

import argparse
import re
import subprocess
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/CODELAB.md"
PROJECT = "https://github.com/VasuBansal7576/earshot"
LIVE = "https://vasubansal7576.github.io/earshot/"
SLUG = "qnx-audio-after-a-worker-crash"
MINUTES = (1, 3, 2, 2, 2, 10, 1)


def convert(sha, first_publication=None):
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("Use the full release commit hash")

    def as_public(link):
        url = urlsplit(link[1])
        if url.scheme:
            if url.scheme != "https":
                raise ValueError(f"Unexpected scheme {url.scheme}")
            return link[0]
        target = (SOURCE.parent / url.path).resolve()
        relative = target.relative_to(ROOT).as_posix()
        if not target.is_file():
            raise FileNotFoundError(relative)
        base = LIVE if relative.startswith("site/") else f"{PROJECT}/blob/{sha}/"
        path = urlsplit(base + relative)
        return (
            "]("
            + urlunsplit(path._replace(query=url.query, fragment=url.fragment))
            + ")"
        )

    original = SOURCE.read_text()
    title, rest = original.split("\n", 1)
    title = title.removeprefix("# ").strip()
    steps = re.split(r"^## ", "## Overview\n" + rest, flags=re.MULTILINE)[1:]
    if len(steps) != len(MINUTES):
        raise ValueError("Update the lesson durations for the changed sections")
    metadata = f"""id: {SLUG}
title: {title}
summary: Trace a QNX worker restart and test which process kept supplying audio every six milliseconds.
categories: AI & ML
tags: intermediate
platforms: QEMU
published: {first_publication.isoformat() if first_publication else "YYYY-MM-DD"}
featured: false
status: {"published" if first_publication else "draft"}
authors: Vasu Bansal
feedback_link: https://github.com/qnx/codelabs/issues

# {title}
"""
    intro = f"""### Get the exercise files

Download [the Earshot source archive]({PROJECT}/archive/{sha}.zip) and extract it. The first four exercises run from that directory using only Python and the included measurements. Skip the optional guest exercise if you don't have the QNX toolchain.

To follow the trace interactively, open [the listening room]({LIVE}site/trace.html?take=word#quiz). The included Python checker also works entirely offline."""
    lessons = []
    for i, (step, minutes) in enumerate(zip(steps, MINUTES)):
        name, body = step.strip().split("\n", 1)
        name = re.sub(r"^\d+\. ", "", name)
        body = re.sub(r"\]\(([^)]+)\)", as_public, body.strip())
        if not i:
            body = body + "\n\n" + intro
        lessons.append(f"## {name}\nDuration: {minutes}:00\n\n{body}")
    return metadata + "\n" + "\n\n".join(lessons) + "\n"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.durations = []
        self.words = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        args = dict(attrs)
        if tag == "google-codelab-step":
            self.durations.append(int(args["duration"]))
        if tag == "a":
            self.links.append(args.get("href"))

    def handle_data(self, data):
        self.words.append(data)


def check_render(path):
    page = Page()
    page.feed(path.read_text())
    if tuple(page.durations) != MINUTES:
        raise ValueError(f"Wrong step durations {page.durations}")
    text = "".join(page.words)
    for fragment in [
        "python3 qnx/lesson.py",
        "blocks",
        "rows[664:688]",
        "tests/lesson_evidence.py",
        "make trace",
        "16.308",
    ]:
        if fragment not in text:
            raise ValueError(f"Lost lesson text {fragment}")
    if not any(link and "trace.html?take=word#quiz" in link for link in page.links):
        raise ValueError("Missing link to the interactive exercise")
    if any(not x or not x.startswith("https://") for x in page.links):
        raise ValueError("Rendered tutorial has unresolved links")
    print(
        "PASS",
        len(MINUTES),
        "steps,",
        sum(MINUTES),
        "minutes,",
        len(page.links),
        "links",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--release", default="HEAD", help="Local Earshot commit that will be published"
    )
    parser.add_argument(
        "--published",
        type=date.fromisoformat,
        help="First live date only. Default is a draft",
    )
    parser.add_argument(
        "--claat", type=Path, help="QNX claat executable to test the generated Markdown"
    )
    args = parser.parse_args()
    dest = args.destination.resolve()
    sha = subprocess.check_output(
        [
            "git",
            "rev-parse",
            "--verify",
            "--end-of-options",
            args.release + "^{commit}",
        ],
        cwd=ROOT,
        text=True,
    ).strip()
    if (
        subprocess.check_output(["git", "show", sha + ":docs/CODELAB.md"], cwd=ROOT)
        != SOURCE.read_bytes()
    ):
        raise SystemExit(
            "The maintained lesson differs from the requested source revision"
        )
    output = dest / "markdown" / SLUG / (SLUG + ".md")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(convert(sha, args.published))
    print(output)
    if args.claat:
        subprocess.run(
            [
                args.claat.resolve(),
                "export",
                "-f",
                "html",
                "-o",
                "docs",
                output.relative_to(dest),
            ],
            cwd=dest,
            check=True,
        )
        check_render(dest / "docs" / SLUG / "index.html")


if __name__ == "__main__":
    main()
