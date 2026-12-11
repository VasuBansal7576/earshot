"""Regression for stale QNX rotations after a service restart."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'qnx'))
from source_trace import source_rows

def row(tick,seq,held=False):
    return json.dumps(dict(id=tick,seq=seq,host_repeat=held))
old=[row(800,1),row(801,2)]
new=[row(1,0),row(2,0,True),row(3,1)]
assert len(source_rows(old+new,0,801,2))==2
assert len(source_rows(new,0,3,2))==2
assert len(source_rows([row(10,0),row(11,1)],9,11,2))==2
for bad in [new[1:],new[:1]+new[2:],[row(1,0),row(2,0)]]:
    try:source_rows(bad,0,3,2)
    except ValueError:continue
    raise AssertionError('Accepted missing or duplicate records')
print('Trace rotation, restart, sequence and held-input cases passed.')
