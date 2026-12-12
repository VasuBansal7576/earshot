"""Boot a private copy of the QNX appliance with a file-backed sound card.

No audio ports are forwarded. The original appliance disk is never mounted
by this test. SSH controls the capture and retrieves completed artifacts only.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

import numpy as np
import soundfile as sf

from backend import AUDIO, EMU, HELPER, ROOT, Monitor, arm, backend

sys.path.insert(0,str(ROOT/'qnx'))
from build_record import RECORD, check, verify_guest
from cold_boot import SSH as appliance_ssh, VM

BINARY = ROOT/'qnx/build/sound/audio-trial'
SSH = list(appliance_ssh)
SSH[2] = '2244'
PERIODS = 1900
SAMPLES = 96
MIC = ROOT/'world/out/talk_with_friend/mix_binaural.wav'
STREET = ROOT/'world/out/street/mix_binaural.wav'
FIELD = ROOT/'docs/evidence/field'
MODES = ('wire','graph','faults','warning','stall')
CHALLENGES = [(1.75,'kill_ai'), (3.5,'hang_ai 600000'), (6.0,'loud_attack')]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')


def remote(script, timeout=20, **kw):
    if SSH[2]!='2244' or SSH[-1]!='root@127.0.0.1':
        raise RuntimeError('Expected private audio test VM')
    return subprocess.check_output(SSH+[script], timeout=timeout, **kw)


def status():
    return json.loads(remote('cat /dev/earshot/stats',5,stderr=subprocess.DEVNULL))


def provenance():
    files = sorted(p for p in Path(__file__).resolve().parent.iterdir()
                   if p.suffix in ('.c','.h','.sh') or p.name in ('backend.py','trial.py'))
    return dict(programs={'host':sha(HELPER.read_bytes()),'guest':sha(BINARY.read_bytes()),
                          'qemu':sha(EMU.read_bytes())},
                sources={str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in files},
                build_sha256=sha(RECORD.read_bytes()), qemu_audio=AUDIO)


def fixture(folder, mode):
    # Independent markers on the two channels reveal a swap or a mono fold.
    alarm = mode=='warning'
    x,sr = sf.read(STREET if alarm else MIC, start=(14*16000 if alarm else 0),
                   frames=1400*SAMPLES, dtype='float32')
    assert sr==16000 and x.shape==(134400,2) and abs(x).max()<=1
    rng = np.random.default_rng(7621)
    lead, tail = rng.integers(-1000,1001,(2,2048,2),dtype=np.int16)
    raw = np.clip(np.rint(x*32768),-32768,32767).astype('<i2')
    signal = np.vstack([lead,raw,tail]).astype('<i2')
    (folder/'input.s16').write_bytes(signal.tobytes())
    return sha(signal.tobytes())


def wait_ready(vm, folder):
    time.sleep(5)
    for attempt in range(55):
        if vm.poll() is not None:
            raise RuntimeError('QEMU exited before SSH')
        try:
            state=status()
            if (not state['streaming'] and state['engine']=='onnxruntime' and
                state['ai_pid']==state['ai_ready_pid']>1 and state['small_pid']==state['small_ready_pid']>1):
                assert state['source_blocks']==0
                return
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired,ValueError):
            pass
        if attempt>22 and 'login:' not in (folder/'console.log').read_text(errors='replace'):
            raise RuntimeError('Could not start QNX in the isolated audio profile')
        time.sleep(.45)
    raise TimeoutError('Boot did not reach the two QNX workers')


def verify_slot(monitor, folder, modern):
    tree = monitor.send('human-monitor-command', **{'command-line':'info qtree'})
    (folder/'devices.txt').write_text(tree)
    cards = re.findall(r'dev: virtio-mmio,.*?force-legacy = (true|false).*?mmio (\w+)/(\w+).*?'
                       r'bus: virtio-mmio-bus\.(\d+)\s*type virtio-mmio-bus\s*dev: (\S+),',tree,flags=re.S)
    sound = [c for c in cards if c[-1]=='virtio-sound-device']
    if len(sound)!=1:
        raise RuntimeError('Expected exactly one virtio sound card')
    legacy, base, size, index, _ = sound[0]
    assert int(index)==28 and int(base,16)==0xa003800 and int(size,16)==0x200
    assert (legacy=='false')==modern


@contextmanager
def image(folder, modern):
    # Do not clone while the source disk is in use.
    disk=VM/'disk-qemu'
    if (check() or not disk.is_file() or
        sha((VM/'ifs.bin').read_bytes())!=json.loads(RECORD.read_text())['appliance_ifs']):
        raise RuntimeError('Build the verified appliance first')
    if any(str(disk) in line and 'qemu-system-aarch64' in line for line in
           subprocess.check_output(['ps','-axo','command='],text=True).splitlines()):
        raise RuntimeError('Stop the appliance before making the disposable copy')
    with socket.socket() as test:
        test.bind(('127.0.0.1',2244))
    with tempfile.TemporaryDirectory(prefix='es-sound-',dir='/tmp') as temp:
        workspace=Path(temp)
        copy=workspace/'sound.raw'
        shutil.copyfile(disk,copy)
        assert not copy.samefile(disk) and copy.stat().st_size==disk.stat().st_size
        qmp=workspace/'qmp'
        args=[EMU,'-M','virt,gic-version=3','-accel','hvf,kernel-irqchip=off','-cpu','host',
              '-smp','4','-m','2G','-no-reboot','-no-shutdown','-serial',f'file:{folder}/console.log',
              '-qmp',f'unix:{qmp},server=on,wait=off','-kernel',VM/'ifs.bin',
              '-drive',f'file={copy},format=raw,if=none,id=drv0','-device','virtio-blk-device,drive=drv0',
              '-netdev','user,id=net0,restrict=on,hostfwd=tcp:127.0.0.1:2244-:22',
              '-device','virtio-net-device,netdev=net0','-object','rng-random,filename=/dev/urandom,id=rng0',
              '-device','virtio-rng-device,rng=rng0','-global','virtio-mmio.force-legacy='+('false' if modern else 'true'),
              *AUDIO]
        env=dict(os.environ,QEMU_HVF_LATENCY_QOS='1',QEMU_HVF_VCPU_QOS='1',QEMU_HVF_WFI_SPIN_US='250')
        with (folder/'emulator.log').open('wb') as log:
            vm=subprocess.Popen(args,stdin=subprocess.DEVNULL,stderr=log,stdout=log,env=env,start_new_session=True)
        monitor=None
        try:
            monitor=Monitor(qmp,vm)
            verify_slot(monitor,folder,modern)
            dump(folder/'qemu.json',monitor.hello)
            wait_ready(vm,folder)
            assert vm.poll() is None
            print('QNX workers ready. Verifying the private image.',flush=True)
            expected=json.loads(RECORD.read_text())['deployed']
            name=verify_guest(SSH,expected)
            print(name, len(expected),'matching deployment files',flush=True)
            yield monitor
        finally:
            if monitor:
                try:
                    monitor.send('quit')
                except (OSError,ValueError,RuntimeError):
                    pass
                monitor.close()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.terminate()
                try:
                    vm.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    vm.kill()
                    vm.wait()


def run(folder, mode, modern, depth=2):
    if not __debug__ or mode not in MODES or depth not in (1,2,4):
        raise ValueError('Requires checks enabled and a supported mode and depth')
    folder.mkdir(exist_ok=False,parents=True)
    print('Virtual sound trial',folder,flush=True)
    if not BINARY.is_file() or not HELPER.is_file():
        raise RuntimeError('Build both audio test programs')
    manifest=provenance()
    depth=depth if mode!='wire' else 1
    dump(folder/'trial.json',dict(mode=mode,depth=depth,modern=modern,program=manifest,
         started=datetime.now(timezone.utc).isoformat(),input_sha256=fixture(folder,mode)))
    with image(folder,modern) as monitor:
        where='/tmp/earshot-audio-'+secrets.token_hex(6)
        remote(f'umask 077; mkdir {where} && cd {where} && cat > audio-trial && chmod 700 audio-trial',
               input=BINARY.read_bytes())
        assert sha(remote(f'cat {where}/audio-trial'))==sha(BINARY.read_bytes())
        before=status()
        dump(folder/'before.json',before)
        if mode!='wire':
            # Only the isolated image. Confirm a never-used network owner
            # and remove that single transport before claiming its input ring.
            assert before['source_blocks']==0 and not before['streaming']
            remote("""cd /data/earshot || exit 1
pid=$(cat run/earshot-io.pid)
case "$pid" in ''|*[!0-9]*) exit 2;; esac
test "$pid" -gt 1 && test "$(cat /proc/$pid/exefile)" = /data/earshot/./earshot-io || exit 3
kill -TERM "$pid" || exit 4
sleep 1
if kill -0 "$pid" 2>/dev/null; then exit 5; fi
mv run/earshot-io.pid run/disabled-transport.pid
echo off >/dev/earshot/tracks && echo normal >/dev/earshot/fit && echo cafe >/dev/earshot/preset
""")
            if mode=='warning':
                remote('echo "speech=-60 rest=-60" > /dev/earshot/mix')
                current=status()
                assert current['g_voice_db']==current['g_rest_db']==-60 and not current['tracks']
        with backend(monitor,folder) as peer, (folder/'driver.log').open('wb') as log:
            arm(peer)
            owner=mode if mode in ('wire','stall') else 'graph'
            command=SSH+[f'cd {where} && ./audio-trial {owner} {PERIODS} {depth}']
            driver=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=log,text=True)
            try:
                from backend import wait_for
                wait_for(driver,'DEVICE_READY')
                print('Guest PCM streams negotiated.',flush=True)
                if mode=='faults':
                    start=time.monotonic()
                    for offset,action in CHALLENGES:
                        time.sleep(max(0,start+offset-time.monotonic()))
                        if driver.poll() is not None:
                            raise RuntimeError('Driver ended before the three challenges')
                        remote(f'echo "{action}" > /dev/earshot/chaos')
                report,_=driver.communicate(timeout=PERIODS*.006+12)
                if driver.returncode:
                    raise RuntimeError('Driver did not finish. See driver.log')
                dump(folder/'device.json',json.loads(report))
            finally:
                if driver.poll() is None:
                    driver.terminate()
                    driver.wait(timeout=5)
                driver.stdout.close()
            time.sleep(.16)
        for filename in ('capture.s16','playback.s16','device.csv'):
            (folder/filename).write_bytes(remote(f'cat {where}/{filename}'))
        after=status()
        dump(folder/'after.json',after)
        if mode!='wire':
            assert after['source_blocks']==after['blocks']==PERIODS and not after['streaming']
            for k in ('safety_missing','tx_drops','trace_lost','invalid_input'):
                assert before[k]==after[k],k
            for _ in range(6):
                trace=remote('cat /data/earshot/trace.jsonl')
                if len(trace.splitlines())==PERIODS:
                    break
                time.sleep(.3)
            (folder/'trace.jsonl').write_bytes(trace)
            if mode=='faults':
                (folder/'faults.log').write_bytes(remote('cat /data/earshot/logs/earshot-chaos.log'))
        else:
            assert after['source_blocks']==after['blocks']==0
        remote('cd /data/earshot && ./stop.sh && sync',timeout=30)
    if manifest!=provenance():
        raise RuntimeError('Trial sources or programs changed during capture')
    records = {p.name:sha(p.read_bytes()) for p in sorted(folder.iterdir()) if p.is_file()}
    dump(folder/'records.json',records)
    print('Sound trial saved. Temporary VM and disk closed.',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=MODES)
    parser.add_argument('--depth',type=int,choices=(1,2,4),default=2)
    parser.add_argument('--legacy',action='store_true')
    parser.add_argument('--folder',type=Path)
    args=parser.parse_args()
    default=ROOT/'bridge/out/sound'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    run(args.folder or default,args.mode,not args.legacy,args.depth)
