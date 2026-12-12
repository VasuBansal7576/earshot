"""Recreate the guest libraries without an SDK change, downloads or a running VM."""

import hashlib
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "models/qnx_ort"))
import fetch_prebuilt as bundle


def contents(folder):
    return {
        p.name: ("link", str(p.readlink()))
        if p.is_symlink()
        else ("sha256", hashlib.sha256(p.read_bytes()).hexdigest())
        for p in folder.iterdir()
    }


def reject(path):
    before = path.read_bytes()
    altered = bytes([before[0] ^ 1]) + before[1:]
    path.write_bytes(altered)
    try:
        bundle.main(False)
    except ValueError as exc:
        if str(path) not in str(exc) or path.read_bytes() != altered:
            raise
    else:
        raise AssertionError(f"Unexpected input accepted: {path}")
    finally:
        path.write_bytes(before)


def check():
    root = bundle.ROOT
    with TemporaryDirectory() as folder, patch("urllib.request.urlopen", side_effect=AssertionError):
        scratch = Path(folder)
        for name in ("PACKAGES.md", "LICENSE-ORT"):
            shutil.copyfile(root / name, scratch / name)
        shutil.copytree(root / "packages/apk", scratch / "packages/apk")
        with patch.object(bundle, "ROOT", scratch):
            bundle.main(False)
            assert contents(scratch / "bundle/lib") == contents(root / "bundle/lib")
            bundle.main(True)
            reject(scratch / "packages/apk/onnxruntime-dev-1.24.4-r0.apk")
            reject(scratch / "bundle/lib/libonnxruntime.so.1.24.4")
            bundle.main(True)
        print(
            "PASS empty destination, identical libraries and aliases, offline verification and two changed inputs"
        )


if __name__ == "__main__":
    check()
