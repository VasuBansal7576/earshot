# SPDX-License-Identifier: GPL-2.0-or-later
"""Insert six timing markers in a private unmodified qnx-hvf source tree."""

import hashlib
import shutil
import sys
from pathlib import Path

SOURCE_SHA = "6c1b454c8fac592b95b0a5e4ef667b8b81c637d6e61b5c75e324a32603cb2084"
HERE = Path(__file__).resolve().parent


def patch(source):
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA:
        raise ValueError("Expected the pinned 11.1.3 qnx-hvf source")
    text = source.decode("utf-8")

    def once(key, change):
        nonlocal text
        if text.count(key) != 1:
            raise ValueError("Unexpected QEMU source")
        text = text.replace(key, change)

    signature = "static void hvf_wfi_sleep(CPUState *cpu, int64_t delta_ns)"
    once(signature, '#include "earshot-observer.h"\n\n' + signature)
    key = "    bql_unlock();\n    if (hvf_wfi_spin_ns > 0)"
    once(key, "    es_region(cpu, ES_TIMER, delta_ns);\n" + key)
    once(
        "\n    bql_lock();\n}",
        "\n    es_region(cpu, ES_WAKE_LOCK, 0);\n    bql_lock();\n    es_region(cpu, ES_OTHER, 0);\n}",
    )
    key = "        bql_unlock();\n        cpu_exec_start(cpu);"
    once(key, "        es_region(cpu, ES_HVF, 0);\n" + key)
    once(
        "        cpu_exec_end(cpu);\n        bql_lock();",
        "        cpu_exec_end(cpu);\n        es_region(cpu, ES_EXIT_LOCK, 0);\n"
        "        bql_lock();\n        es_region(cpu, ES_OTHER, 0);",
    )
    return text.encode()


def install(src):
    if src.name != "qemu-11.1.3" or (src / "VERSION").read_text().strip() != "11.1.3":
        raise ValueError("Extract the pinned distribution to a temporary folder first")
    target = src / "target/arm/hvf/hvf.c"
    header = target.parent / "earshot-observer.h"
    if target.is_symlink() or header.exists() or header.is_symlink():
        raise ValueError("Use a fresh source extraction")
    changed = patch(target.read_bytes())
    shutil.copyfile(HERE / "observer.h", header)
    target.write_bytes(changed)


if __name__ == "__main__":
    install(Path(sys.argv[1]).resolve())
