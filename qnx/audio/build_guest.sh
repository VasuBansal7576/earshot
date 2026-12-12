#!/bin/bash
# Link only the network-independent ring and process primitives from common.o.
set -euo pipefail
cd "$(dirname "$0")/../.."
source infra/env.sh
mkdir -p qnx/build/sound
docker run --rm --platform linux/amd64 -v "$QNX_SDP:/root/qnx800:ro" -v "$QNX_LICENSE:/root/.qnx" \
    -v "$PWD:/work" -w /work "$QNX_HVF_IMAGE" bash -ec '
    source /root/qnx800/qnxsdp-env.sh >/dev/null
    qcc -Vgcc_ntoaarch64le -std=c11 -D_QNX_SOURCE -O2 -Wall -Wextra -Werror \
        qnx/audio/audio_trial.c qnx/audio/virtio_snd.c qnx/build/real-real-ort/common.o \
        qnx/build/real-real-ort/core-fit.o -lsocket -lm -o qnx/build/sound/audio-trial'
