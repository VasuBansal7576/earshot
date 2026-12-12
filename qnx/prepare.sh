#!/bin/bash
# Starts from the licensed SDK and host compiler container in BUILD.md.
set -euo pipefail
cd "$(dirname "$0")/.."
source infra/env.sh
for tool in docker uv ffmpeg git ssh node clang; do command -v "$tool" >/dev/null || { echo "Missing $tool"; exit 1; }; done
if ! docker info >/dev/null 2>&1; then bash infra/start_colima.sh; fi
docker image inspect "$QNX_HVF_IMAGE" >/dev/null
if [[ -z ${EARSHOT_RECHECK:-} ]]; then python3 infra/foundation.py --prepare; fi
for file in "$QNX_SDP/qnxsdp-env.sh" "$QNX_HVF_HOME/install/bin/qemu-system-aarch64" infra/state/ssh/{guest,guest.pub,known_hosts} infra/vm/a64/local/options; do
    test -f "$file" || { echo "Missing $file. Finish the licensed host setup and SSH verification in BUILD.md."; exit 1; }
done
prepare_env(){
    if [[ ! -x "$1/.venv/bin/python" ]]; then
        uv venv --python 3.11 "$1/.venv"
    fi
    uv pip install --python "$1/.venv/bin/python" -r "$1/$2"
    uv pip check --python "$1/.venv/bin/python"
}
prepare_env world requirements.txt
prepare_env models requirements.lock.txt
prepare_env hearing requirements.lock.txt
rev=135eaeb99834f92ff3afb6e58843f0f564ef2105
if [[ ! -d models/upstream ]]; then
    git clone --depth 1 https://github.com/ooshyun/fine_grained_soundscape_control.git models/upstream
    git -C models/upstream fetch --depth 1 origin "$rev"
    git -C models/upstream checkout --detach "$rev"
fi
[[ "$(git -C models/upstream rev-parse HEAD)" = "$rev" ]] || { echo "Expected UW source $rev in models/upstream"; exit 1; }
mkdir -p models/{logs,out/quality,out/demo,downloads/quality} bridge/out core/out
models/.venv/bin/python models/fetch_voice.py
models/.venv/bin/python models/app_inputs.py
for model in big small big5 mlp5; do
    if [[ ! -s models/out/$model-last.onnx || ! -s models/out/$model-last-interface.json ]]; then
        models/.venv/bin/python models/export_onnx.py --models "$model" --checkpoint last
    fi
done
models/.venv/bin/python models/qnx_ort/fetch_prebuilt.py
world/.venv/bin/python world/bootstrap.py
for sound in mix a b me exchange focus-a focus-b focus-auto; do
    if [[ ! -s "models/out/voice/demo/$sound.wav" ]]; then
        models/.venv/bin/python models/voice_demo.py --samples-only
        break
    fi
done
if [[ ! -s world/out/talk_with_friend/mix_binaural.wav || ! -s world/out/eval/index.json ]]; then
    (cd world && .venv/bin/python scenes.py --demo --eval-count 200 --seed 42 --target-speech-dbfs -21.0)
fi
world/.venv/bin/python world/recipes.py --verify-inputs
if [[ ! -f infra/vm/a64-secure/.earshot-ready ]]; then bash qnx/secure/build.sh; fi
world/.venv/bin/python qnx/cold_boot.py --development
