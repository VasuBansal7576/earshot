"""Synthetic checks for ACK timer cleanup and virtual sound measurements."""
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'qnx/audio'),str(ROOT/'qnx')]
from analyze import alignment, callback_clock, exact
from low_delay import SCRIPT
from trial import verify_slot


def check_timer():
    # Exercise the actual guest shell guard with a private text file standing
    # in for sysctl. No SSH and no access to the host's kernel settings.
    with tempfile.TemporaryDirectory() as tmp:
        state=Path(tmp)/'ms'
        script=SCRIPT.replace('/data/earshot/earshot-io','/bin/sh').replace('/dev/earshot/fit','ms')
        substitute="""
uname() { echo 'QNX QEMU_virt'; }
sysctl() {
    if test "$1" = -n; then cat ms; else echo "${1#*=}" >ms; fi
}
"""
        for initial in (1,40,7):
            state.write_text(str(initial))
            test=subprocess.Popen(['/bin/sh','-c',substitute+script],cwd=tmp,stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            response=test.stdout.readline().strip()
            if initial in (1,40):
                assert response=='READY '+str(initial) and int(state.read_text())==1
            else:
                assert not response
            test.communicate(timeout=3)
            assert test.returncode==(23 if initial==7 else 0)
            assert int(state.read_text())==initial
        state.write_text('40')
        test=subprocess.Popen(['/bin/sh','-c',substitute+script],cwd=tmp,stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True)
        assert test.stdout.readline().strip()=='READY 40'
        state.write_text('12')
        test.communicate(timeout=3)
        assert int(state.read_text())==12 and test.returncode==25
    print('Timer restored on EOF. Non-default and concurrent changes protected.')


def check_sound():
    rng=np.random.default_rng(34)
    original=rng.integers(-900,900,(10000,2),dtype=np.int16)
    delayed=np.pad(original,((238,123),(0,0)))
    match=alignment(original,delayed)
    assert exact(match) and match['lag_frames']==238 and match['overlap_frames']==len(original)
    swapped=delayed[:,::-1]
    dropped=np.delete(delayed,1350,axis=0)
    shifted=delayed.copy()
    shifted[:,1]=np.roll(shifted[:,1],1)
    extra=delayed.copy()
    extra[1,0]=1
    altered=delayed.copy()
    altered[500,1]^=1
    for bad in (swapped,dropped,shifted,extra,altered,delayed[:-124]):
        assert not exact(alignment(original,bad))
    try:
        alignment(original,np.zeros_like(original))
    except ValueError:
        pass
    else:
        raise AssertionError('Silent output must not align')
    print('Detected dropped, swapped, shifted, extra, modified and silent PCM.')


def check_slot():
    class Monitor:
        def __init__(self, description):
            self.description=description
        def send(self,*args,**kwargs):
            return self.description
    slot="""dev: virtio-mmio, id ""
    force-legacy = false
    mmio 000000000a003800/0000000000000200
    bus: virtio-mmio-bus.28
      type virtio-mmio-bus
      dev: virtio-sound-device, id ""
"""
    with tempfile.TemporaryDirectory() as tmp:
        verify_slot(Monitor(slot),Path(tmp),True)
        for bad in (slot+slot,slot.replace('3800','3a00'),slot.replace('sound','net')):
            try:
                verify_slot(Monitor(bad),Path(tmp),True)
            except (RuntimeError,AssertionError):
                continue
            raise AssertionError('Accepted an unexpected virtual sound device')
    print('Rejected duplicate devices, unexpected MMIO address and network device.')


def check_callbacks():
    # Four input chunks supply two larger writes. A read may contain
    # padding after EOF. The two event streams share one host clock.
    source=np.random.default_rng(2).integers(-900,900,(1024,2),dtype=np.int16)
    match=alignment(source,source)
    rows=[]
    def event(us,name,size,sent,out):
        rows.append(dict(host_us=us,op=name,bytes=size,source_bytes=sent,output_bytes=out,armed=1))
    event(0,'armed',0,0,0)
    event(800,'read',1024,1024,0)
    event(1600,'read',1024,2048,0)
    event(2100,'write',2048,2048,2048)
    event(2400,'read',1024,3072,2048)
    event(3200,'read',2048,4096,2048)
    event(4800,'write',2048,4096,4096)
    result=callback_clock(rows,match,match)
    assert result['frames']==1024 and result['writes']==2
    assert result['source_to_same_position']['max_ms']==2.4
    assert abs(result['source_to_same_position']['p50_ms']-1.45)<1e-12
    assert result['write_intervals']['max_ms']==2.7
    for changes in ({'host_us':3199},{'bytes':2046},{'output_bytes':4100},{'armed':0}):
        try:
            callback_clock(rows[:-1]+[dict(rows[-1],**changes)],match,match)
        except (AssertionError,ValueError):
            continue
        raise AssertionError('Corrupt callback log accepted')
    print('Verified host timing with unequal callback sizes and rejected inconsistent counters.')


if __name__=='__main__':
    check_timer()
    check_sound()
    check_slot()
    check_callbacks()
