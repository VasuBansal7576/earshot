"""Bind test results to the deployed files without distributing a licensed image."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "qnx/build/real-real-ort"
RECORD = ROOT / "docs/evidence/field/build.json"
SOURCE = (
    "core/*.c", "core/*.h", "qnx/include/*.h", "qnx/src/*.c", "qnx/src/*.h",
    "qnx/Makefile.guest", "qnx/secure/earshot.policy", "qnx/workers.plms",
    "qnx/start.sh", "qnx/stop.sh", "models/agc.h", "models/qnx_ort/ort_engine.c",
    "models/qnx_ort/tracks.c", "models/qnx_ort/*.h", "models/qnx_ort/build_qnx.sh",
    "models/qnx_ort/prepare_production.py", "models/qnx_ort/production/selection.json"
)
PROGRAMS = "ai ai-big ai-small chaos clock ctl io out safety studio supervisor trace".split()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source_files():
    return {str(p.relative_to(ROOT)): sha(p.read_bytes())
            for pattern in SOURCE for p in sorted(ROOT.glob(pattern))}


def guest_files():
    files = {f"earshot-{p}": BUILD / f"earshot-{p}" for p in PROGRAMS}
    files.update({name: ROOT / "qnx" / name for name in ("start.sh", "stop.sh", "workers.plms")})
    files["runtime.conf"] = BUILD / "runtime.conf"
    files["index.html"] = ROOT / "phone/index.html"
    result = {name: sha(p.read_bytes()) for name, p in files.items()}
    # Compare the actual extracted models and shared libraries, not a tar timestamp.
    with tarfile.open(ROOT / "models/qnx_ort/production.tar") as bundle:
        for item in bundle:
            if item.isfile() and item.name.startswith(("models/", "lib/")):
                result[item.name] = sha(bundle.extractfile(item).read())
    return result


def verify_guest(ssh, expected):
    import shlex
    names = sorted(expected)
    cmd = "cd /data/earshot && tar -cf - " + " ".join(map(shlex.quote, names))
    received = {}
    with subprocess.Popen(ssh + [cmd], stdout=subprocess.PIPE) as child:
        with tarfile.open(mode="r|", fileobj=child.stdout) as archive:
            for item in archive:
                if item.isfile():
                    received[item.name] = sha(archive.extractfile(item).read())
        child.stdout.read()
        if child.wait(timeout=15):
            raise RuntimeError("Cannot read deployed files")
    differences = [name for name in names if received.get(name) != expected[name]]
    if differences:
        raise RuntimeError("Deployed file mismatch " + ", ".join(differences))
    return subprocess.check_output(ssh + ["uname -srm"], text=True).strip()


def check():
    if not RECORD.is_file():
        return ["missing build record"]
    record = json.loads(RECORD.read_text())
    paths = source_files()
    saved = record["source"]
    problems = sorted(name for name in paths.keys() | saved.keys() if saved.get(name) != paths.get(name))
    if not all(record["deployed"].get("earshot-" + p) for p in PROGRAMS):
        problems.append("incomplete programs")
    if set(record["verified_guests"]) != {"appliance", "development"}:
        problems.append("unverified deployment")
    for selection in json.loads((ROOT / "models/qnx_ort/production/selection.json").read_text()):
        key = selection["model_dir"] + "/" + selection["model"] + "-last.onnx"
        if record["deployed"].get(key) != selection["sha256"]:
            problems.append(key)
    return problems


def record():
    if RECORD.exists():
        raise FileExistsError("Kept the existing deployment record. Run make qualify for a new measurement.")
    from cold_boot import SSH as appliance, VM
    from acceptance import SSH as development
    expected = guest_files()
    verified = {}
    for label, ssh in (("development", development), ("appliance", appliance)):
        verified[label] = verify_guest(ssh, expected)
        print("Matched", len(expected), "files on", label, verified[label], flush=True)
    data = {
        "utc": datetime.now(timezone.utc).isoformat(),
        "hash": "SHA-256", "source": source_files(), "deployed": expected,
        "verified_guests": verified, "appliance_ifs": sha((VM / "ifs.bin").read_bytes()),
        "scope": "Guest app, engine, extracted libraries and models. The HTML is the snapshot at capture. Independent presentation changes are excluded from source checks."
    }
    with RECORD.open("x") as out:
        out.write(json.dumps(data, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="compare both running QNX images against the local build")
    if parser.parse_args().record:
        record()
    problems = check()
    if problems:
        raise SystemExit("Changed since the recorded build: " + ", ".join(problems))
    print("Recorded runtime sources and model selections match.")
