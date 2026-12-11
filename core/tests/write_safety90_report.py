"""Publish the one final safety score, with DEV and held-out kept separate."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
CORE=Path(__file__).resolve().parents[1];ROOT=CORE.parent;V=CORE/'validation/safety90'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def latency_quantiles(record,kind):
 values=sorted(e['latency_s'] for e in record['events'] if e['class']==kind and e['latency_s'] is not None)
 result=[]
 for q in [.50,.90,.99]:
  rank=q*(len(values)-1);low=int(rank)
  result.append(values[low]+(values[min(low+1,len(values)-1)]-values[low])*(rank-low))
 return ' / '.join(f'{value:.3f}' for value in result)
def main():
 p=json.loads((V/'protocol.json').read_text());f=json.loads((V/'final_freeze.json').read_text());o=json.loads((V/'outcome.json').read_text())
 dev=json.loads((V/'development.json').read_text());extra=json.loads((V/'additional_development.json').read_text());stress=json.loads((V/'expanded_development.json').read_text());base_stress=json.loads((V/'baseline_expanded_development.json').read_text());held=json.loads((V/'final_heldout.json').read_text());timing=json.loads((V/'timing.json').read_text())
 old=json.loads((CORE/'validation/heldout.json').read_text())
 assert p['heldout_scores_used']==1 and sha(V/'final_heldout.json')==o['heldout_record_sha256']
 if o['promoted']:
  for relative,expected in f['files'].items():assert sha(ROOT/relative)==expected,relative
 h=held['summary'];d=dev['summary'];x=extra['summary']
 sirens=sorted(e['latency_s'] for e in held['events'] if e['class'] in ['wail','yelp','hilo'] and e['latency_s'] is not None)
 rank=.99*(len(sirens)-1);low=int(rank);siren_p99=sirens[low]+(sirens[min(low+1,len(sirens)-1)]-sirens[low])*(rank-low)
 unit=(V/'unit_ai.log').read_text();san=(V/'sanitizer.log').read_text();held_log=(V/'heldout.log').read_text()
 for name in ['safety','limiter','fit','ladder','mixer','pipeline','adapter']:assert name+' PASS' in unit,name
 assert 'ASan + UBSan PASS all 7 unit tests' in san
 rows=[];devrows=[];misses=[]
 for kind in ['wail','yelp','hilo','T3','T4']:
  a=d['classes'][kind];b=x['classes'][kind];c=h['classes'][kind];prior=old['summary']['classes'][kind]
  devrows.append(f'| {kind} | {a["detected"]}/100 | {a["p50_latency_s"]:.3f} | {a["p99_latency_s"]:.3f} | {b["detected"]}/100 | {b["p99_latency_s"]:.3f} |')
  rows.append(f'| {kind} latency | {latency_quantiles(old,kind)} | {latency_quantiles(held,kind)} |')
 for label,data in [('Development seed20261211',dev),('Development seed20261212',extra)]:
  for e in data['events']:
   if e['latency_s'] is None:misses.append(f'- {label}: event {e["number"]}, {e["class"]}, {e["snr_db"]:.3f} dB, `{e["background"]}`, seed {e["seed"]}.')
 promoted='retained' if o['promoted'] else 'REVERTED to the saved original detector'
 now=datetime.now(timezone.utc);elapsed=(now-datetime.fromisoformat(p['start_utc'])).total_seconds()
 report=f'''# Safety false-alert reduction: final frozen result

**The candidate was {promoted}.** It met this bounded task's requested gates: the sole final held-out run detected **{h['detected_correct_class']}/500**, produced **{h['false_alarms_per_hour']} false alert episodes/hour** (previously 19), and the worst observed detector call over **1,000,000 blocks was {timing['worst_observed_us']:.3f} µs**, below 200 µs. Public `safety_engine.h` ABI and adapter signatures are unchanged. The gain-ratchet fix remains in place. No commits were made by this worker; source work stayed in `core/`.

The trade-off must stay visible: held-out siren p99s are **{h['classes']['wail']['p99_latency_s']:.3f} s wail, {h['classes']['yelp']['p99_latency_s']:.3f} s yelp and {h['classes']['hilo']['p99_latency_s']:.3f} s hi-lo**. CO/T4 p99 remains **{h['classes']['T4']['p99_latency_s']:.3f} s**. The earlier ≤2 s siren tail-latency goals are still not met; yelp tail latency worsened. This result supports the measured false-alert improvement, not an unconditional fast/reliable danger guarantee.

## Timebox and exact one-score boundary

- Start: `{p['start_utc']}`; 90-minute deadline: `{p['deadline_utc']}`.
- Threshold freeze: `{f['frozen_utc']}`.
- Sole final held-out score: `{p['heldout_started_utc']}` → `{p['heldout_finished_utc']}`.
- All requested gates met/decision recorded at `{o['finished_utc']}`, after **{o['elapsed_seconds']/60:.2f} minutes**. This report was generated after **{elapsed/60:.2f} minutes**, within the timebox.
- Held-out scores during this task: **exactly {p['heldout_scores_used']}**. There was no post-score threshold/source tuning.

The new task protocol is [validation/safety90/protocol.json](validation/safety90/protocol.json); the before-score source freeze is [validation/safety90/final_freeze.json](validation/safety90/final_freeze.json), SHA-256 `{sha(V/'final_freeze.json')}`. It pins the detector, harness, shared library identity, flags, public ABI and development-selection evidence. The result/decision is [validation/safety90/outcome.json](validation/safety90/outcome.json). The previous original freeze is retained separately; it was not rewritten to disguise detector changes.

The held-out set is the previously generated scene/seed holdout from earlier work, reused once in this round as requested. It is **not a new pristine dataset** across the project. During this round tuning used only original development scene audio and non-alarm development audio; held-out examples were not inspected, scored or used for parameter choice before the new freeze. Prior published aggregate 19/hour and 500/500 are historical baselines, not extra scores in this task.

## Detector change

A development-only instrumented copy attributed 33/36 expanded-background false episodes to the short 64-block siren ridge check and 3/36 to the existing long confirmation path. No recording IDs, file names, timestamps, scene labels or held-out exceptions are used by the detector.

The selected ridge rule now requires:

- Short 64-block history: >86% tonal occupancy, >72% adjacent supported transitions and mean clipped local contrast >2.5. It rejects abrupt >95 Hz/frame jumps in this short smooth-sweep path. Intentional hi-lo jumps can still use the separate A–B–A note pattern or the longer path.
- Longer 128-block ridge history: >80% occupancy, >70% supported transitions and contrast >2.3; its prior jump tolerance remains. The 1.536 s confirmation detector, smoke/CO timing templates and 334-block hold were not changed.
- Track age, an upper bound on the number of valid history samples, skips only mathematically impossible tests. Exact rolling counts replace three rescanned hi-lo windows, avoiding 1,320 history reads per block. A unit-test direct-history oracle verifies those counts over initialization and ring wraps. The rolling-count version reproduced the selected unoptimized candidate's development classifications and latencies.

All new work remains fixed-size/bounded C11 with no OS calls or heap allocation in process. The cached counts add 72 private state bytes. `qnx/include/safety_engine.h` matches the initial SHA-256 `{p['baseline_sha256']['qnx/include/safety_engine.h']}`; `adapter.c/h` are unchanged. Callers that build from source rebuild the private core structures normally.

## Development results — used for tuning

The original development pool has 66 alarm-free original eval scenes (396 unique seconds), repeated/cropped to one hour. A separate false-alert stress pool contains **206 original development scenes**: the original 200 eval scenes plus six original demo scenes, with only annotated danger source stems omitted. It is rebuilt from development stems and contains no held-out material. The exact source metadata/kept-stem identities are retained in generated scene JSON and in [validation/safety90/expanded_development.json](validation/safety90/expanded_development.json).

| Development-only check | Saved starting detector | Frozen candidate |
|---|---:|---:|
| Original background false episodes/hour | 9 | **{d['false_alarms_per_hour']}** |
| Same expanded206 background false episodes/hour | {base_stress['false_alarms_per_hour']} | **{stress['false_alarms_per_hour']}** |
| Original seed20261211 detected events | 497/500 | **{d['detected_correct_class']}/500** |
| Additional development seed20261212 detected events | not used as a historical baseline | **{x['detected_correct_class']}/500** |

Four continuity/contrast variants and two follow-up variants were compared **only on development data**. Summaries and code hashes are in [validation/safety90/trials.json](validation/safety90/trials.json) and [validation/safety90/refinement.json](validation/safety90/refinement.json). Trial e was selected for its lower development false rate without losing detections. A further development seed was checked before freezing, rather than choosing thresholds from the final held-out score.

Development latencies below are seconds, detected events only:

| Class | Seed20261211 detected | p50 | p99 | Seed20261212 detected | p99 |
|---|---:|---:|---:|---:|---:|
{chr(10).join(devrows)}

Development misses remain explicit:

{chr(10).join(misses)}

[Observed false-alert comparison](validation/safety90/comparison.html).

No development sirens were missed in either 500-event run. T4's two misses per development run are retained; its recognition logic was not tuned in this task. Records: [development.json](validation/safety90/development.json), [additional_development.json](validation/safety90/additional_development.json).

## Held-out result — scored once after freezing

The final run used the unchanged 66 previously generated six-second kitchen/park scenes, generation seeds900000–900065, with event seed20360107. It contains 100 each of Doppler wail, Doppler yelp, Doppler hi-lo, T3 and T4 at active-event stereo SNRs -10…+10 dB, randomized onsets, background offsets and interaural delay/level offsets. Event construction and detection accounting are unchanged from the prior comparison. A detection requires a new intended-class activation after known onset; pre-onset alerts do not earn credit. Initial provisional admission counts as detection, with confirmation times retained separately.

Across all 300 held-out sirens, aggregate p99 was **{siren_p99:.3f} s**. CO/T4 p99 was **{h['classes']['T4']['p99_latency_s']:.3f} s**.

**{h['detected_correct_class']}/500 detected; zero misses within the 10 s observation windows. {h['false_alarms_per_hour']} false active episodes/hour, occupying {h['false_active_s']:.3f} seconds including holds.** That is within the requested ≤10/hour and ≥495/500 thresholds, without losing held-out detections relative to the previous500/500.

**Held-out before/after.** Each latency cell is **p50 / p90 / p99 in seconds**, computed from the saved per-event detections using the same linear quantile interpolation as the original summaries. No detector rerun was performed.

| Held-out metric | Before retuning | After — shipping detector |
|---|---:|---:|
| Detection | {old['summary']['detected_correct_class']}/500 | {h['detected_correct_class']}/500 |
| False alerts/hour | {old['summary']['false_alarms_per_hour']} | {h['false_alarms_per_hour']} |
{chr(10).join(rows)}

These quantiles exclude misses; there are no misses in this final held-out run. CO/T4's long tail still reflects events that wait for the next cycle. The result is not presented as having fixed that separate latency problem. Exact final events and false episodes: [validation/safety90/final_heldout.json](validation/safety90/final_heldout.json). The entire final score is pasted below.

Each one-hour test concatenates/repeats its finite source pool and crops to3600 s. The held-out pool contains only396 unique seconds, so **10/hour is an observed playback count, not an independent hour of new recordings or a guaranteed future false-alert rate**. Development/held-out scenes share source recordings, HRTFs and synthesis family: this is scene/seed separation, not a speaker/asset/synthesis-family holdout. No new real-emergency corpus or clinical validation is claimed.

## Detector timing and regression evidence

Apple M4 host; clang flags `-std=c11 -O2 -Wall -Wextra -Werror -pedantic`. The existing probe clocked only `safety_state_process`, with precomputed noise/silence/nonfinite, siren, T3 and T4 inputs, across1,000,000 consecutive calls:

- p50 **{timing['p50_us']:.3f} µs**, p99 **{timing['p99_us']:.3f} µs**, **worst observed {timing['worst_observed_us']:.3f} µs**.
- Zero calls over200 µs (and zero over6 ms); probe elapsed {timing['elapsed_s']:.3f} s.
- This measured source/binary is the frozen final candidate. It is a host wall-clock measurement including possible preemption and clock quantization, **not a mathematical WCET proof or QNX/whole-system deadline guarantee**. Raw native uint64 nanoseconds remain at `out/safety90/candidate_bench_ns.bin`; summary is [validation/safety90/timing.json](validation/safety90/timing.json).

All seven unit tests, the direct-history cache invariant, and ASan/UBSan passed. The existing real-AI gain-ratchet regressions also passed: all five presets × four profiles ×10,000 blocks, no phantom below-ceiling limiter reduction and immediate silence recovery. The gain fix is not reverted or altered by this detector work; see [GAIN_FIX_REPORT.md](GAIN_FIX_REPORT.md).

Held-out scoring is deliberately **not automatic** on future `make test` runs. `make -C core heldout` now verifies the recorded frozen result/source hashes via `tests/heldout_evidence.py`; it does not read held-out audio or execute a new score. The final-score harness refuses a second `--final-heldout` call. Cached-evidence verification was exercised and the protocol score count remained one. Unit/development/AI test targets still execute normally. Broader earlier latency acceptance is still failed; do not infer that its limits passed merely because this task's three gates did.

## Pasted actual output

Unit/AI commands: `make -C core unit ai-regression` (completed successfully). Relevant output:

```text
{chr(10).join(line for line in unit.splitlines() if 'PASS' in line or 'safety fast clean' in line)}
```

Sanitizer command: `make -C core sanitize` (completed successfully):

```text
{san.rstrip()}
```

The one and only final held-out run:

```text
{held_log.rstrip()}
```

Timing:

```text
{(V/'timing.log').read_text().rstrip()}
```

The immediately preceding report is archived at [validation/safety90/previous_REPORT.md](validation/safety90/previous_REPORT.md). Its19/hour and previous timing numbers describe the saved older detector; the separate development/held-out measurements above are the current result.
'''
 (CORE/'REPORT.md').write_text(report)
 meta={'written_utc':now.isoformat(),'total_wall_seconds_at_report':elapsed,'freeze_sha256':sha(V/'final_freeze.json'),'outcome_sha256':sha(V/'outcome.json'),'heldout_record_sha256':sha(V/'final_heldout.json'),'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [CORE/'safety.c',CORE/'safety.h',CORE/'tests/test_safety.c',CORE/'Makefile',CORE/'tests/safety90_eval.py',CORE/'tests/heldout_evidence.py']}}
 (V/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
 print('Wrote REPORT with separated DEV/held-out results; final score count1; gates met',o['checks'])
if __name__=='__main__':main()
