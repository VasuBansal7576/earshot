"""Audit Earshot's 18 original tests. Missing or stale evidence cannot pass."""
import argparse
import json
from functools import cache
from statistics import mean

from evidence import (CEILING, FIELD, ROOT, SEED, averages, check_build, check_plan, check_route,
                      check_soak, hearing, read, require, sha, speech_pairs)
from trial_paths import TRIALS, primary
from fit_evidence import compare as fit_comparison

# Only the speech and class experiments run in a host model harness. Their
# input sets and checkpoints stay independent of the loaded-guest timing trial.
SCORES = [('separation', 'big'), ('guided', 'big5'), ('hybrid', 'hybrid')]
BALANCED = ['balanced', 'balanced_hybrid']
REFERENCES = [('mlp','mlp5'), ('separation','big20')]
PROFILES = ('mild', 'moderate', 'sloping_hf')
CONTROLS = ['control probe /dev/earshot/mix', 'control probe /dev/earshot/horn',
            'denial raise20to63', 'socket probe']
MEMORY = ['denial output shm', 'denial safety control', 'denial control mprotect']
ALARM = ['alarm_plan.json', f'{SEED}/alarm_route.json', f'{SEED}/alarm_route.csv']
ROUTE = ALARM + [f'{SEED}-unity/alarm_route.{s}' for s in ('json', 'csv')]


def evaluate(folder=FIELD, series=None):
    checks = []
    series = series or primary()
    directory = folder / series.folder
    ticks = series.timeline
    common = [directory / name for name in ('endurance.json', 'faults.csv', 'late.json', 'attempts.jsonl', 'signals.jsonl')]
    common += [ticks / 'events.json', ticks / 'ticks.u32']
    @cache
    def run():
        value = check_soak(directory, ticks)
        require(value['trial']==series.name and value['wfi_spin_us']==series.spin_us, 'Incorrect test series')
        return value
    deployment = check_build()

    def data(file):
        return read(folder / file)

    def passed(index):
        return checks[index-1]['result'] == 'PASS'

    def test(title, *evidence, guest=True):
        def evaluate_one(fn):
            digests = {}
            missing = []
            for name in (*evidence, *(['build.json'] if guest else [])):
                path = (folder / name).resolve()
                key = str(path.relative_to(ROOT))
                if path.is_file():
                    digests[key] = sha(path)
                else:
                    missing.append(key)
            if missing:
                result, detail = 'OPEN', 'Missing ' + ', '.join(missing)
            elif guest and deployment:
                result, detail = 'OPEN', 'Runtime differs from measured build. ' + ', '.join(deployment)
            else:
                try:
                    ok, detail = fn()
                    result = 'PASS' if ok else 'FAIL'
                except (ValueError, TypeError, KeyError, IndexError, FileNotFoundError) as exc:
                    result, detail = 'OPEN', 'Cannot verify evidence. ' + str(exc)
            checks.append(dict(id=len(checks)+1, title=title, result=result, detail=detail, sha256=digests))
            return fn
        return evaluate_one

    @test('Model audio parity', 'parity.json', 'bank_parity.json')
    def parity():
        speech, banks = data('parity.json'), data('bank_parity.json')
        require(len(speech) == 2 and {r['model'] for r in speech} == {'big','small'} and
                set(banks) == {'mlp5','big5'}, 'Expected two speech models and two sound banks')
        all_models = [*speech, *banks.values()]
        ok = (all(r['blocks'] >= 10000 for r in speech) and
              all(r['blocks'] >= 500 and r['channels'] == 20 for r in banks.values()) and
              all(r['max_abs'] <= 1e-4 and r['snr_db'] >= 60 for r in all_models))
        return ok, (f"QNX vs PyTorch, 10,000 speech steps and 500 steps per 20-channel bank. "
                    f"Worst audio error {max(r['max_abs'] for r in all_models):.3g}. "
                    f"Lowest output SNR {min(r['snr_db'] for r in all_models):.1f} dB. "
                    "The audio test excludes internal state drift.")

    @test('Separation and class coverage', *[n+'.'+ext for n in [k for k,_ in SCORES]+BALANCED+['mlp','balanced_live']
                                           for ext in ('csv','json')], guest=False)
    def separation():
        speech = [averages(folder, name, model)['speech'] for name,model in SCORES]
        for name,model in REFERENCES:
            averages(folder, name, model)
        speech_pairs(folder)
        balanced = [averages(folder, name) for name in BALANCED + ['balanced_live']]
        ok = (all(a['n'] == 200 and a['mean_db'][0] >= 6 for a in speech) and
              all(len(d) == 20 and all(s['n'] >= 10 for s in d.values()) for d in balanced))
        gains = ', '.join(f"{s['mean_db'][0]:+.2f}" for s in speech)
        return ok, (f"Speech SNR gain in dB for speech, studio and live over 200 scenes each was {gains}. "
                    "Each must reach +6 dB. The 20-class development set includes negative SI-SNR gains.")

    @test('Paired HASPI', 'profiles.csv', 'profile_captures.json','hearing.json','scores.csv')
    def paired():
        pairs = hearing(folder)
        groups = {k:[r for r in pairs if r['profile'] == k] for k in PROFILES}
        scenes = {r['scene'] for r in pairs}
        require(len(scenes) == 6 and len(pairs) == 18 and all(
            {r['scene'] for r in group} == scenes for group in groups.values()), 'Missing or duplicate HASPI pair')
        require(all(0 <= float(r['unaided']) <= 1 and 0 <= float(r['earshot']) <= 1 and
                    abs(float(r['earshot']) - float(r['unaided']) - float(r['delta'])) < 1e-7
                    for r in pairs), 'Invalid HASPI difference')
        means = [mean(float(r['delta']) for r in g) for g in groups.values()]
        better = sum(float(r['delta']) > 0 for r in pairs)
        return min(means) > 0, (f"Six 30-second scenes per profile. Mean HASPI changes were {means[0]:+.3f} mild, "
                                f"{means[1]:+.3f} moderate and {means[2]:+.3f} sloping. {better}/18 pairs improved. "
                                "This is a model score, without human listeners.")

    @test('100k model steps', 'benchmark.json')
    def benchmark():
        b = data('benchmark.json')
        big, small = b['big'], b['small']
        ok = min(big['blocks'], small['blocks']) >= 100000 and big['p99_ms'] <= 3
        return ok, (f"BIG p99 {big['p99_ms']:.3f} ms, SMALL {small['p99_ms']:.3f} ms. "
                    f"BIG exceeded 6 ms on {big['over_6ms']} steps. Isolated QNX model run, target p99 ≤3 ms.")

    def continuous(r):
        return not (r['seq_errors'] or r['nonfinite'] or r['zero_pcm'] or
                    any(r['counters'][k] for k in ('silent_blocks','tx_drops','trace_lost','invalid_input')))

    @test('1,000 kills', *common)
    def kills():
        r = run()
        ok = (continuous(r) and r['kills'] >= 1000 and
              r['kill_windows_over_12ms'] == 0 and r['max_output_gap_blocks'] <= 1)
        return ok, (f"{r['kills']:,} verified replacements. {r['zero_pcm']} silent blocks. "
                    f"{r['kill_windows_over_12ms']} half-second windows exceeded 12 ms between outputs. "
                    f"Worst window {r['kill_window_maxima_ms_p50_p99_max'][2]:.3f} ms.")

    @test('1,000 pauses', *common)
    def pauses():
        r = run()
        return continuous(r) and r['hangs'] >= 1000, (
            f"{r['hangs']:,} verified stops and resumes of the same PID. {r['interrupted_pauses']} interrupted. "
            "Every counted pause lasted at least its requested duration. The original worker returned.")

    @test('QPLMS restart', 'plms.json', ROOT/'qnx/workers.plms')
    def restart():
        p = data('plms.json')
        trials = p['trials']
        ok = (p['service'] == 'QPLMS' and p['config_sha256'] == sha(ROOT / 'qnx/workers.plms') and
              len(trials) == p['verified_kills'] == p['selected_again'] >= 20 and
              p['silent_blocks'] == p['above_double'] == 0 and
              all(t['old_pid'] != t['new_pid'] and t['warmup_blocks'] == 4 and
                  t['return_seq'] >= t['first_submission'] and t['relative_jump'] <= 2 for t in trials))
        return ok, (f"{p['selected_again']}/{len(trials)} returns after warm-up. Request to ready median "
                    f"{p['median_ms']:.1f} ms, worst {p['worst_ms']:.1f} ms. {p['above_double']} edges exceeded "
                    "twice the adjacent peak difference. Waveform proxy only.")

    @test('Alarm detection and level', *ROUTE, guest=False)
    def alarms():
        check_plan(folder)
        r, control = check_route(folder), check_route(folder, unity=True)
        require(control['input_sha256'] == r['input_sha256'], 'Control used different input')
        ok = r['detected'] >= 495 and r['joint_detection_and_level'] >= 495
        return ok, (f"All sliders muted. {r['detected']}/500 named correctly, p99 "
                    f"{r['latency_ms_p50_p99_max'][1]/1000:.3f} s. {r['joint_detection_and_level']}/500 also "
                    f"reached input RMS over the active event, {r['both_ears_at_input']} in both ears. "
                    f"With no extra warning gain, {control['joint_detection_and_level']}/500 met both conditions. "
                    "A late opening can miss the onset.")

    @test('False alerts', *ALARM, f'negative-{SEED}.json',
          ROOT / 'core/validation/safety90/final_heldout.json', guest=False)
    def decoys():
        check_plan(folder)
        r, negative = check_route(folder), data(f'negative-{SEED}.json')
        require(negative['source'] == r['source'] and negative['seed'] == SEED and negative['seconds'] == 3600,
                'Decoys differ in duration, source or seed')
        original = read(ROOT / 'core/validation/safety90/final_heldout.json')['summary']
        ok = r['detected'] >= 495 and len(negative['events']) == negative['false_alarms_per_hour'] <= 1
        return ok, (f"{len(negative['events'])} false opening(s) in one generated hour. "
                    f"{negative['backgrounds']} backgrounds reused. Original detector opened "
                    f"{original['false_alarms_per_hour']} times on its separate frozen hour.")

    @test('Peak and gain rise', 'output.json', 'units.log', 'warnings.log', guest=False)
    def peak():
        fits = data('output.json')
        unit = (folder / 'units.log').read_text()
        warning = (folder / 'warnings.log').read_text()
        ok = (set(fits) == set(PROFILES) | {'normal_hearing'} and
              all(v['peak'] <= CEILING and v['attacks'] >= 10000 for v in fits.values()) and
              'limiter PASS attacks=10000' in unit and 'max_command_gain_rise_db=0.100000000' in unit and
              'Cue limiter attacks=10000' in warning and 'max_rise=0.100000 failures=0' in warning)
        return ok, ('10,000 attacks per profile, plus the warning path. Digital sample peaks ≤−6 dBFS. '
                    'Limiter rise at most 0.1 dB per block. This does not measure acoustic exposure.')

    def loads():
        results = data('load.json')
        require([r['name'] for r in results] == ['quiet','replay','low','contended','high','inverted'] and
                all(r['guest_network_priority'] == 24 and r['received'] == r['trace_records'] == 1400 and
                    sum(r['ladder'].values()) == r['received'] for r in results), 'Inconsistent load rows')
        return results

    @test('Priority under load', 'load.json')
    def priority():
        high, low = loads()[-2:]
        ok = (high['priority'] == 62 and low['priority'] == 10 and high['hog_priority'] == low['hog_priority'] == 22
              and low['elapsed_over_12ms'] > 0 and not high['elapsed_over_12ms'] and not high['blocked_ticks']
              and not high['drops'] and not high['sequence_errors'])
        return ok, (f"With priority-22 CPU load, FIFO 62 had {high['elapsed_over_12ms']} input-to-output delays "
                    f"above 12 ms. FIFO 10 blocked {low['blocked_ticks']} ticks and its worst interval was "
                    f"{low['max_finish_interval_ms']:.1f} ms. The network stack ran at 24 for both.")

    @test('Fallback under load', 'load.json')
    def fallback():
        results = loads()[:-1]
        clean, medium, high = (results[i] for i in (0,3,4))
        quality = [r['target_si_snr_db'] for r in (clean,medium,high)]
        ok = (all(not (r['all_zero'] or r['drops'] or r['sequence_errors']) for r in results) and
              all(r['ladder'].get(k,0) > 50 for r,k in zip((clean,medium,high),('BIG','SMALL','RAW'))) and
              medium['ladder'].get('SMALL',0) > clean['ladder'].get('SMALL',0) and
              high['ladder'].get('RAW',0) > medium['ladder'].get('RAW',0) and quality[0] > quality[1] > quality[2])
        return ok, ("Target SI-SNR in the quiet, contended and high-load captures was "
                    + ', '.join(f'{q:.2f}' for q in quality) + ' dB. One fixed scene, 1,400 blocks per run.')

    @test('AI confinement', 'denials.json', 'worker_checks.json')
    def confinement():
        d = data('denials.json')
        workers = data('worker_checks.json')
        require(set(workers) == {'big','small'} and all(info['probes'] for info in workers.values()),
                'Missing worker log')
        probes = [(role,p) for role,info in workers.items() for p in info['probes']]
        protected = (all(d[k] == 1 for k in CONTROLS) and all(d[k] in (1,13) for k in MEMORY) and
            all(p['role'] == role and p['secured'] == '1' and p['uid'] == p['gid'] == '65534' and
                p['network'] == p['priority'] == p['setuid'] == '1' and p['controls'] == '2' and
                all(p[k] in ('1','13') for k in ('mprotect','safety','output')) for role,p in probes))
        if not protected:
            return False, 'A required denial or privilege check failed. Review both worker logs.'
        # Keep the original literal errno target even when the OS denies access.
        strict = all(d[k] == 1 for k in MEMORY) and all(
            p[k] == '1' for _,p in probes for k in ('mprotect','safety','output'))
        return strict, (f"Every operation was denied for both workers. Four control operations returned EPERM. "
                        f"{sum(d[k] == 13 for k in MEMORY)}/3 memory operations returned EACCES. "
                        "The original target requires EPERM throughout.")

    @test('Fitting and compression', 'clarity.json', 'reference_guest.json',
          'fit_curves.json', ROOT/'tests/fit_object.c', ROOT/'hearing/nalr_gains.json')
    def fitting():
        ref, guest = data('clarity.json'), data('reference_guest.json')
        worst, regular, response = fit_comparison(folder)
        ok = (max(worst,response) <= .1 and set(ref['profiles']) == set(PROFILES) and
              all(v['worst_db'] <= .1 and len(v['per_band_worst_db']) == 6 and
                  max(v['per_band_worst_db']) <= .1 and v['fir_max_abs'] < 1e-6 for v in ref['profiles'].values()) and
              {x['profile'] for x in guest} == {'ref_mild','ref_moderate','ref_sloping'} and
              all(x['received'] == 1000 and not x['zero'] and x['peak'] <= CEILING for x in guest))
        return ok, (f"QNX reference mode vs PyClarity over 324 level measurements. Worst difference {worst:.2g} dB. "
                    f"The default filter met the six NAL-R gain targets within {response:.2g} dB. "
                    f"Its compressor differs by up to {regular:.2f} dB from PyClarity.")

    @test('Detector compute on host', 'safety_timing.json', guest=False)
    def safety():
        t = data('safety_timing.json')
        return t['blocks'] >= 1000000 and t['worst_observed_us'] < 1000, (
            f"Maximum observed {t['worst_observed_us']:.1f} µs over {t['blocks']:,} inputs on the Mac. "
            "A finite measurement, without a worst-case guarantee.")

    @test('Delay inside QNX', *common, directory/'timing.json')
    def delays():
        r = run()
        times = read(directory / 'timing.json')
        output, worker = times['arrival_to_output_finish'], times['arrival_to_worker_ready']
        good = lambda g: g['n'] > 0 and 0 <= g['median_ms'] <= g['p99_ms'] <= g['max_ms']
        ok = (set(output) == {'BIG','SMALL','RAW'} and set(worker) == {'BIG','SMALL'} and
              times['repeats_excluded'] == r['host_repeats'] and
              all(good(g) and g['n'] == r['ladder'][k] for k,g in output.items()) and
              all(good(g) and g['n'] + g['unstamped'] == r['blocks'] for g in [*worker.values(), times['safety']]))
        return ok, ("Input to output p99 in ms, " + ', '.join(
            f"{k} {output[k]['p99_ms']:.3f}" for k in ('BIG','SMALL','RAW')) +
            f". Counts exclude {times['repeats_excluded']} held ticks. Transport and playback add delay.")

    @test('Million-block soak', *common, *ROUTE, 'output.json')
    def million():
        r = run()
        ok = (continuous(r) and r['blocks'] == 1000000 and r['peak'] <= CEILING and
              not r['intervals_over_12ms'] and not r['monitor_unavailable_blocks'] and
              r['siren_requests'] == r['siren_windows_active'] >= 60 and
              r['actions']['cpu_storm'] >= 20 and r['actions']['loud_attack'] >= 120 and
              all(passed(i) for i in (5,6,8,9,10,16)))
        return ok, (f"{r['blocks']:,} returned, {r['seq_errors']} sequence errors, {r['zero_pcm']} silent blocks. "
                    f"{r['intervals_over_12ms']} intervals exceeded 12 ms. Worst "
                    f"{r['finish_interval_ms_p50_p99_max'][2]:.3f} ms. All long intervals count, including VM stalls.")

    @test('Cold boot to first PCM', directory/'boot.json')
    def boot():
        result = read(directory / 'boot.json')
        require(result['ifs_sha256'] == data('build.json')['appliance_ifs'], 'Different boot image')
        n = result['cold_boot_to_first_nonzero_s']
        return n > 0 and result['engine'] == 'onnxruntime' and not result['physical_playback'], (
            f"{n:.2f} s from host VM launch to first nonzero return. This includes the TCP connection. "
            "No physical speaker in the loop.")

    require(len(checks) == 18, 'Incomplete audit')
    return checks


def report(checks):
    return ''.join(json.dumps(r, ensure_ascii=False, allow_nan=False)+'\n' for r in checks)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='verify the recorded audit without writing')
    parser.add_argument('--verbose', action='store_true')
    parser.add_argument('--trial', choices=tuple(TRIALS), help='write only the selected trial’s own audit')
    args = parser.parse_args()
    series = TRIALS[args.trial] if args.trial else primary()
    checks = evaluate(series=series)
    path = series.evidence / 'gate.jsonl' if args.trial else FIELD / 'gate.jsonl'
    if args.check:
        require(path.read_text() == report(checks), 'Published evidence hashes or results changed')
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(report(checks))
    for row in checks:
        print(f"{row['id']:2d} {row['result']:4} {row['title']}" +
              (f" · {row['detail']}" if args.verbose or row['result'] == 'OPEN' else ''))
    passed = sum(r['result'] == 'PASS' for r in checks)
    failed = sum(r['result'] == 'FAIL' for r in checks)
    print(f'{passed}/18 passed, {failed} failed, {18-passed-failed} open')
    raise SystemExit(0 if args.check or passed == 18 else 1)
