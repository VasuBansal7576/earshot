"""File-backed virtual audio on an inherited, peer-to-peer QEMU connection."""
from array import array
from contextlib import contextmanager
import json
from pathlib import Path
import select
import signal
import socket
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
EMU = ROOT/'infra/qnx-hvf-runtime/install/bin/qemu-system-aarch64'
HELPER = ROOT/'qnx/build/sound/host-audio'
AUDIO = ['-display', 'dbus,p2p=on,audiodev=ear',
         '-audiodev', 'dbus,id=ear,nsamples=96,timer-period=1000,' + ','.join(
             f'{direction}.{key}={value}' for direction in ['in','out']
             for key,value in [('frequency',16000),('channels',2),('format','s16'),('buffer-length',24000)]),
         '-device', 'virtio-sound-device,audiodev=ear,streams=2']


class Monitor:
    """Use only the private monitor of the audio test instance."""
    def __init__(self, path, child):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(8)
        for _ in range(100):
            if child.poll() is not None:
                raise RuntimeError('The audio test VM exited during startup')
            try:
                self.sock.connect(str(path))
                break
            except (FileNotFoundError, ConnectionRefusedError):
                time.sleep(.03)
        else:
            raise TimeoutError('No test monitor')
        self.stream = self.sock.makefile('rb')
        self.hello = json.loads(self.stream.readline())['QMP']
        self.send('qmp_capabilities')

    def close(self):
        self.stream.close()
        self.sock.close()

    def send(self, command, fd=None, **options):
        data = (json.dumps(dict(execute=command, arguments=options))+'\n').encode()
        if fd is not None:
            sent = self.sock.sendmsg([data],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array('i',[fd]))])
            if sent != len(data):
                raise RuntimeError('Partial file descriptor transfer')
        else:
            self.sock.sendall(data)
        while True:
            result = json.loads(self.stream.readline())
            if 'event' in result:
                continue
            if 'return' not in result:
                raise RuntimeError(result)
            return result['return']

    def handoff(self, channel):
        self.send('getfd', fd=channel.fileno(), fdname='earshot')
        # The 11.1.3 build requires the leading @ on the QMP protocol.
        self.send('add_client', protocol='@dbus-display', fdname='earshot')


def wait_for(child, message):
    if not select.select([child.stdout],[],[],9)[0]:
        raise TimeoutError('Audio peer is not ready for '+message)
    line = child.stdout.readline()
    if line.strip() != message:
        raise RuntimeError('Audio peer stopped before '+message)


def arm(child):
    child.send_signal(signal.SIGUSR1)
    wait_for(child, 'ARMED')


@contextmanager
def backend(qmp, folder):
    with (folder/'listener.log').open('x') as log:
        local, peer = socket.socketpair()
        with local, peer:
            qmp.handoff(peer)
            child = subprocess.Popen([HELPER, str(local.fileno()), folder/'input.s16', folder/'output.s16',
                                      folder/'host.csv'], pass_fds=(local.fileno(),), stdout=subprocess.PIPE,
                                     stdin=subprocess.DEVNULL, stderr=log, text=True)
        try:
            wait_for(child, 'READY')
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
            try:
                result = child.wait(timeout=6)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise
            finally:
                child.stdout.close()
            if result:
                raise RuntimeError('Host audio peer failed. '+(folder/'listener.log').read_text()[-400:])


def check():
    with tempfile.TemporaryDirectory(prefix='es-audio-', dir='/tmp') as base:
        tmp = Path(base)
        (tmp/'input.s16').write_bytes(bytes(384))
        control = tmp/'qmp'
        args = [EMU,'-M','virt,gic-version=3','-cpu','cortex-a72','-m','128M','-nodefaults','-S',
                '-qmp',f'unix:{control},server=on,wait=off', *AUDIO]
        child = subprocess.Popen(args, stdin=subprocess.DEVNULL)
        try:
            monitor = Monitor(control,child)
            try:
                print(monitor.hello,flush=True)
                with backend(monitor, tmp) as peer:
                    arm(peer)
                    time.sleep(.25)
                    print('Both D-Bus audio endpoints registered on the private QMP socket.',flush=True)
            finally:
                monitor.send('quit')
                monitor.close()
        finally:
            if child.poll() is None:
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
            print((tmp/'listener.log').read_text() if (tmp/'listener.log').exists() else '')
        assert (tmp/'output.s16').stat().st_size == 0


if __name__=='__main__':
    check()
