"""Regression tests for the precise event/acknowledgement join. No guest required."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'qnx'))
import endurance
import fault_session as channel
from verify_endurance import verified_trials
from complete_trials import confirmed

for seconds in (.09999, 5.0001, float('nan'), float('inf')):
    try:
        channel.command('hang', seconds)
    except ValueError:
        pass
    else:
        raise AssertionError('invalid pause accepted')
assert channel.command('hang', .1)=='hang_ai 100000'
assert channel.command('hang', 5)=='hang_ai 5000000'
assert channel.command('kill', 0)=='kill_ai'

before=dict(ai_pid=250,ai_ready_pid=250,blocks=1,action_serial=8)
stop=dict(t="stats",action_serial=9,action=2,action_rc=0,action_pid=250,
          action_ns=9000000000,ai_pid=250,ai_ready_pid=250,stopped_pid=250,
          resume_ns=0,resume_rc=0,silent_blocks=0)
done={**stop,"stopped_pid":0,"resume_ns":9100250000}
assert channel.matches(done,"hang",9,250,100000)
for change in ({"ai_pid":500},{"ai_ready_pid":500},{"action_pid":500},{"action_rc":-1},
               {"resume_rc":-1},{"resume_ns":9099999999},{"action_serial":10}):
    assert not channel.matches({**done,**change},"hang",9,250,100000)

with patch.object(channel,'ws_connect') as conn, patch.object(channel,'ws_send_text') as send, \
     patch.object(channel,'ws_recv_json',side_effect=[stop,done,TimeoutError()]):
    session=channel.FaultSession(7101)
    row=session.request("hang",.1,before)
    assert confirmed(row)
    assert not confirmed(session.request("kill",0,{**before,"action_serial":9}))
    assert send.call_count==2 and conn.call_count==1 and session.sock is None
    # A timeout cannot automatically resend a signal or resume a different worker.
    conn.return_value.close.assert_called_once()

a=dict(serial=9,pid=250,action=2,at_ns=9000000000,rc=0,hold_us=100000)
b=dict(serial=9,pid=250,action="resume_ai",at_ns=9100250000,rc=0)
assert list(verified_trials([row],[a,b]))==[row]
for items in ([a],[b],[a,{**b,"pid":500}],[a,{**b,"rc":-1}],
              [{**a,"hold_us":101000},b], [{**a,"at_ns":9000000001},b]):
    assert not list(verified_trials([row],items))
try:
    list(verified_trials([row,row],[a,b]))
except ValueError:
    pass
else:
    raise AssertionError("double-counted a single pause")
with patch.object(endurance,'query_stats',side_effect=[TimeoutError(),{'blocks':96}]):
    assert endurance.stats()=={'blocks':96}
print("Controller bounds, PID replacement, timeout, duration, exact signal join and duplicate rejection passed.")
from delivery import late_intervals,host_delivery
import numpy as np
from tempfile import TemporaryDirectory

def late(finish,held):
    ns=np.array([0,6,12,28,34])*1_000_000
    return late_intervals(ns,np.array(finish)*1000000,np.array(held),
                          np.ones(5,dtype=int),ns+35000,np.full(5,12),np.arange(5))

# The 16 ms separation between ticks 2 and 3 belongs to outputs 1 and 2.
rows=late([6.02,12.02,28.03,34.02,40.05],[0]*5)
assert len(rows)==1 and rows[0]['tick']==2 and rows[0]['trigger_interval_ms']==16
assert abs(rows[0]['trigger_to_finish_us']-30)<1e-4
assert late([6.02,12.02,28.03,34.02,40.05],[0,0,0,1,0])[0]['trigger_interval_ms'] is None
assert late([6.02,12.02,28.03,34.02,50.05],[0]*5)[-1]['trigger_interval_ms'] is None
with TemporaryDirectory() as d:
    p=Path(d)/'timing.csv'
    p.write_text('seq,host_send_ns,host_receive_ns,round_trip_ms\n0,1,24000001,24.0\n1,6000001,56000001,50.0\n')
    host=host_delivery(p,2)
    assert host['over_24ms']==1 and host['over_48ms']==0 and host['round_trip_p50_p99_max_ms'][2]==50.0
    try:
        host_delivery(p,3)
    except AssertionError:
        pass
    else:
        raise AssertionError('short recording accepted')
print('Matched output pulses to the next input tick and checked both host timing stamps.')

# Booting the same disk leaves a previous rotation behind. Do not ingest its
# overlapping tick IDs, retransmit it or drop the final active fragments.
import gzip
with TemporaryDirectory() as d, patch.object(endurance,'D',Path(d)):
    pulled=[]
    archive=endurance.TraceArchive
    versions={name+'.previous':b'old' for name in archive.names}
    def fake_guest(script):
        name=script.split()[-1]
        pulled.append(name)
        return gzip.compress(name.encode()+versions[name])
    with patch.object(archive,'identity',side_effect=lambda path:versions.get(path,b'')), \
         patch.object(archive,'guest',side_effect=fake_guest):
        stream=archive()
        stream.pull()
        assert not pulled
        versions['trace.jsonl.previous']=b'next'
        stream.pull()
        stream.pull()
        assert pulled==['trace.jsonl.previous']
        versions.update({k:b'active' for k in archive.names})
        stream.pull(True)
        assert pulled[1:]==list(archive.names)
        assert {f.read_bytes() for f in Path(d).glob('trace*')}=={p.encode()+versions[p] for p in pulled}
print('Excluded stale rotations. Archived each new segment once, including both final pieces.')

import soundfile as sf
from verify_endurance import audit_pcm
with TemporaryDirectory() as d:
    p=Path(d)
    x=np.full((480000,2),.03,dtype='float32')
    y=x.copy()
    y[96:192]=0
    y[384:480]=1e-7
    sf.write(p/'reference.wav',x,16000,subtype='FLOAT')
    sf.write(p/'in.wav',x,16000,subtype='FLOAT')
    sf.write(p/'out.wav',y,16000,subtype='FLOAT')
    r=audit_pcm(p,p/'reference.wav',5000)
    assert r['unexpected_zero']==r['all_zero']==1 and r['near_silence']==2
    x[-1,1]=.01
    sf.write(p/'in.wav',x,16000,subtype='FLOAT')
    try:
        audit_pcm(p,p/'reference.wav',5000)
    except ValueError:
        pass
    else:
        raise AssertionError('Changed final sample accepted')
print('Distinguished silence, low-level returns and a one-sample input mismatch.')
