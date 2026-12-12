"""Damage local copies of the public evidence. No active measurement is touched."""
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import tempfile
from evidence import FIELD, check_soak, check_route, hearing, read, lines, require
from trial_paths import primary


@contextmanager
def changed(path, transform):
    before=path.read_bytes()
    try:
        payload=transform(before)
        require(payload!=before,'Test did not change its input')
        path.write_bytes(payload)
        yield
    finally:
        path.write_bytes(before)


def reject(path, transform, reader):
    with changed(path,transform):
        try:
            reader()
        except ValueError:
            return
        raise AssertionError(f'Accepted tampered evidence in {path.name}')


def updated(**values):
    def transform(data):
        obj=json.loads(data)
        obj.update(values)
        return json.dumps(obj).encode()
    return transform


def checks(series):
    with tempfile.TemporaryDirectory(prefix='earshot-audit-') as temp:
        trial=Path(temp)/'series'
        browser=Path(temp)/'timeline'
        shutil.copytree(series.evidence,trial)
        shutil.copytree(series.timeline,browser)
        verify=lambda:check_soak(trial,browser)
        result=verify()
        reject(trial/'endurance.json',updated(kills=0),verify)
        reject(trial/'endurance.json',updated(max_output_gap_blocks=100001),verify)
        reject(browser/'ticks.u32',lambda d:d[:-1],verify)
        reject(browser/'events.json',updated(events=[]),verify)
        reject(trial/'signals.jsonl',lambda d:d[d.find(b'\n')+1:],verify)
        reject(trial/'faults.csv',lambda d:d.split(b'\n',2)[0]+b'\n'+d.split(b'\n',2)[2],verify)
        if result['intervals_over_12ms']:
            reject(trial/'late.json',lambda _d:b'[]',verify)
        if result['kill_windows_over_12ms']:
            reject(trial/'endurance.json',updated(kill_windows_over_12ms=0),verify)
        print('Rejected changed block history, mismatched signal counts, omitted attempts and wrong gap claims.')
        folder=Path(temp)/'other'
        shutil.copytree(FIELD/'982451',folder/'982451')
        rerun=lambda:check_route(folder)
        rerun()
        reject(folder/'982451/alarm_route.csv',lambda d:d+b'\n',rerun)
        reject(folder/'982451/alarm_route.json',updated(detected=501),rerun)
        print('Rejected a changed alarm CSV and a wrong detection total.')
        if not (FIELD/'hearing.json').is_file():
            return
        for name in ('hearing.json','scores.csv','profiles.csv','profile_captures.json','build.json'):
            shutil.copy2(FIELD/name,folder/name)
        listen=lambda:hearing(folder)
        listen()
        reject(folder/'scores.csv',lambda b:b.replace(b',',b' ',1),listen)
        reject(folder/'profile_captures.json',updated(records=[]),listen)
        reject(folder/'hearing.json',updated(bootstrap={'draws':2,'seed':0}),listen)
        print('Rejected modified listener scores, missing returns and different resampling details.')
        from direction_evidence import validate_challenge, validate_listening
        for name in ('direction.json','direction_times.jsonl','direction_trials.jsonl'):
            shutil.copy2(FIELD/name,folder/name)
        spatial=lambda:validate_challenge(folder)
        examples=spatial()
        reject(folder/'direction_times.jsonl',lambda b:b.split(b'\n',1)[1],spatial)
        reject(folder/'direction_trials.jsonl',lambda b:b.replace(b'head_on',b'alone',1),spatial)
        reject(folder/'direction.json',updated(delay=32),spatial)
        if (FIELD/'direction_hearing.json').is_file():
            for name in ('direction_hearing.json','direction_captures.json','direction_scores.csv'):
                shutil.copy2(FIELD/name,folder/name)
            directional=lambda:validate_listening(examples,folder)
            directional()
            reject(folder/'direction_scores.csv',lambda b:b.replace(b'forward',b'speech',1),directional)
            reject(folder/'direction_captures.json',updated(records=[]),directional)
            reject(folder/'direction_hearing.json',updated(pairs=[]),directional)
        print('Rejected altered talker comparisons, timing logs and sample offsets.')


if __name__=='__main__':
    checks(primary())
