"""Regression for stale QNX rotations after a service restart."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'qnx'))
from source_trace import source_rows,last_session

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
stale=[json.loads(line) for line in old]
active=[dict(json.loads(line),session=4) for line in new]
assert last_session(stale+active,2)==active
assert last_session([dict(stale[-1],session=4)]+active,2)==active
for partial in (active[1:],active[:1]+active[2:],active[:-1],stale):
    try:last_session(partial,2)
    except ValueError:continue
    raise AssertionError('Accepted partial or unversioned recording')
