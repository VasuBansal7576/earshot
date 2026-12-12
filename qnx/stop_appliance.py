"""Close a verified, idle trial image on port 2233. Never touch the development VM."""
import os
import socket
import subprocess
import time

from cold_boot import EXE, INFRA, PID, SSH, VM, stats

MONITOR = INFRA / 'state/appliance-monitor.sock'


def inspect(pid):
    status = subprocess.run(['ps','-p',str(pid),'-o','uid=,command='], capture_output=True, text=True)
    if status.returncode != 0:
        return False
    uid, command = status.stdout.strip().split(maxsplit=1)
    if int(uid) != os.getuid() or not command.startswith(str(EXE)+' ') or not all(
            s in command for s in [f'file={VM}/disk-qemu,',f'unix:{MONITOR},','127.0.0.1:2233-:22']):
        raise RuntimeError('PID is not the isolated Earshot trial appliance')
    return True


def stop():
    if not PID.is_file() or PID.resolve() != PID:
        raise RuntimeError('Missing appliance PID file')
    pid = int(PID.read_text())
    if pid <= 1 or not inspect(pid):
        raise RuntimeError('Appliance PID is stale')
    if not MONITOR.is_socket() or MONITOR.resolve() != MONITOR or MONITOR.stat().st_uid != os.getuid():
        raise RuntimeError('Unexpected appliance monitor')
    if stats()['streaming']:
        raise RuntimeError('Capture still active, leaving appliance running')
    if SSH[2] != '2233':
        raise RuntimeError('Wrong SSH endpoint')
    # The application has finished, including its asynchronous trace writer.
    # Flush the guest before asking the monitor to close the image.
    command = 'cd /data/earshot && ./stop.sh && sync'
    subprocess.run([*SSH,command],check=True,timeout=30)
    time.sleep(1)
    if not inspect(pid):
        return
    with socket.socket(socket.AF_UNIX) as monitor:
        monitor.settimeout(5)
        monitor.connect(str(MONITOR))
        if b'QEMU' not in monitor.recv(4096):
            raise RuntimeError('Wrong monitor greeting')
        monitor.sendall(b'quit\r\n')
        try:
            while monitor.recv(4096):
                pass
        except ConnectionResetError:
            pass
    for _ in range(100):
        if not inspect(pid):
            if PID.read_text().strip()==str(pid):
                PID.unlink()
            print('Closed isolated Earshot appliance',pid)
            return
        time.sleep(.1)
    raise RuntimeError('QEMU monitor did not exit')


if __name__ == '__main__':
    stop()
