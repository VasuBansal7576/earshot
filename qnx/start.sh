#!/bin/sh
set -e
cd /data/earshot
AI_MODE=stub
[ ! -f runtime.conf ] || . ./runtime.conf
export LD_LIBRARY_PATH=/data/earshot/lib:${LD_LIBRARY_PATH:-/proc/boot:/system/lib}
default_compute=1000
[ "$AI_MODE" != ort ] || default_compute=0
if [ -f run/supervisor.pid ] && kill -0 "$(cat run/supervisor.pid)" 2>/dev/null; then
    echo 'Earshot already running'; exit 0
fi
mkdir -p run logs
./earshot-supervisor --init
: > trace.jsonl
launch() {
    name=$1; shift
    nohup "./$name" "$@" > "logs/$name.log" 2>&1 < /dev/null &
    echo $! > "run/$name.pid"
}
launch earshot-out
launch earshot-safety
launch earshot-chaos
launch earshot-trace /data/earshot/trace.jsonl
launch earshot-ctl /data/earshot/index.html
sleep 1
if [ "$PIPELINE_MODE" = real ]; then echo cafe > /dev/earshot/preset; fi
if [ "$AI_MODE" = ort ] && [ "${AI_COMPUTE_US:-0}" = 0 ]; then
  : >logs/earshot-supervisor.log
  : >logs/earshot-supervisor-small.log
  launch earshot-supervisor --observe
  cp run/earshot-supervisor.pid run/supervisor.pid
  export LD_LIBRARY_PATH=/data/earshot/plms/usr/lib:$LD_LIBRARY_PATH
  ./plms/usr/sbin/plms -d -i earshot-plms /data/earshot/workers.plms
  nohup ./plms/usr/sbin/plms -i earshot-plms -s workers /data/earshot/workers.plms >logs/plms.log 2>&1 </dev/null &
  echo $! >run/plms.pid
else
launch earshot-supervisor "${AI_COMPUTE_US:-$default_compute}" big
cp run/earshot-supervisor.pid run/supervisor.pid
if [ "$AI_MODE" = ort ]; then
  nohup ./earshot-supervisor "${AI_COMPUTE_US:-$default_compute}" small > logs/earshot-supervisor-small.log 2>&1 < /dev/null &
  echo $! > run/earshot-supervisor-small.pid
fi
fi
sleep 1
launch earshot-io
sleep 1
for f in run/earshot-*.pid; do kill -0 "$(cat "$f")" || { echo "Failed: $f"; exit 1; }; done
tries=0
while [ "$tries" -lt 15 ]; do
    stats=$(cat /dev/earshot/stats)
    if echo "$stats" | grep -q '"ai_ready_pid":[1-9]'; then
        if [ "$AI_MODE" != ort ] || echo "$stats" | grep -q '"small_ready_pid":[1-9]'; then
            echo "$stats"; exit 0
        fi
    fi
    tries=$((tries + 1)); sleep 1
done
echo 'AI initialization did not complete; inspect logs/earshot-supervisor*.log' >&2
exit 1
