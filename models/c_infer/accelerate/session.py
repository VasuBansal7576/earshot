"""Try the verified Arm workers in a private appliance. No ordinary guest endpoints."""

import argparse
import asyncio
import signal
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import endurance_trial as test
import measure as m

sys.path.insert(0, str(m.ROOT / "bridge"))
import listening_room as room
import live


def material():
    if not __debug__ or m.SSH[2] != "2233" or live.Guest.ARM.audio != 7100:
        raise RuntimeError("Use the private trial configuration with checks enabled.")
    verified = test.paired()["files"]
    files = {"earshot-ctl": m.BIN / "earshot-ctl", "lib/libai_neon.so": m.BIN / "libai_neon.so"}
    for name in ("ai", "ai-big", "ai-small"):
        files["earshot-" + name] = m.BIN / "earshot-ai"
    for name in m.MODELS:
        files[f"models/{name}/{name}.weights"] = m.check_sources(name)[0]
    if any(path.is_symlink() or not path.is_file() for path in files.values()):
        raise FileNotFoundError("Missing Arm worker. Run make arm-build on a provisioned Mac.")
    if {key: m.digest(path) for key, path in files.items()} != verified:
        raise ValueError("The local worker or weights differ from the verified four-boot comparison.")
    return verified


@contextmanager
def appliance():
    verified = material()
    print("Starting a temporary QNX guest. Allow about 20 seconds.", flush=True)
    with (
        tempfile.TemporaryDirectory(prefix="earshot-try-") as temp,
        m.isolated(Path(temp), "A") as identity,
    ):
        assert identity["stock"] and identity["spin_us"] == 250
        before = m.stats()
        assert (
            before["blocks"] == 0 and not before["streaming"] and before["engine"] == m.ENGINES["ort"]
        )
        m.remote("sh stop.sh")
        installed = m.replace_speech()
        if installed != verified:
            raise ValueError("The guest received a different Arm worker.")
        assert m.verify_guest(m.SSH, m.read(m.RECORD)["deployed"] | installed) == identity["guest"]
        m.remote("sh start.sh")
        m.remote(
            "echo off >/dev/earshot/tracks && echo cafe >/dev/earshot/preset && echo normal >/dev/earshot/fit"
        )
        with m.audio_network(appliance=True):
            state = test.state()
            assert state["blocks"] == state["source_blocks"] == state["action_serial"] == 0
            checks = test.probes(state)
            assert set(checks) == {"big", "small"}
            print("Both Arm speech workers verified in the restricted role.", flush=True)
            yield {"boot": identity, "files": installed, "probes": checks}


def interrupted(*_):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-open", action="store_true", help="Print the local URL without opening a tab."
    )
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    try:
        with appliance():
            asyncio.run(room.serve(args.no_open, True, live.Guest.ARM))
    except KeyboardInterrupt:
        pass
    except FileNotFoundError as error:
        raise SystemExit(f"{error}\nSee the Arm trial instructions in BUILD.md.") from error
    print("Arm trial closed. Temporary guest removed.", flush=True)


if __name__ == "__main__":
    main()
