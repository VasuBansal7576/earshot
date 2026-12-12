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
