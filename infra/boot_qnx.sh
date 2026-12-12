#!/bin/bash
# Idempotent, detached QNX boot. Logs and pid survive caller/session exit.
set -euo pipefail
infra=$(cd "$(dirname "$0")" && pwd)
source "$infra/env.sh"
profile=a64
if [[ ${1:-} == --secure ]]; then profile=a64-secure; shift; fi
[[ $# == 0 ]] || { echo 'Usage: boot_qnx.sh [--secure]' >&2; exit 2; }
export EARSHOT_BOOT_INFRA="$infra" EARSHOT_BOOT_PROFILE="$profile"
python3 - <<'PY'
import os, pathlib, subprocess, time, fcntl
infra=pathlib.Path(os.environ['EARSHOT_BOOT_INFRA'])
profile=os.environ['EARSHOT_BOOT_PROFILE']
state=infra/'state'; logs=infra/'logs'
state.mkdir(exist_ok=True); logs.mkdir(exist_ok=True)
lock=(state/'qemu.lock').open('w'); fcntl.flock(lock,fcntl.LOCK_EX)
pidfile=state/'qemu.pid'
exe=str(infra/'qnx-hvf-runtime/install/bin/qemu-system-aarch64')
# Only adopt the requested disk. An isolated test image has its own ports and pidfile.
rows=subprocess.check_output(['ps','-axo','pid=,command='],text=True).splitlines()
for row in rows:
    fields=row.strip().split(None,1)
    if len(fields)!=2 or not fields[1].startswith(exe+' '): continue
    for other in ('a64','a64-secure'):
        if 'file='+str(infra/'vm'/other/'output/disk-qemu')+',' not in fields[1]:continue
        if profile!=other:
            raise SystemExit(f'Existing {other} guest pid {fields[0]} occupies development ports. No guest changed.')
        pidfile.write_text(fields[0]+'\n')
        print(f'QNX already running pid={fields[0]} (adopted in {pidfile})'); raise SystemExit(0)
image=infra/'vm'/profile/'output'
if profile=='a64-secure':
    import hashlib
    manifest=infra/'vm'/profile/'.earshot-ready'
    if not manifest.exists(): raise SystemExit('Secure image has no successful-build manifest; run qnx/secure/build.sh')
    if manifest.read_text().split()[0] != hashlib.sha256((image/'ifs.bin').read_bytes()).hexdigest(): raise SystemExit('Secure IFS differs from successful-build manifest; rebuild it')
for name in ('ifs.bin','disk-qemu'):
    if not (image/name).is_file(): raise SystemExit(f'Missing {image/name}; build the {profile} profile first')
net='user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22'+''.join(f',hostfwd=tcp:127.0.0.1:{p}-:{p}' for p in range(7000,7011))
args=[exe,'-M','virt,gic-version=3','-accel','hvf,kernel-irqchip=off','-cpu','host','-smp','4','-m','2G','-display','none','-no-reboot','-chardev',f'socket,id=console,path={state}/qemu-console.sock,server=on,wait=off,logfile={logs}/qemu-console.log,logappend=on','-serial','chardev:console','-monitor',f'unix:{state}/qemu-monitor.sock,server=on,wait=off','-kernel',str(image/'ifs.bin'),'-drive',f'file={image}/disk-qemu,format=raw,if=none,id=drv0','-device','virtio-blk-device,drive=drv0','-netdev',net,'-device','virtio-net-device,netdev=net0','-object','rng-random,filename=/dev/urandom,id=rng0','-device','virtio-rng-device,rng=rng0']
env=dict(os.environ,QEMU_HVF_LATENCY_QOS='1',QEMU_HVF_VCPU_QOS='1',QEMU_HVF_WFI_SPIN_US='250')
with (logs/'qemu.log').open('ab',buffering=0) as out:
    child=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=out,stderr=out,env=env,start_new_session=True,close_fds=True)
pidfile.write_text(str(child.pid)+'\n'); time.sleep(2)
if child.poll() is not None:
    pidfile.unlink(missing_ok=True); raise SystemExit(f'QEMU exited {child.returncode}; see {logs}/qemu.log')
print(f'QNX launched detached pid={child.pid}; log={logs}/qemu.log')
PY
