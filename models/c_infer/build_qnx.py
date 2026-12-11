#!/usr/bin/env python3
"""SDK read-only; reuse parent's authorized private RW licensing copy."""
import argparse, subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
p=argparse.ArgumentParser()
p.add_argument('--sdk',type=Path,default=Path.home()/'qnx800')
p.add_argument('--license-config',type=Path,default=HERE.parent/'qnx_ort/license-private')
p.add_argument('--seconds',type=int,default=180)
a=p.parse_args()
assert (a.sdk/'qnxsdp-env.sh').is_file()
assert a.license_config.is_dir()
base=['docker','--context','colima-earshot']
name='earshot-c-infer-build'
cmd=base+['run','--rm','--name',name,'--platform','linux/amd64',
          '-v',f'{a.sdk.resolve()}:/root/qnx800:ro',
          '-v',f'{a.license_config.resolve()}:/root/.qnx:rw',
          '-v',f'{HERE}:/work/c_infer','-w','/work/c_infer',
          'earshot-qnx-host:22.04','bash','-lc',
          'source /root/qnx800/qnxsdp-env.sh && make qnx && file build/earshot_cli.qnx']
log=HERE/'logs/qnx-build-retry.log'
try:
    with log.open('w') as f:
        result=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=a.seconds)
    raise SystemExit(result.returncode)
except subprocess.TimeoutExpired:
    subprocess.run(base+['stop','-t','2',name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20)
    with log.open('a') as f:f.write(f'\nStopped owned build container after {a.seconds}s timeout. No successful cross-compile established.\n')
    raise SystemExit(124)
