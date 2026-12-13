"""Assemble a local entry kit from the named Git revision and the verified master. No uploads."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit, urlunsplit

from script import FIELD, MASTER, ROOT, SECTIONS

HERE = Path(__file__).resolve().parent
SITE = "https://vasubansal7576.github.io/earshot/"
GIT = "https://github.com/VasuBansal7576/earshot"
TITLE = "Earshot | The AI stopped. Did you hear it?"
PITCH = "Turn down the dishes. Follow one voice. Hear what happens when the AI stops mid-word."


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    with p.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def target(url, source, ref):
    u = urlsplit(url)
    if u.scheme:
        if u.scheme not in ("https", "http"):
            raise ValueError(url)
        return url
    file = (source.parent / u.path).resolve()
    rel = file.relative_to(ROOT).as_posix()
    if not file.exists():
        raise FileNotFoundError(rel)
    if rel.startswith("site/"):
        base = SITE
    else:
        base = f"{GIT}/{'tree' if file.is_dir() else 'blob'}/{ref}/"
    return urlunsplit(urlsplit(base + rel)._replace(query=u.query, fragment=u.fragment))


def story(ref, source=ROOT / "docs/DEVPOST.md"):
    return re.sub(
        r"\]\(([^)]+)\)", lambda m: "](" + target(m[1], source, ref) + ")", source.read_text()
    )


def timestamps(timeline):
    chapters = []
    last = -10
    for beat in timeline["beats"]:
        sec = int(beat["start"] / timeline["fps"])
        if beat["id"] not in SECTIONS or sec < last + 10 or timeline["duration_s"] - sec < 10:
            continue
        chapters.append(f"{sec // 60}:{sec % 60:02d} {SECTIONS[beat['id']]}")
        last = sec
    if not chapters[0].startswith("0:00 ") or len(chapters) < 3:
        raise ValueError("Missing opening chapters")
    return "\n".join(chapters)


def description(ref, timeline):
    cipic = (
        (ROOT / "world/ASSETS.md")
        .read_text()
        .split("**Verbatim CIPIC", 1)[1]
        .split("```text\n", 1)[1]
        .split("\n```", 1)[0]
    )
    assert cipic.startswith("Copyright") and cipic.endswith("CA 95616-8553")
    text = f"""How soon can they send for him? Listen for the answer in a noisy kitchen, then hear a speech model stop in the middle of a word.

Earshot is an open hearing research prototype. A QNX 8.0 ARM64 guest in QEMU runs two speech models, a separate warning detector and a higher-priority output process. A phone controls the mix. The film uses level-matched recordings, a simulated hearing profile, an offline speaker-matching experiment and a real meeting excerpt. Start at low volume. This is not a medical device. Warnings can be missed or late.

Try the listening room
{SITE}site/

Take the blind test
{SITE}site/compare.html

Source and build
{GIT}/tree/{ref}

Follow the kernel trace
{GIT}/blob/{ref}/docs/CODELAB.md

{timestamps(timeline)}

Created by Vasu Bansal for the QNX Global Hackathon. I used AI assistance for research, coding, tests, design and editing. Narration is synthesized with hexgrad Kokoro-82M, voice af_heart. No music was added. The controller uses a phone-sized browser on the Mac. Its screen recording is cropped and retimed to the narration. The guest terminal excerpts are typeset for readability. The audio demonstrations run at the original speed.

Based on Seunghyun Oh, Malek Itani, Aseem Gauri and Shyamnath Gollakota’s Aurchestra research. Also uses ONNX Runtime, Clarity, WeSpeaker, QEMU and qnx-hvf.

Speech from LibriSpeech test-clean by Vassil Panayotov et al., derived from LibriVox, https://www.openslr.org/12/ and a meeting from the AMI Consortium, AMI Meeting Corpus, ES2002a, https://groups.inf.ed.ac.uk/ami/corpus/. Both under CC BY 4.0, https://creativecommons.org/licenses/by/4.0/. Excerpted, resampled, mixed or spatially processed, filtered and encoded. Selected kitchen audio also uses a hearing-loss simulation. Environmental recordings from Freesound under CC0 and synthetic sounds by Earshot.

The waveform of an ambulance passing uses 13GPanska_Kubinova_Karolina’s recording, https://freesound.org/s/378257/ (CC0), resampled and adjusted in level. FSD50K by Eduardo Fonseca and colleagues, https://zenodo.org/records/4060432 (CC BY 4.0).

Full credits, asset details and changes
{GIT}/blob/{ref}/CREDITS.md
{GIT}/blob/{ref}/ASSETS.md

CIPIC HRTF Database
{cipic}
"""
    if len(text) > 5000 or "<" in text or ">" in text:
        raise ValueError("Invalid video description")
    return text


def validate_public_file(path, info):
    # Source distribution only. No local captures, SDK, tool caches, accounts or weights.
    if path.startswith("/") or ".." in Path(path).parts or "\\" in path:
        raise ValueError(f"Non-relative path {path}")
    if any(
        name in Path(path).parts
        for name in (
            ".git",
            ".venv",
            "node_modules",
            "__pycache__",
            ".env",
            "license-private",
            "out",
            "downloads",
            ".qnx",
            "private",
            "ssh",
            "qnx800",
            "vm",
            "credentials",
        )
    ):
        raise ValueError(f"Private or generated path {path}")
    if path != "site/listen/cafe.mp4" and Path(path).suffix.casefold() in {
        ".pt",
        ".pth",
        ".tar",
        ".onnx",
        ".apk",
        ".so",
        ".bin",
        ".pkcs12",
        ".pfx",
        ".p12",
        ".pem",
        ".key",
        ".safetensors",
        ".qcow2",
        ".img",
        ".dylib",
        ".weights",
        ".keystore",
        ".mp4",
    }:
        raise ValueError(f"Unexpected binary {path}")
    if info.file_size > 95 * 1024**2 or (info.external_attr >> 16) & 0o170000 == 0o120000:
        raise ValueError(f"Check distribution of {path}")


def source_zip(destination, ref):
    prefix = "Earshot/"
    subprocess.run(
        ["git", "archive", "--format=zip", "-1", "--prefix=" + prefix, "-o", destination, ref],
        cwd=ROOT,
        check=True,
    )
    expected = {s for s in git("ls-tree", "-r", "--name-only", "-z", ref).decode().split("\0") if s}
    assert {
        "README.md",
        "LICENSE",
        "qnx/src/io.c",
        "BUILD.md",
        "site/offline.html",
        "site/session.html",
        "docs/CODELAB.md",
        "site/listen/words/tempest.html",
        "site/compute.html",
        "docs/evidence/field/RESULTS.md",
        "video/entry/script.py",
    }.issubset(expected)
    with zipfile.ZipFile(destination) as data:
        assert data.comment.decode() == ref
        names = set()
        for info in data.infolist():
            if info.is_dir():
                continue
            path = info.filename.removeprefix(prefix)
            assert info.filename == prefix + path and path not in names
            validate_public_file(path, info)
            names.add(path)
            body = data.read(info)
            if b"\x00" in body:
                continue
            if re.search(
                rb"-----BEGIN (?:OPENSSH |EC |RSA |DSA |ENCRYPTED )?PRIVATE KEY-----|"
                rb"(?<!\w)(?:gh[pors]_[A-Za-z0-9]{36,}|github_pat_[\w]{50,}|sk-proj-[\w-]{42,})(?!\w)",
                body,
            ):
                raise ValueError(f"Remove sensitive content from {path}")
        if names != expected:
            raise ValueError(f"Release mismatch {sorted(names ^ expected)[:12]}")
        assert data.read(prefix + "site/offline.html") == (ROOT / "site/offline.html").read_bytes()
        assert data.read(prefix + "site/session.html") == (ROOT / "site/session.html").read_bytes()
        for path in ("site/listen/words/tempest.html", "site/compute.html"):
            assert data.read(prefix + path) == (ROOT / path).read_bytes()
    return len(names)


def handoff(ref, proof, checks, total):
    return f"""# Earshot · release checklist

This is a local kit. No accounts were changed and nothing in this kit has been submitted. These are the intended destinations for revision {ref}. Confirm each one after publication. A link can still show an older release until then.

## 1. Run the demo

Open [the local kit](Open%20Earshot.html) in a browser. Start at low volume. You can watch the film with captions, try a short listening demo, find your own voice at a simulated table, remix 20 sounds in a park, inspect a restart, answer 24 questions or compare model timings without an internet connection. The long exercise uses simulated hearing loss. No human results are included.

For the complete recorded listening room, double-click Listen.command on a Mac or run §python3 -I -S Earshot.py§ here with Python 3.9 or newer. The launcher checks the source ZIP and serves its public files on this computer only. Leave the terminal open until you finish, then press Control-C. No packages, extraction, QNX installation or account are required. To separate a new recording in the browser, download the relevant model or supply a matching checkpoint. The offline mixer already has all 20 park estimates. Running new QNX experiments requires the full build.

The full project is in Source/Earshot.zip. Extract it before using the commands in BUILD.md. For a local verification of the recorded results, run make audit from the extracted Earshot directory with the listed prerequisites.

## 2. Prepare GitHub

Use the reviewed Git history and release commit. The ZIP is a source snapshot containing {total:,} files. It excludes the licensed SDK, credentials, system images, private recordings and trained checkpoints. Links below assume this exact commit and GitHub Pages at the project root. If you publish a different commit, rebuild this kit.

* [Public repository]({GIT})
* [Pinned source]({GIT}/tree/{ref})
* [Build instructions]({GIT}/blob/{ref}/BUILD.md)
* [Listening room]({SITE}site/)
* [QNX tutorial for the bonus field]({GIT}/blob/{ref}/docs/CODELAB.md)
* [Measured results]({GIT}/blob/{ref}/docs/evidence/field/RESULTS.md)

The original engineering criteria have {checks["pass"]} passes, {checks["fail"]} failures and {checks["open"]} open results. A return in sequence can still be late. Working on a virtual device does not demonstrate physical hearing benefit. Keep those qualifications with the submission.

## 3. Prepare YouTube

Use Earshot.mp4. It is {proof["movie"]["seconds"]:.2f} s, 1920 × 1080, 30 fps, with English narration and stereo AAC. Review the complete video at a low volume. Use Thumbnail.jpg and the English Earshot.srt subtitles. Earshot.vtt is an alternative. Use the title below and the contents of YouTube.txt for the description. Keep the credits in place.

**{TITLE}**

Set visibility to Public. Check the video and subtitles without signing in. Follow the platform’s disclosure prompts. Do not submit a link to an earlier render.

## 4. Devpost

* Use **Earshot**, category **Robotics & Medical**.
* Short description — {PITCH}
* Use Devpost.md for the English story. Use Cover.png for the project image. Review the live form, rights, eligibility and AI assistance disclosures.
* Enter the actual public video, repository, listening room and tutorial URLs. Verify signed-out access, the license badge, installation guide and a sample of the recordings.
* [Official rules](https://qnx.devpost.com/rules) · [Submission page](https://qnx.devpost.com/). The stated deadline is 15 December 2026 at 2 p.m. Eastern, or 16 December at 12.30 a.m. in India. Keep access open during judging.

The Upstream folder contains unsubmitted drafts. Its links are subject to the same publication check. The codelab metadata is marked draft. Set its first publication date only when it goes live. Do not claim upstream acceptance.

## Verify this copy

In this folder, run §shasum -a 256 -c SHA256SUMS§. Checks/movie.json describes the decoded final film. Checks/entry.json ties the source, film and scorecard to this release.
""".replace("§", chr(96))


def assemble(out, ref, claat):
    proof = read(MASTER / "verification.json")
    timeline = read(MASTER / "timeline.json")
    for folder, key in ((ROOT, "release"), (MASTER, "master")):
        for path, digest in proof["inputs"][key].items():
            assert sha(folder / path) == digest, f"Video input changed since rendering. Check {path}."
    assert proof["movie"]["sha256"] == sha(MASTER / "Earshot.mp4")
    assert proof["movie"]["seconds"] < 180 and proof["movie"]["frames"] == timeline["frames"]
    assert proof["movie"]["size"] == [1920, 1080] and proof["movie"]["fps"] == 30
    assert proof["captions"]["srt_sha256"] == sha(MASTER / "Earshot.srt")
    assert proof["captions"]["vtt_sha256"] == sha(MASTER / "Earshot.vtt")
    assert (MASTER / "Thumbnail.jpg").stat().st_size < 2_000_000
    rows = [json.loads(x) for x in (FIELD / "gate.jsonl").read_text().splitlines()]
    checks = {
        key: sum(row["result"].lower() == key for row in rows) for key in ["pass", "fail", "open"]
    }
    assert len(rows) == sum(checks.values()) == 18 and not checks["open"]
    for name in ("Earshot.mp4", "Earshot.vtt", "Earshot.srt", "Cover.png", "Thumbnail.jpg"):
        shutil.copy2(MASTER / name, out / name)
    shutil.copy2(ROOT / "site/offline.html", out / "Earshot-demo.html")
    subprocess.run(
        [sys.executable, ROOT / "web/remix/build.py", "--example", out / "Earshot-studio.html"],
        cwd=ROOT,
        check=True,
    )
    shutil.copy2(ROOT / "site/session.html", out / "Earshot-listen.html")
    shutil.copy2(ROOT / "site/listen/words/tempest.html", out / "Earshot-tempest.html")
    subprocess.run(
        [sys.executable, ROOT / "web/table_copy.py", out / "Earshot-table.html"],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(
        [sys.executable, ROOT / "web/phone_copy.py", out / "Earshot-phone.html"],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(
        [sys.executable, ROOT / "web/compute/build.py", "--standalone", out / "Earshot-performance.html"],
        cwd=ROOT,
        check=True,
    )
    for sub in ("Checks", "Source", "Upstream", "Credits", "Gallery"):
        (out / sub).mkdir()
    for name in ("LICENSE", "CREDITS.md", "ASSETS.md", "world/ASSETS.md", "video/VOICE_LICENCE.md"):
        dest = out / "Credits" / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        if dest.suffix == ".md":
            dest.write_text(story(ref, ROOT / name))
        else:
            shutil.copy2(ROOT / name, dest)
    shutil.copy2(MASTER / "verification.json", out / "Checks/movie.json")
    shutil.copy2(MASTER / "timeline.json", out / "Checks/timeline.json")
    (out / "Checks/RESULTS.md").write_text(story(ref, FIELD / "RESULTS.md"))
    count = source_zip(out / "Source/Earshot.zip", ref)
    digest = sha(out / "Source/Earshot.zip")
    with zipfile.ZipFile(out / "Source/Earshot.zip") as archive:
        launcher = archive.read("Earshot/bridge/gallery.py").decode("utf-8")
    assert launcher.count('ARCHIVE_SHA = ""') == 1
    (out / "Earshot.py").write_text(launcher.replace('ARCHIVE_SHA = ""', f'ARCHIVE_SHA = "{digest}"'))
    command = out / "Listen.command"
    command.write_text('#!/bin/sh\nset -eu\ncd "$(dirname "$0")"\nexec python3 -I -S Earshot.py "$@"\n')
    command.chmod(0o755)
    drafts = out / "Upstream"
    subprocess.run(
        [sys.executable, ROOT / "web/codelab.py", drafts, "--release", ref, "--claat", claat],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(
        [sys.executable, ROOT / "contributions/prepare.py", drafts, "--release", ref],
        cwd=ROOT,
        check=True,
    )
    verified = read(FIELD / "onnx_example.json")
    assert verified["patch_sha256"] == sha(drafts / "tfgridnet-onnx.patch")
    shutil.copy2(FIELD / "onnx_example.json", drafts / "verification.json")
    (out / "Devpost.md").write_text(story(ref))
    gallery = ROOT / "site/screens/demo"
    captions = ["# Recorded examples", "", "Full-width captures of the recorded app on this revision. The figures use different runs. Each link opens the corresponding example after publication.", ""]
    shots = read(gallery / "captions.json")
    assert len(shots) == 7
    for n, shot in enumerate(shots, 1):
        f = gallery / shot["file"]
        assert re.fullmatch(rf"{n:02d}-[a-z]+\.png", f.name) and f.parent == gallery
        assert shot["sha256"] == sha(f)
        caption = shot["alt"]
        url = SITE + "site/" + shot["url"]
        captions.extend([f"## {f.name}", "", caption, "", f"[Try the example]({url})", ""])
        shutil.copy2(f, out / "Gallery" / f.name)
    (out / "Gallery/Captions.md").write_text("\n".join(captions))
    (out / "YouTube.txt").write_text(description(ref, timeline))
    (out / "Checklist.md").write_text(handoff(ref, proof, checks, count))
    seconds = round(proof["movie"]["seconds"])
    links = []
    for row in timestamps(timeline).splitlines():
        stamp, name = row.split(" ", 1)
        minute, second = map(int, stamp.split(":"))
        links.append(
            f'<li><button data-sec="{minute * 60 + second}"><b>{stamp}</b>{escape(name)}</button></li>'
        )
    headings = "\n".join(links)
    cues = []
    for cue in (out / "Earshot.vtt").read_text().strip().split("\n\n")[1:]:
        _, span, *body = cue.splitlines()
        times = []
        for pos in span.split(" --> "):
            h, m, v = pos.split(":")
            times.append(int(h) * 3600 + int(m) * 60 + float(v))
        cues.append([*times, "\n".join(body)])
    assert len(cues) == timeline["captions"]
    transcript = []
    for a, b, line in cues:
        minute, second = divmod(int(a), 60)
        # Preserve sentence-level accuracy under sub-millisecond seek rounding.
        transcript.append(
            f'<li><button data-sec="{a:.3f}"><b>{minute}:{second:02d}</b>'
            f'<span>{escape(line)}</span></button></li>'
        )
    page = (
        (HERE / "start.html")
        .read_text()
        .replace("{{chapters}}", headings)
        .replace("{{transcript}}", "\n".join(transcript))
        .replace("{{revision}}", ref[:10])
    )
    page = page.replace("{{time}}", f"{seconds // 60}:{seconds % 60:02d}")
    page = page.replace("{{passed}}", str(checks["pass"])).replace("{{failed}}", str(checks["fail"]))
    page = page.replace("{{cues}}", json.dumps(cues).replace("<", r"\u003c"))
    assert "{{" not in page
    for local in re.findall(r'(?:href|src|poster)="([^"]+)"', page):
        if local.startswith(("#", "data:")):
            continue
        assert (out / local).is_file(), local
    (out / "Open Earshot.html").write_text(page)
    details = {
        "local_only": True,
        "revision": ref,
        "source_files": count,
        "source_zip_sha256": digest,
        "movie_sha256": sha(out / "Earshot.mp4"),
        "gate_sha256": sha(FIELD / "gate.jsonl"),
        "gate": checks,
        "offline": {
            path.name: sha(path) for path in sorted(out.glob("Earshot-*.html"))
        },
        "unmet": [r["id"] for r in rows if r["result"].lower() == "fail"],
        "title": TITLE,
        "description_chars": len((out / "YouTube.txt").read_text()),
        "source_media": timeline["sources"],
    }
    (out / "Checks/entry.json").write_text(json.dumps(details, indent=2, allow_nan=False) + "\n")
    items = sorted(p for p in out.rglob("*") if p.is_file())
    manifest = [f"{sha(path)}  {path.relative_to(out)}\n" for path in items]
    (out / "SHA256SUMS").write_text("".join(manifest))
    subprocess.run(
        ["shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=out, check=True, stdout=subprocess.DEVNULL
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("destination", type=Path)
    ap.add_argument("--claat", type=Path, required=True)
    args = ap.parse_args()
    dest = args.destination.resolve()
    if not __debug__ or dest.exists() or not dest.parent.is_dir():
        raise SystemExit("Use a new destination under an existing folder with assertions enabled.")
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("Commit or resolve tracked changes before packaging.")
    revision = git("rev-parse", "HEAD").decode().strip()
    with TemporaryDirectory(prefix=".earshot-package-", dir=dest.parent) as temp:
        packet = Path(temp) / dest.name
        packet.mkdir()
        assemble(packet, revision, args.claat.resolve())
        assert not dest.exists() and revision == git("rev-parse", "HEAD").decode().strip()
        packet.rename(dest)
    print(dest)
