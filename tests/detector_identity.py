"""Bind positive and negative results to the same deployed detector."""
import hashlib
from pathlib import Path

def identity():
    root=Path(__file__).resolve().parents[1]
    files=['core/safety.c','core/safety.h','core/adapter.c','core/confirmation.h',
           'qnx/src/extended_adapter.c','core/ladder.c','core/limiter.c','core/pipeline.c']
    return {name: hashlib.sha256((root/name).read_bytes()).hexdigest() for name in files}
