"""Collect windows on the QNX guest in a separate process with read-only inputs."""

import argparse
import contextlib
import hashlib
import io
import secrets
import struct
import subprocess
import sys
import tempfile

import collection as c
import datasets as d
import numpy as np
import reference as ref
import weights

sys.path.insert(0, str(c.ROOT))
from direction.guest import HEADER, SSH, remote

PROGRAM = c.OUT / "classify.qnx"
SEAL = c.OUT / "worker.json"
PHASES = ("reference", "tune", "check", "eval", "generated", "hour")
MODEL = c.OUT / "yamnet.onnx"
# The pinned QNX ORT library prints a CPU vendor line and 629 duplicate-schema
# diagnostics before main. Each names the same ONNX source line twice. Accept
# only this exact preamble, with no other text before the worker's identity.
PREAMBLE = "64d15f41163f2592e45865fa8e6f20de4b00dbf33cc920b161b7925877b51e7d"
SOURCE = (
    "classify.c",
    "run.py",
    "build.sh",
    "export.py",
    "weights.py",
    "datasets.py",
    "PROTOCOL.md",
    "collection.py",
    "reference.py",
    "requirements-reference.txt",
    "development.json",
)


def seal():
    import measure as rule

    record = c.read(c.OUT / "export.json")
    assert record["weights_sha256"] == weights.FILES["yamnet.h5"][1]
    assert record["map_sha256"] == weights.FILES["classes.csv"][1]
    assert record["sha256"] == c.fs.sha(MODEL.read_bytes())
    app = PROGRAM.read_bytes()
    assert app[:6] == b"\x7fELF\x02\x01" and app[18:20] == b"\xb7\x00"
    assert c.read(rule.SEALED) == rule.seal()
    return {
        "program": c.fs.sha(app),
        "model": record,
        "role": HEADER.decode(),
        "ort_startup_sha256": PREAMBLE,
        "files": {name: c.fs.sha((c.HERE / name).read_bytes()) for name in SOURCE},
        "baseline": c.fs.sha(rule.SEALED.read_bytes()),
    }


@contextlib.contextmanager
def helper():
    folder = "/tmp/earshot-second-" + secrets.token_hex(12)
    remote(
        'test "$(uname -sm)" = "QNX QEMU_virt" && test -r /data/earshot/lib/libonnxruntime.so.1.24.4 && umask 077 && mkdir '
        + folder
    )
    try:
        for data, filename, mode in [
            (PROGRAM, "score", "700"),
            (c.fs.OUT / "probe.qnx", "baseline", "700"),
            (MODEL, "network", "400"),
        ]:
            target = f"{folder}/{filename}"
            payload = data.read_bytes()
            cmd = (
                f"umask 077 && cat >{target} && chmod {mode} {target} && openssl dgst -sha256 {target}"
            )
            if remote(cmd, input=payload, timeout=60).stdout.decode().split()[-1] != c.fs.sha(payload):
                raise ValueError(f"Guest copy failed verification for {filename}")
        yield folder
    finally:
        remote(f"rm -f {folder}/network {folder}/score {folder}/baseline && rmdir {folder}")


def transmit(where, source):
    result = subprocess.run(SSH + [where], stdin=source, capture_output=True, timeout=1800, check=False)
    if "/score " in where:
        prefix, role, metrics = result.stderr.partition(HEADER)
        if not role or c.fs.sha(prefix) != PREAMBLE:
            raise RuntimeError(("Unrecognized ORT startup", c.fs.sha(prefix), prefix[:256]))
        result.stderr = role + metrics
    if result.returncode or result.stderr.splitlines()[:1] != [HEADER]:
        raise RuntimeError((result.returncode, result.stderr[:400]))
    return result


def baseline(phase, folder, out):
    if phase == "eval":
        assert (
            c.fs.sha((c.fs.OUT / "guest.bin").read_bytes())
            == c.read(c.fs.OUT / "guest.json")["responses_sha256"]
        )
        return (c.fs.OUT / "guest.bin").read_bytes()
    src = out / "inputs.bin"
    with src.open("rb") as stream:
        result = transmit(folder + "/baseline", stream)
    assert result.stderr.strip() == HEADER and result.stdout[:4] == b"EAR1"
    c.save(out / "baseline.bin", result.stdout)
    return result.stdout


def tape(stream, phase):
    digest = hashlib.sha256()
    catalog = []
    for ordinal, samples in d.feed(phase):
        packet = d.message(ordinal, samples)
        stream.write(packet)
        digest.update(packet)
        catalog.append([ordinal, len(samples)])
    stream.seek(0)
    return digest.hexdigest(), catalog


def parse(raw, catalog, width=7):
    data = io.BytesIO(raw)
    assert data.read(8) == b"EAR2" + struct.pack("<I", width)
    dtype = np.dtype([("ns", "<u8"), ("scores", "<f4", (width,))])
    for sid, n in catalog:
        assert data.read(8) == struct.pack("<II", sid, n)
        count = n // d.STEP
        x = np.frombuffer(data.read(count * dtype.itemsize), dtype)
        assert len(x) == count and (x["ns"] > 0).all()
        s = x["scores"]
        assert np.isfinite(s).all() and (s >= 0).all() and (s <= 1).all()
        yield x
    assert not data.read(1)


def control(folder, cmd):
    source = d.REFERENCE / "input.bin"
    with source.open("rb") as stream:
        brief = transmit(cmd + "events " + folder + "/network", stream)
    return brief.stdout


def reference(out, folder, cmd, records, catalog):
    results = np.concatenate(records)
    truth = np.fromfile(out / "truth.f32", dtype="<f4").reshape(-1, 521)
    scores = ref.diff(truth, results["scores"])
    ref.require(scores, c.read(out / "conversion.json")["bands"])
    short = control(folder, cmd)
    subset = np.concatenate(list(parse(short, catalog)))["scores"]
    assert np.array_equal(subset, results["scores"][:, list(weights.SIREN + weights.HORN)])
    c.save(out / "subset.bin", short)
    return {"comparison": scores, "mapping_sha256": c.fs.sha(short)}


def execute(phase):
    import measure as rule

    if c.read(SEAL) != seal():
        raise RuntimeError("Rebuild and verify the guest worker")
    out = c.OUT / phase
    out.mkdir(exist_ok=True)
    if (out / "receipt.json").exists():
        raise FileExistsError(f"Retaining first {phase} result")
    full = phase == "reference"
    if not full:
        verify = c.read(d.REFERENCE / "receipt.json")
        assert verify["worker"] == c.fs.sha(SEAL.read_bytes())
        ref.require(verify["comparison"], c.read(d.REFERENCE / "conversion.json")["bands"])
    with tempfile.TemporaryFile(dir=c.OUT) as source:
        digest, catalog = tape(source, phase)
        print(
            "Prepared", phase, len(catalog), sum(n // d.STEP for _, n in catalog), "windows", flush=True
        )
        before = rule.prepared()
        with helper() as folder:
            cmd = (
                "export LD_LIBRARY_PATH=/data/earshot/lib:/proc/boot:/system/lib; exec "
                + folder
                + "/score "
            )
            extra = {}
            if phase in ("tune", "check", "eval"):
                base = baseline(phase, folder, out)
                extra = {"rules": c.fs.sha(base)}
            result = transmit(
                cmd + ("reference" if full else "events") + " " + folder + "/network", source
            )
            c.save(out / "decisions.bin", result.stdout)
            records = list(parse(result.stdout, catalog, 521 if full else 7))
            lines = result.stderr.decode().strip().splitlines()
            assert len(lines) == 3 and lines[1].startswith("load_ns=")
            startup = int(lines[1].split("=")[1])
            assert startup > 0
            ticks = sum(map(len, records))
            assert lines[2] == f"frames={sum(n for _, n in catalog)} windows={ticks}"
            if full:
                extra = reference(out, folder, cmd, records, catalog)
        assert rule.prepared() == before
        proof = dict(
            phase=phase,
            worker=c.fs.sha(SEAL.read_bytes()),
            deployment=before,
            source=digest,
            windows=ticks,
            catalog=catalog,
            load_ns=startup,
            received=c.fs.sha(result.stdout),
            **extra,
        )
        if phase not in ("reference", "tune"):
            proof["thresholds"] = c.fs.sha((c.HERE / "thresholds.json").read_bytes())
        c.lock(out / "receipt.json", proof)
        t = np.concatenate([x["ns"] for x in records])
        print(
            phase,
            len(t),
            "p50/p99/max ms",
            np.percentile(t, [50, 99, 100]) / 1e6,
            "late",
            int((t > d.BUDGET).sum()),
            extra,
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("seal", *PHASES))
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run with checks enabled.")
    if args.phase == "seal":
        c.lock(SEAL, seal())
    else:
        execute(args.phase)
