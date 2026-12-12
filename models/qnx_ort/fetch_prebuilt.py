"""Use the 90 recorded QNX ARM64 packages and verify the ELF dependency closure.

The ledger contains checksums of reproducible inputs, not vendor signatures.
No package installation, guest access or SDK edits. Use Python 3.11.4 or newer.
"""

import argparse
import hashlib
import json
import re
import shutil
import struct
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARCH = "aarch64"
LICENSE_HASH = "2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c"


def packages():
    seen = set()
    for line in (ROOT / "PACKAGES.md").read_text().splitlines():
        if "[APK]" not in line:
            continue
        cols = [col.strip() for col in line.split("|")[1:-1]]
        key, licence, count, checksum, link = cols
        name, version = key.split()
        url = link.removeprefix("[APK](").removesuffix(")")
        if name in seen or not re.fullmatch(
            r"https://repo[.]oss[.]qnx[.]com/[0-9.]+/(?:core|extra)/aarch64/"
            + re.escape(f"{name}-{version}.apk"),
            url,
        ):
            raise ValueError("Unexpected ledger entry " + key)
        seen.add(name)
        yield {
            "name": name,
            "version": version,
            "license": licence,
            "url": url,
            "bytes": int(count),
            "sha256": checksum.strip("`"),
            "arch": ARCH,
            "repo": url.split(".com/")[1].split("/aarch64")[0],
        }
    if len(seen) != 90:
        raise ValueError("Incomplete package ledger")


def get(rec, offline):
    path = ROOT / "packages/apk" / Path(rec["url"]).name
    if path.exists():
        if (
            path.stat().st_size != rec["bytes"]
            or hashlib.sha256(path.read_bytes()).hexdigest() != rec["sha256"]
        ):
            raise ValueError(f"Unexpected cached package, left untouched: {path}")
    else:
        if offline:
            raise FileNotFoundError(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(rec["url"], timeout=90) as r:
            data = r.read(rec["bytes"] + 1)
        if len(data) != rec["bytes"] or hashlib.sha256(data).hexdigest() != rec["sha256"]:
            raise ValueError(f"Unexpected package: {path.name}")
        with path.open("xb") as output:
            output.write(data)
    return path


def needed(path):
    data = path.read_bytes()
    if data[:4] != b"\x7fELF":
        return []
    assert data[4:6] == b"\x02\x01", (path, "need ELF64LE")
    e = struct.unpack_from("<16sHHIQQQIHHHHHH", data)
    assert e[2] == 183, (path, "notAarch64", e[2])
    phoff = e[5]
    phents = e[9]
    phnum = e[10]
    loads = []
    dynamic = None
    for i in range(phnum):
        h = struct.unpack_from("<IIQQQQQQ", data, phoff + i * phents)
        if h[0] == 1:
            loads.append(h)
        if h[0] == 2:
            dynamic = h
    if dynamic is None:
        return []
    tags = []
    for off in range(dynamic[2], dynamic[2] + dynamic[5], 16):
        tag, val = struct.unpack_from("<qQ", data, off)
        if tag == 0:
            break
        tags.append((tag, val))
    tab = next((v for t, v in tags if t == 5), None)
    if tab is None:
        return []
    segment = next(h for h in loads if h[3] <= tab < h[3] + h[5])
    stroff = segment[2] + tab - segment[3]
    out = []
    for t, v in tags:
        if t == 1:
            off = stroff + v
            end = data.index(0, off)
            out.append(data[off:end].decode())
    return out


def unpack(apk, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(apk) as t:
        members = [
            m
            for m in t.getmembers()
            if not m.name.startswith(".")
            and not Path(m.name).is_absolute()
            and ".." not in Path(m.name).parts
        ]
        t.extractall(dest, members=members, filter="data")
    return dest


def install(src, dest, offline):
    if dest.is_symlink() or dest.exists():
        same = (
            dest.is_symlink() and src.is_symlink() and dest.readlink() == Path(src.readlink().name)
            if src.is_symlink()
            else not dest.is_symlink() and dest.is_file() and dest.read_bytes() == src.read_bytes()
        )
        if not same:
            raise ValueError("Preserved different content in " + str(dest))
        return
    if offline:
        raise FileNotFoundError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        dest.symlink_to(src.readlink().name)
    else:
        shutil.copyfile(src, dest)


def main(offline):
    licence = ROOT / "LICENSE-ORT"
    if hashlib.sha256(licence.read_bytes()).hexdigest() != LICENSE_HASH:
        raise ValueError("Unexpected ONNX Runtime licence")
    install(licence, ROOT / "downloads/onnxruntime-LICENSE", offline)

    records = list(packages())
    sdproot = Path.home() / "qnx800/target/qnx/aarch64le"
    sdp = {p.name: str(p) for d in ["lib", "usr/lib"] for p in (sdproot / d).glob("*.so*")}
    have = {}
    required = set()
    lib = ROOT / "bundle/lib"
    with tempfile.TemporaryDirectory() as stage:
        for r in records:
            key = Path(r["url"]).stem
            path = unpack(get(r, offline), Path(stage) / key)
            if r["name"] == "onnxruntime-dev":
                for p in (path / "usr/include").rglob("*"):
                    if p.is_file():
                        install(p, ROOT / "packages/extract" / key / p.relative_to(path), offline)
                # qcc links the versioned library directly. The SDK's unversioned
                # linker alias isn't part of the measured runtime bundle.
                continue
            for p in sorted((path / "usr/lib").glob("*.so*")):
                if not (p.is_symlink() or p.is_file()):
                    continue
                if p.name in have:
                    raise ValueError("Duplicate runtime library " + p.name)
                have[p.name] = str(p.relative_to(stage))
                if p.is_symlink():
                    required.add(p.readlink().name)
                else:
                    required.update(needed(p))
        missing = sorted(required - have.keys() - sdp.keys())
        if missing or len(have) != 106:
            raise ValueError(f"Expected 106 runtime libraries, found {len(have)}. Unresolved {missing}")
        if lib.exists() and any(p.name not in have for p in lib.iterdir()):
            raise ValueError("Unexpected file in " + str(lib))
        for so, name in have.items():
            install(Path(stage) / name, lib / so, offline)
    header = (
        ROOT / "packages/extract/onnxruntime-dev-1.24.4-r0/usr/include/onnxruntime/onnxruntime_c_api.h"
    )
    if not header.is_file():
        raise FileNotFoundError(header)
    manifest = {
        "source": "QNX official public APK repository",
        "architecture": ARCH,
        "root": next(r for r in records if r["name"] == "onnxruntime"),
        "packages": records,
        "satisfied_by_sdk_pending_guest_verification": sorted(required - have.keys()),
        "unresolved": missing,
        "libraries": have,
        "binary_elf_machine": 183,
        "bundled_library_count": len(have),
        "total_apk_bytes": sum(r["bytes"] for r in records),
    }
    if not offline:
        (ROOT / "packages/manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(
        "Verified", len(records), "packages,", len(have), "libraries, ONNX Runtime headers and licence."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Verify an existing build without network access or edits"
    )
    if not __debug__:
        parser.error("Run without Python optimization")
    main(parser.parse_args().check)
