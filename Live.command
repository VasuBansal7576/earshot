#!/bin/bash
# Double-click to open a private, silent-until-started listening session.
set -eu
cd "$(dirname "$0")"
if ! curl --fail --silent --max-time 2 http://127.0.0.1:7001/stats >/dev/null 2>&1; then
    if [[ -s infra/vm/a64-secure/.earshot-ready && -x infra/qnx-hvf-runtime/install/bin/qemu-system-aarch64 ]]; then
        bash infra/boot_qnx.sh --secure
        source infra/env.sh
        guest=(ssh -p 2222 -i "$PWD/infra/state/ssh/guest" -o BatchMode=yes -o ConnectTimeout=2 -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$PWD/infra/state/ssh/known_hosts" root@127.0.0.1)
        for attempt in {1..18}; do
            if "${guest[@]}" 'test -x /data/earshot/start.sh' 2>/dev/null; then
                "${guest[@]}" 'cd /data/earshot && ./start.sh' >/dev/null
                break
            fi
            sleep 1
        done
    fi
fi
if [[ -s infra/state/ssh/known_hosts && -s infra/state/ssh/guest ]] &&
    curl -fsS --max-time 2 http://127.0.0.1:7001/stats >/dev/null 2>&1; then
    exec ./Listen.command --live --low-delay "$@"
fi
exec ./Listen.command --live "$@"
