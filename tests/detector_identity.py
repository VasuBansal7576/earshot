"""Bind positive and negative results to the same deployed detector."""
import hashlib
from pathlib import Path

def identity():
    root=Path(__file__).resolve().parents[1]
    files=['core/safety.c','core/safety.h','core/adapter.c','core/confirmation.h','core/coherence.h','core/alternating.h',
           'qnx/src/extended_adapter.c','core/ladder.c','core/limiter.c','core/pipeline.c',
           'core/fit.c','core/mixer.c','core/ladder.h','core/pipeline.h','core/common.h',
           'core/fit.h','core/limiter.h','core/mixer.h','core/adapter.h','core/reference_filters.h','qnx/include/pipeline.h',
           'tests/alarm_route.py','tests/alarm_route.c','tests/decoys.py','world/synth.py']
    return {name: hashlib.sha256((root/name).read_bytes()).hexdigest() for name in files}
