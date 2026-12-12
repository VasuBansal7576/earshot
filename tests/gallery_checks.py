"""Check the standard-library room on disk and inside a small, compressed source ZIP."""

import hashlib
import http.client
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import gallery

media = {
    "/": "text/html",
    "/listen/cafe.mp4": "video/mp4",
    "/audio/room/14s-0.mp3": "audio/mpeg",
    "/listen/front.wasm": "application/wasm",
    "/docs/evidence/field/RESULTS.md": "text/plain",
    "/direction/FINDINGS.md": "text/plain",
    "/studio.html": "text/html",
}


def trials(archive):
    with gallery.Gallery(archive) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        worker.start()
        try:

            def fetch(route, method="GET", **headers):
                client = http.client.HTTPConnection(server.authority, timeout=4)
                try:
                    client.request(method, route, headers=headers)
                    with client.getresponse() as response:
                        return response.status, response.headers, response.read()
                finally:
                    client.close()

            for route, kind in media.items():
                data = gallery.disk_path(route).read_bytes()
                for method in ("GET", "HEAD"):
                    status, headers, content = fetch(route + "?scene=14", method, Origin=server.origin)
                    assert (status, headers.get_content_type()) == (200, kind)
                    assert int(headers["Content-Length"]) == len(data)
                    assert content == (data if method == "GET" else b"")
                    assert ("max-age" in headers["Cache-Control"]) == bool(archive)
                if route == "/":
                    assert b"data-local=" not in data and b"listen/local.js" not in data
            video = "/listen/cafe.mp4"
            data = gallery.disk_path(video).read_bytes()
            n = len(data)
            for header, start, end in [
                ("0-1", 0, 2),
                ("73-398", 73, 399),
                ("-50", n - 50, n),
                ("33-", 33, n),
                ("0-99999999", 0, n),
            ]:
                status, headers, content = fetch(video, Range="bytes=" + header)
                assert status == 206 and content == data[start:end]
                assert headers["Content-Range"] == f"bytes {start}-{end - 1}/{n}"
                assert int(headers["Content-Length"]) == len(content)
            for invalid in ("bytes=3-0", "bytes=-0", "bytes=-", f"bytes={n}-", "bytes=0-4,6-9"):
                status, headers, content = fetch(video, Range=invalid)
                assert status == 416 and headers["Content-Range"] == f"bytes */{n}" and not content
            for route in (
                "/process",
                "/status",
                "/listen",
                "/model/small",
                "/control",
                "/bridge/gallery.py",
            ):
                assert fetch(route)[0] == 404
            assert fetch("/", Host="example.invalid")[0] == 403
            assert fetch("/", Origin="https://example.invalid")[0] == 403
            assert fetch("/process", "POST")[0] == 501
        finally:
            server.shutdown()
            worker.join(3)
            assert not worker.is_alive()


def main():
    if not __debug__:
        raise SystemExit("Enable assertions.")
    trials(None)
    with TemporaryDirectory(prefix="earshot gallery ") as directory:
        kit = Path(directory)
        source = kit / "Source/Earshot.zip"
        source.parent.mkdir()
        with zipfile.ZipFile(source, "x", compression=zipfile.ZIP_DEFLATED) as a:
            for route in media:
                a.write(gallery.disk_path(route), "Earshot/" + gallery.resource(route))
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        src = Path(gallery.__file__)
        launcher = kit / "Earshot.py"
        launcher.write_text(src.read_text().replace('ARCHIVE_SHA = ""', f'ARCHIVE_SHA = "{digest}"'))
        assert launcher.read_text().count(digest) == 1
        gallery.ARCHIVE_SHA, gallery.__file__ = digest, str(launcher)
        try:
            with gallery.archive() as data:
                assert data is not None
                trials(data)
        finally:
            gallery.ARCHIVE_SHA, gallery.__file__ = "", str(src)
        assert not (kit / "Earshot").exists()
        with source.open("ab") as out:
            out.write(b"x")
        check = subprocess.run(
            [sys.executable, "-I", "-S", launcher, "--no-open"],
            check=False,
            timeout=4,
            text=True,
            capture_output=True,
        )
        assert check.returncode != 0 and "does not match" in check.stderr
    print(
        "PASS recorded room from disk and ZIP, audio seeking, inactive live routes and changed ZIP rejection"
    )


if __name__ == "__main__":
    main()
