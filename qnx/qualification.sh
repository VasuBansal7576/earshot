#!/bin/bash
# Run only in the throwaway tree staged by qualify.py. A failed test stays failed.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ ${EARSHOT_RECHECK:-} == "$PWD" && ${EARSHOT_TRIAL:-} == local && -f inputs.json &&
   ! -e docs/evidence/field/build.json && ! -e infra/vm/a64-secure &&
   ! -e infra/vm/a64-appliance && ! -e bridge/out ]] || { echo "Start with make qualify"; exit 1; }
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_MAX_THREADS=1
export PYTHONUNBUFFERED=1
py=world/.venv/bin/python
finish(){
    local rc=$?
    trap - EXIT
    if [[ -f infra/state/appliance.pid ]]; then "$py" qnx/stop_appliance.py || rc=1; fi
    if [[ -f infra/state/development.pid ]]; then "$py" qnx/stop_appliance.py --recheck-development || rc=1; fi
    echo "Kept measurements in $PWD/docs/evidence/field"
    exit "$rc"
}
trap finish EXIT
make setup
"$py" qnx/dev_ports.py ready
"$py" tests/package_inputs.py
make contract
make detector-time
make alarm
make classes
make reference-audio
bash qnx/secure/appliance.sh
"$py" qnx/cold_boot.py
"$py" qnx/build_record.py --record
"$py" qnx/parity.py
models/.venv/bin/python models/bank_parity.py
make benchmark
make mixer
make restart
make load
make fitting
"$py" qnx/hearing_trial.py --packets 10
hearing/.venv/bin/python hearing/score_field.py --workers 2
"$py" qnx/stop_appliance.py --recheck-development
"$py" qnx/local_soak.py --staged
status=0
"$py" tests/gate.py --verbose --trial local || status=$?
"$py" tests/gate.py --check --trial local
exit "$status"
