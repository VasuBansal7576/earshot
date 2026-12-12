"""Optional cold-build cache. Only pinned, original public downloads are eligible.

Never reuse extracted files, scene mixes, configuration state, SDK packages from
the local installation, measurement outputs or generated model exports.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = "downloads.json"


def inventory():
    # Import only the tiny download ledgers. No network calls or ML dependencies.
    old = sys.path[:]
    try:
        sys.path[:0] = [str(ROOT / "models"), str(ROOT / "models/qnx_ort")]
        from app_inputs import ARCHIVE
        from fetch_prebuilt import packages
        from fetch_voice import FILES
    finally:
        sys.path[:] = old
    models = json.loads((ROOT / "models/app_inputs.json").read_bytes())
    inputs = {f"models/downloads/{name}": digest for name, digest in models.items()}
    inputs["models/downloads/quality/mini.tar.gz"] = ARCHIVE
    for name, (_, digest) in FILES.items():
        inputs[f"models/out/voice/{name}"] = digest
    for p in packages():
        inputs["models/qnx_ort/packages/apk/" + Path(p["url"]).name] = p["sha256"]
    for name, digest in json.loads((ROOT / "world/source_manifest.json").read_bytes())[
        "sha256"
    ].items():
        dest = "models/downloads/test-clean.tar.gz" if name == "test-clean.tar.gz" else "world/" + name
        inputs[dest] = digest

    allowed = (
        r"models/downloads/(?:small|big|big5|big20|mlp5)/(?:config\.json|checkpoints/(?:best|last)\.pt)",
        r"models/downloads/(?:quality/mini|test-clean)\.tar\.gz",
        r"models/out/voice/(?:speaker|sepformer)\.onnx",
        r"models/qnx_ort/packages/apk/[\w.+-]+\.apk",
        r"world/assets/cipic/(?:hrir_(?:003|021|165)\.mat|read_me\.txt)",
        r"world/assets/freesound/\w+\.mp3",
    )
    if len(inputs) != 120 or any(
        not re.fullmatch("|".join(allowed), name) or not re.fullmatch("[a-f0-9]{64}", digest)
        for name, digest in inputs.items()
    ):
        raise ValueError("Review the expected public download list")
    return inputs


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def verified_copy(source, dest, digest):
    if source.resolve() != source or not source.is_file():
        raise ValueError("Expected original regular download: " + str(source))
    if dest.resolve() != dest or dest.exists() or dest.is_symlink():
        raise ValueError("Preserved existing or redirected destination: " + str(dest))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        f = Path(tmp) / "copy"
        if sys.platform == "darwin":
            subprocess.run(["/bin/cp", "-c", str(source), str(f)], check=True)
        else:
            shutil.copyfile(source, f)
        if f.samefile(source) or sha256(f) != digest:
            raise ValueError("Preserved a mismatched cached download: " + str(source))
        # Publish only if the destination is still free. The temporary name is
        # removed at context exit. This file never shares an inode with source.
        os.link(f, dest)
    return dest.stat().st_size


def seed(root, dest, enabled):
    copied = {}
    expected = inventory()
    if enabled:
        for name, digest in sorted(expected.items()):
            source = root / name
            if source.exists() or source.is_symlink():
                copied[name] = verified_copy(source, dest / name, digest)
    with (dest / RECEIPT).open("x") as f:
        json.dump({"expected": expected, "cached_bytes": copied}, f, sort_keys=True, indent=2)
        f.write("\n")
    print(
        f"Verified and reused {len(copied)} of {len(expected)} original downloads "
        f"({sum(copied.values()):,} bytes). Other inputs will be fetched.",
        flush=True,
    )


def check(record):
    expected = inventory()
    copied = record["cached_bytes"]
    if (
        set(record) != {"expected", "cached_bytes"}
        or record["expected"] != expected
        or not isinstance(copied, dict)
        or any(k not in expected or type(n) is not int or n <= 0 for k, n in copied.items())
    ):
        raise ValueError("Inconsistent pinned download receipt")
    return {"eligible": len(expected), "reused": len(copied), "bytes": sum(copied.values())}
