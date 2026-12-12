"""Reserve priority for the QNX TCP/IP stack during all-core load tests only.
Use this on the dedicated development guest. Never operate on a mixed-priority stack.
"""
from contextlib import contextmanager
import re,subprocess
from acceptance import SSH

def guest(command):
    return subprocess.check_output(SSH+[command],text=True,timeout=20)

def stack():
    rows=[]
    for line in guest('pidin | grep "io-sock "').splitlines():
        m=re.fullmatch(r'\s*(\d+)\s+(\d+)\s+\S*/io-sock\s+(\d+[rf])\s+.*',line)
        if m:rows.append(m.groups())
    pids={p for p,t,v in rows}
    if len(pids)!=1:raise RuntimeError('Expected one io-sock in the Earshot VM')
    return pids.pop(),{int(t):v for p,t,v in rows}

@contextmanager
def transport_priority():
    pid,original=stack()
    if set(original.values())!={'21r'}:
        raise RuntimeError('Nonstandard io-sock configuration. Skipping change.')
    try:
        guest(f'slay -P 24r {pid}; test $? -eq 1')
        actual,values=stack()
        if actual!=pid or set(values.values())!={'24r'}:
            raise RuntimeError('Stack priority was not applied')
        yield
    finally:
        current,values=stack()
        if current!=pid:raise RuntimeError('Stack PID changed, refusing to touch the replacement')
        guest(f'slay -P 21r {pid}; test $? -eq 1')
        if set(stack()[1].values())!={'21r'}:raise RuntimeError('Stack restoration failed')
