#!/bin/sh
cd /data/earshot || exit 1
# Supervisor reaps its AI before other services are stopped.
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
