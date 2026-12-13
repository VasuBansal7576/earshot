"""Play the public recordings from a checkout or the entry ZIP using only Python 3.9+.

The packager embeds the source digest in its copy. No archive is extracted or
executed. This server never opens the live bridge or connects to a QNX guest.
"""

import argparse
import hashlib
import re
import webbrowser
import zipfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ARCHIVE_SHA = ""
ROOT = Path(__file__).resolve().parents[1]
PUBLIC = {
    "/" + p
    for p in (
        "README.md",
        "BUILD.md",
        "CREDITS.md",
        "LIMITS.md",
        "docs/CODELAB.md",
        "docs/PLAYBACK.md",
        "world/ASSETS.md",
        "qnx/HASPI_CAPTURE_REPORT.md",
        "qnx/REPORT.md",
        "qnx/evidence/shipping/summary.json",
        "qnx/evidence/acceptance-summary.json",
        "core/REPORT.md",
        "models/REPORT.md",
        "hearing/REPORT.md",
        "docs/evidence/handoff.csv",
        "docs/evidence/scores.csv",
        "docs/evidence/summary.json",
        "docs/evidence/full/gate.jsonl",
        "qnx/workers.plms",
        "direction/PROTOCOL.md",
        "direction/TURNS.md",
        "web/kitchen/PROTOCOL.md",
        "web/kitchen/RESULTS.md",
        "recovery/PROTOCOL.md",
        "recovery/RESULTS.md",
        "docs/evidence/field/recovery/summary.json",
        "docs/evidence/field/recovery/boot-1.zip",
        "docs/evidence/field/recovery/boot-2.zip",
        "docs/evidence/field/recovery/boot-3.zip",
        "docs/evidence/field/recovery/boot-4.zip",
        "docs/evidence/field/kitchen/after.csv",
        "docs/evidence/field/kitchen/summary.json",
        "docs/evidence/field/kitchen/comparison.zip",
        "direction/TABLE.md",
        "direction/TABLE_RESULTS.md",
        "docs/evidence/field/table/summary.json",
        "docs/evidence/field/table/receipts.json",
        "direction/CONVERSATION.md",
        "direction/CONVERSATION_RESULTS.md",
        "direction/WITHOUT_SIREN.md",
        "direction/WITHOUT_SIREN_RESULTS.md",
        "direction/OPENINGS.md",
        "docs/evidence/field/without-siren/openings.zip",
        "docs/evidence/field/without-siren/summary.json",
        "docs/evidence/field/without-siren/paired.csv",
        "docs/evidence/field/without-siren/traces.zip",
        "docs/evidence/field/without-siren/captures.jsonl",
        "docs/evidence/field/without-siren/scores.csv",
        "direction/FINDINGS.md",
        "infra/hvf/README.md",
        "docs/evidence/field/loaded/README.md",
        "docs/evidence/field/stream.ns.gz",
        "docs/evidence/field/clocks/ticks.json.gz",
        "docs/TRANSFERS.md",
        "docs/evidence/field/transfers/results.json",
        "docs/evidence/field/transfers/times.json.gz",
        "docs/FADERS.md",
        "docs/evidence/field/recordings.bin.gz",
        "docs/evidence/field/conversation_traces.zip",
        "world/recordings/PROTOCOL.md",
        "world/recordings/clips.json",
        "world/recordings/readers/PROTOCOL.md",
        "world/recordings/readers/RESULTS.md",
        "docs/evidence/field/readers/summary.json",
        "docs/evidence/field/readers/parts.csv",
        "docs/evidence/field/readers/decisions.gz",
        "world/recordings/README.md",
        "world/recordings/second/README.md",
        "world/recordings/second/PROTOCOL.md",
        "world/recordings/second/development.json",
        "docs/evidence/field/second/summary.json",
        "docs/evidence/field/second/clips.csv",
        "docs/evidence/field/second/windows.zip",
        "models/c_infer/accelerate/PROTOCOL.md",
        "models/c_infer/accelerate/ENDURANCE.md",
        "docs/evidence/field/native/summary.json",
        "docs/evidence/field/native/steps.json",
        "docs/evidence/field/native/1-ort.ns.gz",
        "docs/evidence/field/native/2-neon.ns.gz",
        "docs/evidence/field/native/3-neon.ns.gz",
        "docs/evidence/field/native/4-ort.ns.gz",
        "docs/FADER_RESULTS.md",
        "docs/RESERVE.md",
        "docs/GRADUAL.md",
        "docs/LONG_PLAYBACK.md",
        "captions/PROTOCOL.md",
        "captions/RESULTS.md",
        "docs/evidence/field/words/lookup.json",
        "docs/evidence/field/words/tokens.jsonl.gz",
        "docs/evidence/field/listening/summary.json",
        "docs/evidence/field/listening/stream.json.gz",
        "docs/evidence/field/native/long/endurance.json",
        "docs/evidence/field/native/long/returns.ns.gz",
        "docs/WORDS.md",
        "docs/LISTENING_SESSION.md",
        "docs/LAST_TAKE.md",
        "docs/LOOP.md",
        "docs/LISTEN_TO_DELAY.md",
        "docs/BUFFERS.md",
        "ASSETS.md",
        "docs/evidence/recheck/summary.json",
        "docs/evidence/recheck/measures.zip",
        "docs/evidence/field/quiet/returns.ns.gz",
        "docs/evidence/field/soak/returns.ns.gz",
    )
}

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".csv": "text/csv; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".log": "text/plain; charset=utf-8",
    ".jsonl": "text/plain; charset=utf-8",
    ".wasm": "application/wasm",
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".wav": "audio/wav",
    ".mp4": "video/mp4",
    ".png": "image/png",
    ".gz": "application/gzip",
    ".zip": "application/zip",
}


def resource(url):
    """One public file map for both the recorded and live listening rooms."""
    if url in PUBLIC or re.fullmatch(
        r"/docs/evidence/(?:full|revision(?:/soak)?|field(?:/(?:soak|quiet|clocks|982451(?:-unity)?))?)/"
        r"[A-Za-z0-9_-]+\.(?:md|csv|json|jsonl|log)",
        url,
    ):
        return url[1:]
    if url == "/":
        return "site/index.html"
    if re.fullmatch(
        r"/(?:[a-z-]+\.html|data\.json|DATA_SCHEMA\.md|(?:listen|audio|screens)/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*)",
        url,
    ):
        return "site" + url
    return None


def disk_path(url):
    member = resource(url)
    if member:
        path = ROOT / member
        if path.is_file() and path.resolve() == path:
            return path
    return None


@contextmanager
def archive():
    if not ARCHIVE_SHA:
        yield None
        return
    source = Path(__file__).resolve().parent / "Source/Earshot.zip"
    digest = hashlib.sha256()
    with source.open("rb") as file:
        for piece in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(piece)
        if digest.hexdigest() != ARCHIVE_SHA:
            raise SystemExit(
                "The source ZIP does not match this launcher. Use both from the same entry kit."
            )
        with zipfile.ZipFile(file) as data:
            yield data


def open_asset(data, url):
    if data is None:
        path = disk_path(url)
        if path:
            return path, path.stat().st_size, path.open("rb")
    else:
        member = resource(url)
        if member:
            name = "Earshot/" + member
            try:
                info = data.getinfo(name)
            except KeyError:
                return None
            if not info.is_dir():
                return Path(member), info.file_size, data.open(info)
    return None


def span(value, length):
    """Single byte ranges for media seeking, with an exclusive end."""
    if not value:
        return 0, length
    match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", value)
    if match:
        first, last = match.groups()
        if first:
            start = int(first)
            end = min(length, int(last) + 1) if last else length
        elif last:
            start, end = max(length - int(last), 0), length
        else:
            return None
        if start < end:
            return start, end
    return None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        try:
            self.serve()
        except (BrokenPipeError, ConnectionResetError):
            # Switching a recording or seeking can cancel an in-flight response.
            pass

    do_HEAD = do_GET

    def serve(self):
        if self.headers.get_all("Host") != [self.server.authority]:
            return self.send_error(403)
        if self.headers.get("Origin", self.server.origin) != self.server.origin:
            return self.send_error(403)
        item = open_asset(self.server.data, self.path.partition("?")[0])
        if not item:
            return self.send_error(404)
        path, length, file = item
        with file:
            value = self.headers.get("Range")
            region = span(value, length)
            if region is None:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{length}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            start, end = region
            self.send_response(206 if value else 200)
            if value:
                self.send_header("Content-Range", f"bytes {start}-{end - 1}/{length}")
            self.send_header("Content-Length", str(end - start))
            self.send_header("Content-Type", MIME.get(path.suffix, "application/octet-stream"))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Cache-Control", "private, max-age=600" if self.server.data else "no-store"
            )
            self.end_headers()
            if self.command == "HEAD":
                return
            if start:
                file.seek(start)
            left = end - start
            while left:
                block = file.read(min(left, 128 * 1024))
                if not block:
                    return
                self.wfile.write(block)
                left -= len(block)


class Gallery(ThreadingHTTPServer):
    request_queue_size = 64

    def __init__(self, data):
        super().__init__(("127.0.0.1", 0), Handler)
        self.data = data
        self.authority = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.authority}"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--no-open", action="store_true")
    args = cli.parse_args()
    try:
        with archive() as source, Gallery(source) as app:
            print("Earshot recordings. Press Control-C to close.", flush=True)
            print(app.origin + "/", flush=True)
            if not args.no_open:
                webbrowser.open(app.origin + "/")
            app.serve_forever()
    except KeyboardInterrupt:
        pass
