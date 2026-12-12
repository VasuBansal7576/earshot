"""Independent checks on the public trial rows. No SDK, model weights or audio required."""
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean, median
import sys

import numpy as np

from detector_identity import identity

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'qnx'))
from build_record import check as check_build
from verify_endurance import verified_trials

FIELD = ROOT / 'docs/evidence/field'
HISTORY = ROOT / 'docs/evidence/full'
CEILING = 10**(-6/20)
SEED = 982451


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def rows(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def require(value, reason):
    if not value:
        raise ValueError(reason)


def averages(directory, dataset, model=None):
    """Recreate both SNR measures from the underlying scenes."""
    summary = read(directory / (dataset+'.json'))
    groups = defaultdict(list)
    records = rows(directory / (dataset+'.csv'))
    if model:
        summary = summary[model]
        records = [r for r in records if r['model'] == model]
    seen = set()
    for r in records:
        label = r.get('class') or r['label']
        key = (r.get('scene') or r['seed'], label)
        require(key not in seen, f'{dataset} duplicate {key}')
        seen.add(key)
        groups[label].append((float(r['snri_db']), float(r['si_snri_db'])))
    require(groups.keys() == {k for k,v in summary.items() if v['n']} and
            all(v['n'] or v['mean_db'] is None for v in summary.values()), dataset+' classes differ')
    for label, values in groups.items():
        stats = summary[label]
        require(all(math.isfinite(v) for row in values for v in row) and len(values) == stats['n'] and all(
            math.isclose(fmean(samples), stored, abs_tol=1e-6)
            for samples, stored in zip(zip(*values), stats['mean_db'], strict=True)),
            f'{dataset} does not reproduce {label}')
        if not model:
            require(all(math.isclose(median(samples), stored, abs_tol=1e-6)
                        for samples, stored in zip(zip(*values), stats['median_db'], strict=True)),
                    f'{dataset} median does not reproduce {label}')
    return summary


def speech_pairs(folder):
    """Verify scene identity across the two controls and three shipped modes."""
    modes = {}
    for name in ('guided', 'hybrid', 'mlp', 'separation'):
        for r in rows(folder/(name+'.csv')):
            if r['class'] == 'speech':
                scenes = modes.setdefault(r['model'], {})
                require(r['scene'] not in scenes, 'Repeated speech scene')
                scenes[r['scene']] = float(r['snri_db'])
    require(set(modes) == {'big','mlp5','big5','big20','hybrid'}, 'Missing separation control')
    keys = set(modes['big'])
    require(all(set(s) == keys for s in modes.values()) and
            {s.split('_')[1] for s in keys} == {f'{i:04d}' for i in range(200)},
            'The same 200 scenes must be measured in all five modes')
    difference = [modes['hybrid'][s] - modes['mlp5'][s] for s in sorted(keys)]
    panels = []
    for name in ('balanced', 'balanced_live', 'balanced_hybrid'):
        examples = rows(folder/(name+'.csv'))
        require(len(examples)==700 and {int(r['seed']) for r in examples}==set(range(80310,80510)),
                'Expected 2 to 5 labels for each of 200 seeded mixtures')
        panels.append({(r['seed'],r['label']):(r['sources'],r['hrtf'],r['indices']) for r in examples})
    require(len(panels[0])==700 and panels[0]==panels[1]==panels[2], 'Different sources or directions in class panels')
    return dict(pairs=len(keys), better=sum(d>0 for d in difference), worse=sum(d<0 for d in difference),
                mean=fmean(difference), minimum=min(difference), maximum=max(difference))


def check_route(folder, unity=False):
    prefix = folder / (str(SEED) + ('-unity' if unity else ''))
    data = read(prefix / 'alarm_route.json')
    source = prefix / 'alarm_route.csv'
    trials = rows(source)
    require(data['source'] == identity() and data['seed'] == SEED and data['csv_sha256'] == sha(source),
            'Alarm sources, seed or CSV changed')
    require(data['flags'] == (['-DES_CUE_GAIN_DB=0'] if unity else []), 'Wrong cue gain')
    require(len(trials) == data['events'] == 500 and sorted(Counter(t['kind'] for t in trials).values()) == [100]*5,
            'Unbalanced alarm trial')
    named = [float(t['first_ms']) for t in trials if t['first_ms']]
    joint = sum(bool(t['first_ms']) and float(t['active_delta_db']) >= -1e-6 for t in trials)
    ears = sum(min(float(t['left_db']), float(t['right_db'])) >= -1e-6 for t in trials)
    require(len(named) == data['detected'] and joint == data['joint_detection_and_level'] and
            ears == data['both_ears_at_input'] and np.allclose(np.percentile(named, [50, 99, 100]),
                data['latency_ms_p50_p99_max'], rtol=1e-10), 'Detection or level counts differ')
    require(all(math.isfinite(float(t['active_delta_db'])) and 0 <= float(t['peak']) <= CEILING
                for t in trials), 'Alarm peak or level invalid')
    return data


def check_plan(folder):
    plan = read(folder / 'alarm_plan.json')
    require(plan['source'] == identity() and plan['seed'] == SEED and plan['events'] == 500 and
            plan['required_detected'] == plan['required_level'] == 495 and
            plan['decoy_seconds'] == 3600 and plan['max_false_per_hour'] == 1,
            'Alarm protocol or sources changed')


def check_soak(folder, timeline):
    """Reconcile guest serials, worker identity and the entire compact output history."""
    run = read(folder / 'endurance.json')
    if 'trace_rows' not in run:
        raise FileNotFoundError('Finish processing the endurance trace')
    trials = list(verified_trials(lines(folder / 'attempts.jsonl'), lines(folder / 'signals.jsonl')))
    by_id = {r['i']:r for r in trials}
    faults = rows(folder / 'faults.csv')
    index = read(timeline / 'events.json')
    events = {i:(k, a, b, ms) for i,k,a,b,ms in index['events']}
    require(len(by_id) == len(trials) == run['verified_actions'] and
            len(events) == len(index['events']) == len(faults) and
            set(by_id) == set(events) == {int(r['index']) for r in faults},
            'Unmatched signals, verified requests or timing windows')
    raw = timeline / 'ticks.u32'
    require(sha(raw) == index['sha256'] and raw.stat().st_size == run['trace_rows'] * 4,
            'Timeline length or digest differs')
    words = np.fromfile(raw, dtype='<u4')
    steps = (words >> 28) & 3
    held = (words >> 31) != 0
    microseconds = words & 0xfffffff
    require(len(words) == index['ticks'] and int(held.sum()) == run['host_repeats'] and
            len(words)-int(held.sum()) == index['blocks'] == run['blocks'] == run['counters']['source_blocks'] and
            int(steps.max()) < 3 and
            int(np.count_nonzero(words & (1 << 30))) == run['alarm_active_blocks'] and
            np.bincount(steps[~held], minlength=3).tolist() == [run['ladder'][x] for x in ('RAW','SMALL','BIG')],
            'Timeline flags differ from the measured counts')
    require(abs(float(microseconds.max()) - 1000*run['finish_interval_ms_p50_p99_max'][2]) <= .500001 and
            int(microseconds.argmax()) == index['slowest'], 'Worst interval differs')
    pcm=run['pcm']
    require(pcm['identical_input'] and pcm['frames']==run['blocks']*96==pcm['source_loops']*480000 and
            pcm['all_zero']==run['zero_pcm'] and pcm['unexpected_zero']<=pcm['all_zero'] and
            all(len(pcm[key])==64 for key in ('returned_pcm_sha256','sent_pcm_sha256','reference_pcm_sha256')),
            'Unverified input, output or silent block count')
    sequences=np.cumsum(~held)-1
    # Intervals at the 12 ms boundary use the exact nanosecond measurements.
    late = read(folder / 'late.json')
    ticks = {r['tick'] for r in late}
    require(late == index['late'] and len(late) == len(ticks) == run['intervals_over_12ms'] and
            set(np.flatnonzero(microseconds > 12000)) <= ticks and
            all(0 < r['tick'] < len(words) and r['interval_ms'] > 12 and
                r['seq']==sequences[r['tick']] and r['held']==held[r['tick']] and
                r['lane']==('RAW','SMALL','BIG')[steps[r['tick']]] and
                abs(float(microseconds[r['tick']])-1000*r['interval_ms']) <= .500001
                for r in late), 'Long intervals omitted or misreported')
    require(sum((r['trigger_interval_ms'] or 0)>12 for r in late) == run['intervals_over_12ms_after_late_tick']
            and sum(r['trigger_interval_ms'] is None for r in late) == run['intervals_over_12ms_without_tick_stamp']
            and run['host_delivery']['blocks'] == run['blocks'], 'Timing attribution differs')
    counts = Counter()
    failures = 0
    killed = set()
    for row in faults:
        i = int(row['index'])
        request = by_id[i]
        kind, start, end, ms = events[i]
        require(kind == row['action'] == request['action'] and 0 <= start < end-1 < len(words) and
                ms == int(request['requested_s']*1000+.5), 'Wrong action, hold or timing window')
        require(int(row['seq'])==sequences[start] and
                np.count_nonzero(words[start:end] & (1 << 30))==int(row['alert_blocks']) and
                np.bincount(steps[start:end], minlength=3).tolist() ==
                [int(row[k]) for k in ('RAW','SMALL','BIG')], 'Wrong fallback counts')
        gap = float(row['max_finish_interval_ms'])
        require(abs(float(microseconds[start+1:end].max()) - gap*1000) <= .500001, 'Gap differs in trial')
        counts[kind] += 1
        if kind == 'kill':
            killed.add(request['pid'])
            failures += gap > 12
        if kind == 'hang':
            require(.1 <= request['requested_s'] <= 5, 'Pause outside range')
    require(counts == run['actions'] and len(killed) == counts['kill'] == run['kills'] == run['kill_pid_matches']
            and counts['hang'] == run['hangs'] == run['verified_pauses']
            and failures == run['kill_windows_over_12ms'], 'Fault totals differ')
    maxima=[float(r['max_finish_interval_ms']) for r in faults if r['action']=='kill']
    require(np.allclose(np.percentile(maxima,[50,99,100]),run['kill_window_maxima_ms_p50_p99_max'],rtol=1e-10)
            and max(0,int(max(maxima)//6)-1)==run['max_output_gap_blocks'],
            'Worst kill interval differs')
    return run

def hearing(folder):
    """Check exact captures, matched inputs, delays and both score tables without the model."""
    report=read(folder/'hearing.json')
    captures=read(folder/'profile_captures.json')
    records=captures['records']
    build=sha(folder/'build.json')
    require(report['capture_sha256']==sha(folder/'profile_captures.json') and
            report['scores_sha256']==sha(folder/'scores.csv') and
            report['profiles_sha256']==sha(folder/'profiles.csv'),'Hearing results have changed')
    profiles=('mild','moderate','sloping_hf')
    demos=('cafe','street','kitchen','park','home_alone','talk_with_friend')
    short=[f'scene_{i:04d}_{demos[i%6]}' for i in range(30)]
    expected={('_calibration',p,False) for p in profiles}
    expected.update((scene,p,True) for p in profiles for scene in demos)
    expected.update((scene,'moderate',ai) for scene in short for ai in (True,False))
    actual={(r['scene'],r['profile'],r['ai_enabled']) for r in records}
    require(actual==expected and len(actual)==len(records)==81,'Missing or duplicate hearing recordings')
    excluded=captures['excluded']
    packet_window=captures.get('packet_window',4)
    require(type(packet_window) is int and packet_window in (4,10) and
            all(type(r.get('packet_window',4)) is int and r.get('packet_window',4)==packet_window
                for r in records+excluded),'Hearing packet window changed within the series')
    counts=Counter((r['scene'],r['profile'],r['ai_enabled']) for r in excluded)
    require(not captures['physical_playback'] and captures['guest_delacktime_ms']==1 and
            all(r['midstream_repeats']>0 and r['build_sha256']==build for r in excluded) and
            set(counts)<=expected and max(counts.values(),default=0)<=2, 'Wrong alignment retry')
    hashes={}
    for r in records:
        scene=r['scene']
        n=334 if scene=='_calibration' else (1000 if scene in short else 5000)
        require(r['rate']==16000 and r['input_frames']==r['output_frames']==n*96 and r['input_exact']
                and not r['sequence_errors'] and not r['missing_monitor'] and not r['midstream_repeats']
                and r['trace_records']==n+r['repeats']
                and sum(r['ladder'].values())==n and
                (r['ladder']['BIG']>0 if r['ai_enabled'] else r['ladder']['RAW']==n)
                and r['latency_samples_per_ear']==[174,174] and r['latency_samples']==174
                and 0<r['peak']<=CEILING and r['build_sha256']==build
                and r['effective_fit']==('sloping' if r['profile']=='sloping_hf' else r['profile'])
                and r['preset']=={'street':'street','home_alone':'home'}.get(scene,'cafe'),
                'Capture settings differ for '+scene)
        identity=(r['input_pcm_sha256'],r.get('dry_sha256'))
        require(hashes.setdefault(scene,identity)==identity and
                all(isinstance(v,str) and len(v)==64 for v in [identity[0],r['output_pcm_sha256'],r['trace_sha256']]),
                'Source audio differs for '+scene)
    for trial in excluded:
        require((trial['input_pcm_sha256'], trial.get('dry_sha256'))==hashes[trial['scene']],
                'Excluded take used a different input')
    raw=rows(folder/'scores.csv')
    scores={(r['scene_id'],r['profile'],r['condition']):float(r['haspi']) for r in raw}
    expected={(s,'normal_hearing','normal') for s in (*demos,*short)}
    expected.update((s,p,c) for s in demos for p in profiles for c in ('unaided','earshot'))
    expected.update((s,'moderate',c) for s in short for c in ('unaided','earshot','fitted_raw'))
    require(len(raw)==len(scores)==162 and set(scores)==expected and all(0<=v<=1 for v in scores.values()),
            'Incomplete or invalid HASPI conditions')
    for row in raw:
        source=row['scene_id']
        require(int(row['n_samples'])==(96000 if source in short else 480000)-174 and
                int(row['delay_used_samples'])==(174 if row['condition'] in ('earshot','fitted_raw') else 0) and
                int(row['seed'])==int(hashlib.md5(source.encode()).hexdigest(),16)%10**8,
                'Unpaired duration, seed or delay')
    pairs=rows(folder/'profiles.csv')
    require(all(scores[row['scene'],row['profile'],c]==float(row[c])
                for row in pairs for c in ('unaided','earshot')), 'Paired profiles differ from scores')
    require(report['bootstrap']['draws']==10000 and report['bootstrap']['seed']==0,'Wrong bootstrap settings')
    for name,scenes,profile,summary in [('eval',short,'moderate',report['eval'])]+[
            (p,demos,p,report['demo'][p]) for p in profiles]:
        require(len(scenes)==summary['n'],'Hearing scene count changed')
        for condition in ('earshot','unaided','normal')+(('fitted_raw',) if name=='eval' else ()):
            listener='normal_hearing' if condition=='normal' else profile
            vals=np.array([scores[s,listener,condition] for s in scenes])
            require(abs(float(vals.mean())-summary['means'][condition])<1e-8,'Incorrect hearing mean')
            if condition in ('normal','earshot'):
                continue
            d=np.array([scores[s,profile,'earshot'] for s in scenes])-vals
            # The short and long reports use the scene order in the raw CSV.
            if name!='eval':
                d=np.array([x for _,x in sorted(zip(scenes,d))])
            metric=summary['earshot_minus'][condition]
            idx=np.random.default_rng(0).integers(0,len(d),size=(10000,len(d)))
            lo,hi=np.percentile(d[idx].mean(axis=1),[2.5,97.5])
            require(metric['improved']==int(sum(d>0)) and metric['worse']==int(sum(d<0)) and
                    np.allclose([metric['mean'],metric['median'],*metric['ci95'],metric['min'],metric['max']],
                        [d.mean(),np.median(d),lo,hi,d.min(),d.max()],rtol=1e-9,atol=1e-10),
                    'Paired scores or resampling changed for '+name)
    return pairs
