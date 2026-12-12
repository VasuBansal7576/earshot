"""Boot the isolated image. Measure host launch to first nonzero returned PCM, including TCP."""
import sys, json, socket, time, subprocess, struct, urllib.request, os, hashlib
from pathlib import Path
import soundfile as sf
from trial_paths import selected

ROOT=Path(__file__).resolve().parents[1]
INFRA=ROOT/'infra'
VM=INFRA/'vm/a64-appliance/output'
EXE=INFRA/'qnx-hvf-runtime/install/bin/qemu-system-aarch64'
PID=INFRA/'state/appliance.pid'
SSH=['ssh','-p','2233','-i',str(INFRA/'state/ssh/guest'),'-o','BatchMode=yes','-o','ConnectTimeout=3',
     '-o','HostKeyAlias=[127.0.0.1]:2222','-o','StrictHostKeyChecking=yes','-o',f'UserKnownHostsFile={INFRA}/state/ssh/known_hosts','root@127.0.0.1']

def stats():
    for trial in range(5):
        try:
            with urllib.request.urlopen('http://127.0.0.1:7101/stats',timeout=1) as r:return json.load(r)
        except (OSError, ValueError):
            if trial==4:raise
            time.sleep(.04)
def boot(vm,tag,net):
    disk=vm/'disk-qemu'
    if not disk.is_file():raise SystemExit('Missing image disk')
    if hashlib.sha256((vm/'ifs.bin').read_bytes()).hexdigest()!=(vm.parent/'.earshot-ready').read_text().split()[0]:
        raise SystemExit('Boot image differs from build manifest')
    if any(str(disk) in line and 'qemu-system-aarch64' in line for line in subprocess.check_output(['ps','-axo','command='],text=True).splitlines()):
        raise SystemExit('Guest already running')
    (INFRA/'logs').mkdir(exist_ok=True)
    args=[str(EXE),'-M','virt,gic-version=3','-accel','hvf,kernel-irqchip=off','-cpu','host','-smp','4','-m','2G','-display','none','-no-reboot',
        '-serial',f'file:{INFRA}/logs/{tag}-console.log','-monitor',f'unix:{INFRA}/state/{tag}-monitor.sock,server=on,wait=off',
        '-kernel',str(vm/'ifs.bin'),'-drive',f'file={disk},format=raw,if=none,id=drv0','-device','virtio-blk-device,drive=drv0',
        '-netdev',net,'-device','virtio-net-device,netdev=net0','-object','rng-random,filename=/dev/urandom,id=rng0','-device','virtio-rng-device,rng=rng0']
    start=time.monotonic()
    with (INFRA/f'logs/{tag}.log').open('ab') as log:
        child=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
    (INFRA/f'state/{tag}.pid').write_text(str(child.pid))
    return start,child

def development():
    vm=INFRA/'vm/a64-secure/output'
    manifest=(vm.parent/'.earshot-ready').read_text().split()[0]
    if hashlib.sha256((vm/'ifs.bin').read_bytes()).hexdigest()!=manifest:raise RuntimeError('Secure image digest mismatch')
    image=str(vm/'disk-qemu')
    if not any(image in line and 'qemu-system-aarch64' in line for line in subprocess.check_output(['ps','-axo','command='],text=True).splitlines()):
        for port in [2222,*range(7000,7011)]:
            with socket.socket() as s:s.bind(('127.0.0.1',port))
        os.environ.update(QEMU_HVF_LATENCY_QOS='1',QEMU_HVF_VCPU_QOS='1',QEMU_HVF_WFI_SPIN_US='250')
        net='user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22'+''.join(f',hostfwd=tcp:127.0.0.1:{p}-:{p}' for p in range(7000,7011))
        boot(vm,'development',net)
    from acceptance import SSH as dev_ssh
    for _ in range(40):
        try:
            if subprocess.check_output(dev_ssh+['uname -s'],timeout=3,stderr=subprocess.DEVNULL).strip()==b'QNX':
                print('Verified the secure development guest and SSH key.')
                return
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):pass
        time.sleep(1)
    raise SystemExit('SSH unavailable. Check the verified host key in BUILD.md.')

def run():
    for port in (2233,7100,7101):
        with socket.socket() as s:s.bind(('127.0.0.1',port))
    net='user,id=net0,hostfwd=tcp:127.0.0.1:2233-:22,hostfwd=tcp:127.0.0.1:7100-:7000,hostfwd=tcp:127.0.0.1:7101-:7001'
    x,sr=sf.read(ROOT/'site/listen/kitchen.wav',dtype='float32')
    assert sr==16000 and x.shape[1]==2
    trial=selected()
    dest=trial.evidence
    if trial.captures.exists() or (dest/'boot.json').exists():
        raise SystemExit('Previous trial retained. Use an unused target or a clean reproduction directory.')
    dest.mkdir(parents=True,exist_ok=True)
    os.environ.update(QEMU_HVF_LATENCY_QOS='1',QEMU_HVF_VCPU_QOS='1',QEMU_HVF_WFI_SPIN_US=str(trial.spin_us))
    start,child=boot(VM,'appliance',net)
    while time.monotonic()-start<100:
        if child.poll() is not None:raise RuntimeError('QEMU stopped')
        try:
            info=stats()
            if not info['ai_ready_pid'] or not info['small_ready_pid'] or not info['high_res_timer']:time.sleep(.03);continue
            with socket.create_connection(('127.0.0.1',7100),timeout=1) as sock:
                for i in range(4):
                    sock.sendall(struct.pack('<QQ',i,time.monotonic_ns())+x[96*i:96*i+96].tobytes())
                data=sock.makefile('rb').read(784)
                if len(data)!=784 or struct.unpack_from('<Q',data)[0]!=0 or not any(data[16:]):continue
                result={'cold_boot_to_first_nonzero_s':time.monotonic()-start,'engine':info['engine'],'ifs_sha256':hashlib.sha256((VM/'ifs.bin').read_bytes()).hexdigest(),'physical_playback':False}
                result.update(wfi_spin_us=trial.spin_us,trial=trial.name)
                print(result,flush=True)
                (dest/'boot.json').write_text(json.dumps(result,indent=2)+'\n')
                return
        except (OSError,ConnectionError,ValueError):time.sleep(.04)
    raise TimeoutError('No audio from guest, check autostart.log')
if __name__=='__main__':
    if sys.argv[1:]==['--development']:development()
    elif len(sys.argv)==1:run()
    else:raise SystemExit('Expected --development or no option')
