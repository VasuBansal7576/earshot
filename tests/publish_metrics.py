"""Generate the listening room and Markdown scorecard from checked measurements."""
import argparse
import json
from pathlib import Path

from evidence import FIELD, HISTORY, ROOT, check_soak, read, require, sha, speech_pairs
from gate import BALANCED, SCORES, REFERENCES, evaluate, report
from shortcut_scores import challenge
from voice_evidence import check as voice_check
from trial_paths import TRIALS, primary
from fader_scores import check as fader_check
from monitor_evidence import check as monitor_check

LISTEN = ROOT / 'site/listen'
RUN_FIELDS = ('blocks','kills','hangs','zero_pcm','seq_errors','finish_interval_ms_p50_p99_max',
              'kill_windows_over_12ms','retries','trace_rows','host_repeats','intervals_over_12ms',
              'kill_window_maxima_ms_p50_p99_max','ladder')
EXTRA_FIELDS = ('host_conditions','host_delivery','wfi_spin_us','intervals_over_12ms_after_late_tick',
                'intervals_over_12ms_without_tick_stamp','monitor_unavailable_blocks','worst_output_work_us')


def history():
    recordings = {}
    for key, label, folder, subpath in [
        ('first', 'Original', HISTORY, ''),
        ('qplms', 'First QPLMS', HISTORY.parent / 'revision/soak', 'qplms'),
    ]:
        if not (folder/'endurance.json').exists():
            continue
        summary = read(folder/'endurance.json')
        index = read(LISTEN/subpath/'events.json')
        require(sha(LISTEN/subpath/'ticks.u32') == index['sha256'] and
                summary['trace_rows'] == index['ticks'], 'Missing historical timeline')
        recordings[key] = {k:summary[k] for k in RUN_FIELDS}
        recordings[key].update(label=label, folder=str(folder.relative_to(ROOT)), trace=subpath)
    for key,label in [('field','Mixed use'),('quiet','Quiet Mac')]:
        series = TRIALS[key]
        folder = series.evidence
        if not (folder/'endurance.json').exists():
            continue
        summary = check_soak(folder,series.timeline)
        require(summary['trial']==key and summary['wfi_spin_us']==series.spin_us,'Incorrect host settings')
        recordings[key]={k:summary[k] for k in RUN_FIELDS+EXTRA_FIELDS}
        recordings[key].update(label=label,folder=str(folder.relative_to(ROOT)),trace=key,
                               timing=read(folder/'timing.json'))
        trace = read(folder/'playout.json')
        require(trace['full_recording'] and trace['input_sha256']==summary['host_delivery']['timing_sha256']
                and trace['archive_sha256']==sha(folder/'returns.ns.gz')
                and all(trace['recorded'][k]['blocks']==summary['blocks'] for k in ('exact','earlier','adaptive')),
                'Wrong return stream for playout')
        recordings[key]['playout']=trace['recorded']
    return recordings


def scheduling():
    r = read(FIELD/'clocks/results.json')
    summary = r['aggregate']
    require(len(r['series'])==16 and set(summary['profiles'])==set('ABCD') and
            all(len(p['late_by_round'])==4 and p['kills']==160 and p['source_blocks']==80000 and
                p['late']==sum(p['late_by_round']) for p in summary['profiles'].values()),
            'Missing scheduled VM recording')
    return summary


def stream():
    r = read(FIELD/'timing.json')
    require(sha(FIELD/'stream.ns.gz') == r['replay']['sha256'] and
            r['output_ticks'] == r['source_blocks'] + r['held_ticks'] and
            r['source_blocks'] == r['stream']['received'] == 105000 and
            len(r['late']) == r['intervals_over_12ms'] and
            not r['stream']['seq_errors'] and
            all(r['model_compute'][k]['n'] == 100000 and
                r['model_compute_all'][k]['n'] + r['without_worker_result'][k] == r['source_blocks']
                for k in ('BIG','SMALL')), 'Invalid paced model recording')
    return {k:r[k] for k in ('stream','model_compute','model_compute_all','held_ticks','late',
                             'finish_interval','host_delivery','without_worker_result')}


def meters():
    r=challenge()
    require(r==read(FIELD/'shortcuts.json'),'Recompute the phone shortcut scores')
    first=read(FIELD/'meters.json')
    return dict(labels=r['labels'],rule=r['rule'],margin_db=first['margin_db'],
                earlier=[{k:first[name][k] for k in ('displayed','matched','precision','recall')}
                         for name in ('baseline','evaluation')],
                methods={k:r[k] for k in ('original','margin','learned')})


def table(checks):
    totals=[sum(r['result']==k for r in checks) for k in ('PASS','FAIL','OPEN')]
    content=['# Earshot acceptance results','',
             f'**{totals[0]} passed, {totals[1]} missed, {totals[2]} open.**',
             '', 'The [machine-readable audit](gate.jsonl) records the file hashes used for each result.',
             'The [timing evidence]('+primary().folder+'/endurance.json) includes every late interval.',
             '', '| # | Target | Result | Measurement |','|---:|---|---|---|']
    for row in checks:
        content.append('| {id} | {title} | **{result}** | {detail} |'.format(**row).replace('  ',' '))
    return '\n'.join(content)+'\n'


def assets():
    checks = evaluate()
    require(report(checks)==(FIELD/'gate.jsonl').read_text(),'Run tests/gate.py to refresh the audit')
    require(not any(r['result']=='OPEN' for r in checks),'Incomplete measurements. Keeping the last complete report')
    runs = history()
    require(primary().name in runs,'Missing selected recording')
    fields=('ladder','received','name','trace_records','drops','target_si_snr_db','max_rtt_ms',
            'elapsed_over_12ms','max_finish_interval_ms','blocked_ticks')
    data=dict(load=[{k:r[k] for k in fields} for r in read(FIELD/'load.json')],
              speech=[read(FIELD/(name+'.json'))[model]['speech']['mean_db'] for name,model in SCORES+REFERENCES],
              speech_pairs=speech_pairs(FIELD),
              paired={}, runs=runs, primary=primary().name, stream=stream(), scheduling=scheduling(),
              voice_rooms=voice_check(), meters=meters(), faders=fader_check(),
              reserve=monitor_check(),
              benchmark=read(FIELD/'benchmark.json'), fitting=read(FIELD/'fit_curves.json'),
              gate=[{k:r[k] for k in ('id','title','result','detail')} for r in checks])
    data['mixer']=[]
    for stage in ('before','after'):
        item=read(FIELD/('clock_'+stage+'.json'))
        require(item['blocks']==10000 and item['kills']==20 and not item['zero_blocks'] and
                not item['sequence_errors'],'Missing optimization comparison')
        data['mixer'].append(item['output_work_us'])
    for name in BALANCED:
        for label,item in read(FIELD/(name+'.json')).items():
            data['paired'].setdefault(label,[]).append([item['n'],*item['mean_db']])
    require(len(data['paired'])==20 and all(len(v)==2 and v[0][0]==v[1][0] for v in data['paired'].values()),
            'Class metrics cannot be paired')
    blob=json.dumps(data,separators=(',',':'),allow_nan=False)
    require('/Users/' not in blob,'Absolute path in report')
    return {LISTEN/'measurements.js':'window.measurements='+blob+';\n',FIELD/'RESULTS.md':table(checks)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    for path,content in assets().items():
        if args.check:
            require(path.read_text()==content,'Outdated report '+path.name)
        else:
            path.write_text(content)
        print(('Checked' if args.check else 'Updated'),path.relative_to(ROOT))


if __name__=='__main__':
    main()
