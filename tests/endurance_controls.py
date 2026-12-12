"""Control failures must neither end capture nor resume an unrelated PID."""
import sys
from pathlib import Path
import subprocess
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'qnx'))
import endurance as test

for pid in (250,500):
    with patch.object(test,'stats',return_value={'ai_pid':pid}), \
         patch.object(test.subprocess,'run',side_effect=[subprocess.TimeoutExpired('ssh',45),None]) as run:
        command='kill -STOP 250 && (sleep 1; kill -CONT 250)'
        result=test.signal_worker(command,250)
        assert result.returncode==124
        assert run.call_count==(2 if pid==250 else 1)
        if pid==250:assert run.call_args.args[0]==test.SSH+['kill -CONT 250']
with patch.object(test,'query_stats',side_effect=[TimeoutError(),{'blocks':96}]):
    assert test.stats()=={'blocks':96}
print('Control timeout and replacement PID checks passed.')
