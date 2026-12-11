#!/usr/bin/env python3
"""Container-only authenticated bootstrap; secrets stay in memory. See QNX_INSTALL.md."""
import hashlib
import http.cookiejar
import os
from pathlib import Path
import subprocess
import sys
import urllib.parse
import urllib.request

URL = 'https://www.qnx.com/download/download/79441/qnx-setup-2.0.4-202501021438-linux.run'
INSTALLER = Path('/work/infra/downloads/qnx-setup-2.0.4-202501021438-linux.run')
QSC = Path('/work/infra/state/qsc/qnxsoftwarecenter/qnxsoftwarecenter_clt')
EXPECTED_MD5 = 'bca161a97ab3e14189cf8e7c8227fb7d'
EXPECTED_SIZE = 104701288


def main():
    raw = sys.stdin.buffer.read(65537)
    lines = raw.decode('utf-8').splitlines()
    if len(raw) > 65536 or len(lines) != 4 or lines[0] != '-myqnx.user' or lines[2] != '-myqnx.password' or not lines[1] or not lines[3]:
        sys.exit('Invalid QNX options-file format.')
    user, password = lines[1], lines[3]
    # QSC officially supports @options_file and recommends it to avoid password logs.
    # Parent /proc path works even if the launcher's shell closes inherited FDs.
    fd = os.memfd_create('qnx-options', 0)
    os.write(fd, raw)
    options = '@/proc/%d/fd/%d' % (os.getpid(), fd)

    def run(args):
        # Do not stream untrusted vendor output containing possible credentials.
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = result.stdout.decode('utf-8', errors='replace')
        print(output.replace(password, '[redacted]').replace(user, '[myQNX user]'), end='', flush=True)
        if result.returncode:
            sys.exit('QNX command failed (exit %d); installation is incomplete.' % result.returncode)

    def valid_installer():
        return (INSTALLER.exists() and INSTALLER.stat().st_size == EXPECTED_SIZE
                and hashlib.md5(INSTALLER.read_bytes()).hexdigest() == EXPECTED_MD5)

    if not QSC.exists():
        if not valid_installer():
            print('Authenticating to myQNX to download Software Center 2.0.4.', flush=True)
            cookies = http.cookiejar.CookieJar()  # no cookie file or saved login response
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))
            body = urllib.parse.urlencode({'userlogin': user, 'password': password}).encode()
            with opener.open('https://www.qnx.com/account/login.html', body, timeout=90) as response:
                response.read()  # discarded; never logged
            with opener.open(URL, timeout=180) as response:
                data = response.read(EXPECTED_SIZE + 1)
            if len(data) != EXPECTED_SIZE or hashlib.md5(data).hexdigest() != EXPECTED_MD5:
                sys.exit('Installer validation failed; login/MFA or download access may require the myQNX website. No response saved.')
            INSTALLER.write_bytes(data)
        INSTALLER.chmod(0o700)
        run([str(INSTALLER), 'force-override', 'disable-auto-start',
             'agree-to-license-terms', '/work/infra/state/qsc'])
    run([str(QSC), options, '-syncLicenseKeys', '-activateAll'])
    run([str(QSC), options, '-mirror'])
    if not Path('/root/qnx800/qnxsdp-env.sh').exists():
        run([str(QSC), options, '-destination', '/root/qnx800',
             '-setPolicy=conservative', '-installBaseline', 'com.qnx.qnx800'])
    # Dependencies provide target headers/libs (including aarch64); don't invent
    # an architecture-only package ID or disable host/target dependency filters.
    for package in ('com.qnx.qnx800.host.mkqnximage',
                    'com.qnx.qnx800.target.qemuvirt',
                    'com.qnx.qnx800.target.driver.virtio'):
        run([str(QSC), options, '-destination', '/root/qnx800', '-installPackage', package])
    run([str(QSC), '-destination', '/root/qnx800', '-listInstalled'])
    run([str(QSC), '-destination', '/root/qnx800', '-verifyInstallation'])
    run(['bash', '-c', 'source /root/qnx800/qnxsdp-env.sh >/dev/null && '
         'command -v qcc mkqnximage && '
         'printf "int main(void){return 0;}\\n" | '
         'qcc -Vgcc_ntoaarch64le -x c - -o /tmp/qnx-aarch64-smoke && '
         'file /tmp/qnx-aarch64-smoke && '
         'test -f "$QNX_TARGET/aarch64le/boot/sys/startup-qemu-virt" && '
         'test -f "$QNX_TARGET/aarch64le/sbin/devb-virtio"'])
    print('SDP package verification and aarch64 compile passed; QNX boot remains to be tested.')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        # Network/vendor exceptions may contain submitted data; never dump them.
        sys.exit('QNX bootstrap failed. Check network, myQNX access and official installation instructions; no exception details emitted.')
