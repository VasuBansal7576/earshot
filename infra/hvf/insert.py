"""Add the optional scheduling hook only to an extracted qnx-hvf source tree."""
from pathlib import Path
import hashlib
import shutil
import sys

HERE=Path(__file__).resolve().parent
source=Path(sys.argv[1]).resolve()
target=source/'target/arm/hvf/hvf.c'
if (source/'VERSION').read_text().strip()!='11.1.3' or source.name!='qemu-11.1.3':
    raise SystemExit('Expected the 11.1.3 source distribution')
base=target.read_bytes()
if hashlib.sha256(base).hexdigest()!='6c1b454c8fac592b95b0a5e4ef667b8b81c637d6e61b5c75e324a32603cb2084':
    raise SystemExit('Expected the unmodified qnx-hvf source archive')
start='static void hvf_wfi_sleep(CPUState *cpu, int64_t delta_ns)\n{\n'
original=base.decode()
if original.count(start)!=1 or (target.parent/'earshot-policy.h').exists():
    raise SystemExit('Unexpected patch point')
new=original.replace(start, '#include "earshot-policy.h"\n\n'+start+'    earshot_vcpu_policy(cpu);\n')
shutil.copyfile(HERE/'earshot-policy.h',target.parent/'earshot-policy.h')
target.write_text(new)
