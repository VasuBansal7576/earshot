#!/bin/sh
cd /data/earshot || exit 1
if [ -s run/plms.pid ] && [ -e /dev/earshot-plms ]; then
    export LD_LIBRARY_PATH=/data/earshot/plms/usr/lib:/proc/boot:/system/lib
    ./plms/usr/sbin/plmsctrl -i earshot-plms stop workers || exit 1
    ./plms/usr/sbin/plmsctrl -i earshot-plms shutdown || exit 1
    count=0
    while [ -e /dev/earshot-plms ]; do
        count=$((count+1))
        if [ "$count" -ge 10 ]; then echo 'QPLMS is still running'; exit 1; fi
        sleep 1
    done
fi
if [ -f run/earshot-supervisor.pid ]; then kill -TERM "$(cat run/earshot-supervisor.pid)" 2>/dev/null; fi
if [ -f run/earshot-supervisor-small.pid ]; then kill -TERM "$(cat run/earshot-supervisor-small.pid)" 2>/dev/null; fi
sleep 1
for f in run/earshot-*.pid; do
    [ -f "$f" ] || continue
    kill -TERM "$(cat "$f")" 2>/dev/null
done
sleep 1
rm -f run/*.pid
exit 0
