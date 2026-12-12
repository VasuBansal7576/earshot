"""Temporarily shorten TCP's delayed ACK timer on an Earshot QEMU guest.

The user network sends only 1,460 bytes of the first four packets until
acknowledged. Two stereo blocks need 1,568 (Focus needs 2,336). Waiting
the default 40 ms can leave the QNX clock with just one block. The io-sock
version here rejects TCP_DELACK on a single socket, so this setting affects
the entire *dedicated guest* while a session is open. Never set it on the host.
"""
from contextlib import contextmanager
import fcntl
from pathlib import Path
import select
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = r"""
test "$(uname -sm)" = 'QNX QEMU_virt' || exit 20
test -x /data/earshot/earshot-io && test -e /dev/earshot/fit || exit 21
key=net.inet.tcp.delacktime
prior=$(sysctl -n "$key") || exit 22
case "$prior" in
    40|1) ;;
    *) echo "Leaving non-default $key unchanged" >&2; exit 23 ;;
esac
restore() {
    if test "$prior" != 1 && test "$(sysctl -n "$key")" = 1; then
        sysctl "$key=$prior" >/dev/null || exit 24
    fi
    test "$(sysctl -n "$key")" = "$prior" || exit 25
}
trap restore EXIT
trap 'exit 26' HUP INT TERM
if test "$prior" != 1; then sysctl "$key=1" >/dev/null || exit 27; fi
test "$(sysctl -n "$key")" = 1 || exit 28
echo "READY $prior"
read done || exit 0
"""


@contextmanager
def audio_network(*, appliance=False):
    """Use only the two pinned local VMs. Closing the pipe unwinds the guest trap."""
    if appliance:
        from cold_boot import SSH
    else:
        from acceptance import SSH
    from dev_ports import DEV
    if SSH[2] != ('2233' if appliance else str(DEV.ssh)) or SSH[-1] != 'root@127.0.0.1':
        raise RuntimeError('Expected the dedicated QNX VM')
    lock = ROOT / 'infra/state' / ('audio-ack-' + SSH[2] + '.lock')
    with lock.open('a') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('Close the other Earshot live session first') from exc
        client = [*SSH[:-1], '-o', 'ConnectTimeout=3', '-o', 'ServerAliveInterval=5',
                  '-o', 'ServerAliveCountMax=3', SSH[-1], SCRIPT]
        proc = subprocess.Popen(client, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                text=True, start_new_session=True)
        active = False
        try:
            if not select.select([proc.stdout], [], [], 8)[0]:
                raise TimeoutError('QNX TCP timer check timed out')
            answer = proc.stdout.readline().strip()
            if answer not in ('READY 40','READY 1'):
                raise RuntimeError('Cannot verify the QNX audio transport')
            active = True
            prior = int(answer.split()[1])
            print(f'QNX VM {SSH[2]} TCP ACK timer {prior} → 1 ms during capture', flush=True)
            yield
            if proc.poll() is not None:
                raise RuntimeError('QNX audio transport guard disconnected')
        finally:
            proc.stdin.close()
            try:
                code = proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            finally:
                proc.stdout.close()
            if active:
                if code:
                    raise RuntimeError('Could not verify QNX TCP ACK timer restoration')
                print(f'QNX VM {SSH[2]} TCP ACK timer restored to {prior} ms', flush=True)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--appliance', action='store_true')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.command:
        parser.error('a command is required')
    with audio_network(appliance=args.appliance):
        status = subprocess.call(args.command)
    sys.exit(status)
